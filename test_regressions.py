# -*- coding: utf-8 -*-
from datetime import datetime
import os
import struct
import zipfile

import core.env_checker as env_checker_module
import core.photo_converter as photo_converter_module
import core.photo_video_processor as photo_video_processor_module
import core.similar_photo_processor as similar_photo_processor_module
from PIL import Image
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

from core.batch_renamer import BatchRenamer
from core.empty_folder_cleaner import EmptyFolderCleaner
from core.photo_converter import (
    PhotoConverter,
    apply_raw_postprocess_settings,
    normalize_camera_model,
    resolve_raw_output_settings,
)
from core.photo_video_processor import PhotoVideoProcessor
from core.similar_photo_processor import SimilarPhotoProcessor
import gui.file_statistics as file_statistics_module
from gui.file_statistics import FileStatistics
import gui.main_window as main_window_module
from gui.dependency_installer_dialog import DependencyInstallerDialog
from gui.empty_folder_cleaner_ui import EmptyFolderCleanerUI
from gui.photo_video_organizer import PhotoVideoOrganizer
from gui.photo_converter_ui import ConvertThread, PhotoConverterUI, RawProcessingDialog
import utils.platform_utils as platform_utils_module


def test_similarity_requires_real_perceptual_hashes():
    processor = SimilarPhotoProcessor()

    identical = {
        "md5": "same",
        "perceptual_available": False,
    }
    different_a = {
        "md5": "a",
        "perceptual_available": False,
    }
    different_b = {
        "md5": "b",
        "perceptual_available": False,
    }

    assert processor._calculate_similarity(identical, identical) == 100
    assert processor._calculate_similarity(different_a, different_b) == 0


def test_scan_all_files_uses_config_for_supported_files(tmp_path):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    video_file = source_dir / "20240102_030405.mp4"
    video_file.write_bytes(b"demo")

    processor = PhotoVideoProcessor()
    files = processor.scan_all_files(
        str(source_dir),
        config={
            "extract_date_from_filename": True,
            "use_modified_date": False,
        },
    )

    assert len(files) == 1
    assert files[0]["taken_time"] == datetime(2024, 1, 2, 3, 4, 5)


def test_photo_video_processor_cr3_is_treated_as_image(tmp_path):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    raw_file = source_dir / "IMG_20240102_030405.cr3"
    raw_file.write_bytes(b"raw-data")

    processor = PhotoVideoProcessor()
    files = processor.scan_all_files(
        str(source_dir),
        config={
            "extract_date_from_filename": True,
            "use_modified_date": False,
        },
    )

    assert len(files) == 1
    assert files[0]["ext"] == ".cr3"
    assert files[0]["type"] == "image"
    assert files[0]["taken_time"] == datetime(2024, 1, 2, 3, 4, 5)


def test_extract_special_format_blocks_zip_slip_paths(tmp_path):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    livp_file = source_dir / "sample.livp"
    escaped_file = source_dir / "escaped.jpg"

    with zipfile.ZipFile(livp_file, "w") as archive:
        archive.writestr("../escaped.jpg", b"unsafe")

    processor = PhotoVideoProcessor()
    extracted = processor.extract_special_format(
        {
            "path": str(livp_file),
            "name": livp_file.name,
            "ext": ".livp",
            "taken_time": datetime(2024, 1, 2, 3, 4, 5),
        },
        {},
        None,
    )

    assert extracted == []
    assert not escaped_file.exists()


def test_scan_all_files_excludes_nested_target_directory(tmp_path):
    source_dir = tmp_path / "source"
    target_dir = source_dir / "target"
    source_dir.mkdir()
    target_dir.mkdir()

    source_file = source_dir / "a.mp4"
    nested_target_file = target_dir / "b.mp4"
    source_file.write_bytes(b"source")
    nested_target_file.write_bytes(b"target")

    processor = PhotoVideoProcessor()
    files = processor.scan_all_files(
        str(source_dir),
        excluded_paths=[str(target_dir)],
    )
    paths = {file_info["path"] for file_info in files}

    assert str(source_file) in paths
    assert str(nested_target_file) not in paths


def test_photo_converter_available_formats_follow_runtime_dependencies(monkeypatch):
    monkeypatch.setattr(photo_converter_module, "RAWPY_AVAILABLE", False)
    monkeypatch.setattr(photo_converter_module, "HEIF_SUPPORT_AVAILABLE", False)

    available_formats = PhotoConverter.get_available_input_formats()

    assert ".jpg" in available_formats
    assert ".dng" not in available_formats
    assert ".heic" not in available_formats


def test_empty_folder_cleaner_keeps_project_directories(tmp_path):
    folder = tmp_path / "repo"
    git_dir = folder / ".git"
    folder.mkdir()
    git_dir.mkdir()
    (git_dir / "config").write_text("demo", encoding="utf-8")

    cleaner = EmptyFolderCleaner()
    result = cleaner._analyze_folder(
        str(folder),
        {
            "ignore_system_files": True,
            "system_files": list(cleaner.get_strategy_rule_ids("balanced")),
            "source_root": str(tmp_path),
        },
    )

    assert result is None


def test_empty_folder_cleaner_strategy_defaults():
    cleaner = EmptyFolderCleaner()

    conservative = cleaner.get_strategy_rule_ids("conservative")
    balanced = cleaner.get_strategy_rule_ids("balanced")
    aggressive = cleaner.get_strategy_rule_ids("aggressive")

    assert ".thumbnail" in conservative
    assert ".crdownload" in conservative
    assert ".hprof" in balanced
    assert ".aae" in balanced
    assert ".lnk" in balanced
    assert ".plist" not in balanced
    assert ".cue" not in balanced
    assert ".plist" in aggressive
    assert ".cue" in aggressive
    assert ".ctg" not in aggressive
    assert ".sub" not in aggressive


def test_empty_folder_cleaner_rule_tooltips_cover_safety_and_impact():
    cleaner = EmptyFolderCleaner()

    tooltip = cleaner.build_rule_tooltip(".aae")

    assert "用途：" in tooltip
    assert "安全性：" in tooltip
    assert "编辑记录" in tooltip

    shortcut_tooltip = cleaner.build_rule_tooltip(".lnk")
    assert "快捷方式" in shortcut_tooltip

    low_confidence_tooltip = cleaner.build_rule_tooltip(".mp4_128x96")
    assert "低置信度" in low_confidence_tooltip


def test_empty_folder_cleaner_extension_match_ignores_case_by_default(tmp_path):
    folder = tmp_path / "caps"
    folder.mkdir()
    (folder / "ERROR.LOG").write_text("demo", encoding="utf-8")

    cleaner = EmptyFolderCleaner()
    default_result = cleaner._analyze_folder(
        str(folder),
        {
            "ignore_system_files": True,
            "system_files": list(cleaner.get_strategy_rule_ids("balanced")),
            "ignore_extension_case": True,
            "source_root": str(tmp_path),
        },
    )
    strict_result = cleaner._analyze_folder(
        str(folder),
        {
            "ignore_system_files": True,
            "system_files": list(cleaner.get_strategy_rule_ids("balanced")),
            "ignore_extension_case": False,
            "source_root": str(tmp_path),
        },
    )

    assert default_result is not None
    assert default_result["type"] == "empty"
    assert strict_result is None


def test_empty_folder_cleaner_followup_parent_cleanup(tmp_path):
    root = tmp_path / "root"
    parent = root / "parent"
    child = parent / "child"
    child.mkdir(parents=True)
    (child / "cache.thumbnail").write_bytes(b"thumb")

    cleaner = EmptyFolderCleaner()
    options = {
        "ignore_system_files": True,
        "system_files": list(cleaner.get_strategy_rule_ids("balanced")),
        "move_small_folders": False,
        "source_root": str(root),
        "auto_repeat_cleanup": True,
        "max_repeat_rounds": cleaner.DEFAULT_MAX_REPEAT_ROUNDS,
    }

    scan_result = cleaner.scan_empty_folders(str(root), options)
    clean_result = cleaner.clean_until_stable(
        scan_result["empty_folders"],
        scan_result["small_folders"],
        options,
    )

    assert clean_result["deleted"] == 2
    assert clean_result["followup_deleted"] == 1
    assert clean_result["rounds"] == 2
    assert clean_result["stabilized"] is True
    assert parent.exists() is False


def test_empty_folder_cleaner_stops_at_max_repeat_rounds(tmp_path):
    root = tmp_path / "root"
    level1 = root / "level1"
    level2 = level1 / "level2"
    level3 = level2 / "level3"
    level3.mkdir(parents=True)
    (level3 / "cache.thumbnail").write_bytes(b"thumb")

    cleaner = EmptyFolderCleaner()
    options = {
        "ignore_system_files": True,
        "system_files": list(cleaner.get_strategy_rule_ids("balanced")),
        "move_small_folders": False,
        "source_root": str(root),
        "auto_repeat_cleanup": True,
        "max_repeat_rounds": 2,
    }

    scan_result = cleaner.scan_empty_folders(str(root), options)
    clean_result = cleaner.clean_until_stable(
        scan_result["empty_folders"],
        scan_result["small_folders"],
        options,
    )

    assert clean_result["deleted"] == 2
    assert clean_result["rounds"] == 2
    assert clean_result["stabilized"] is False
    assert level1.exists() is True
    assert level2.exists() is False


def test_empty_folder_cleaner_can_clean_matching_files_in_nonempty_folder(tmp_path):
    root = tmp_path / "root"
    folder = root / "mixed"
    folder.mkdir(parents=True)
    keep_file = folder / "keep.txt"
    clean_file = folder / "ERROR.LOG"
    keep_file.write_text("keep", encoding="utf-8")
    clean_file.write_text("remove", encoding="utf-8")

    cleaner = EmptyFolderCleaner()
    options = {
        "ignore_system_files": True,
        "system_files": list(cleaner.get_strategy_rule_ids("balanced")),
        "ignore_extension_case": True,
        "move_small_folders": False,
        "source_root": str(root),
        "auto_repeat_cleanup": True,
        "max_repeat_rounds": cleaner.DEFAULT_MAX_REPEAT_ROUNDS,
        "clean_matching_files_in_nonempty": True,
    }

    scan_result = cleaner.scan_empty_folders(str(root), options)
    clean_result = cleaner.clean_until_stable(
        scan_result["empty_folders"],
        scan_result["small_folders"],
        options,
        partial_folders=scan_result["partial_folders"],
    )

    assert len(scan_result["partial_folders"]) == 1
    assert clean_result["cleaned_files"] == 1
    assert clean_file.exists() is False
    assert keep_file.exists() is True
    assert folder.exists() is True


def test_empty_folder_cleaner_ui_strategy_and_tooltips():
    app = QApplication.instance() or QApplication([])
    window = EmptyFolderCleanerUI()

    assert window.strategy_combo.currentData() == "balanced"
    assert window.system_file_checks[".thumbnail"].isChecked() is True
    assert window.system_file_checks[".plist"].isChecked() is False
    assert "用途：" in window.system_file_checks[".thumbnail"].toolTip()
    assert window.ignore_extension_case_check.isChecked() is True
    assert window.clean_matching_files_in_nonempty_check.isChecked() is False


def test_empty_folder_cleaner_ui_switches_to_custom_after_manual_change():
    app = QApplication.instance() or QApplication([])
    window = EmptyFolderCleanerUI()

    window.system_file_checks[".thumbnail"].setChecked(False)

    assert window.strategy_combo.currentData() == "custom"


def test_empty_folder_cleaner_ui_small_folder_threshold_uses_kb():
    app = QApplication.instance() or QApplication([])
    window = EmptyFolderCleanerUI()

    assert window.size_threshold_spin.suffix() == " kB"
    assert window.size_threshold_spin.value() == 5

    window.move_small_folders_check.setChecked(True)
    window.size_threshold_spin.setValue(7)
    options = window.build_current_options()

    assert options["move_small_folders"] is True
    assert options["size_threshold"] == 7 * 1024


def test_empty_folder_cleaner_ui_builds_new_cleanup_options():
    app = QApplication.instance() or QApplication([])
    window = EmptyFolderCleanerUI()

    window.clean_matching_files_in_nonempty_check.setChecked(True)
    window.ignore_extension_case_check.setChecked(False)
    options = window.build_current_options()

    assert options["clean_matching_files_in_nonempty"] is True
    assert options["ignore_extension_case"] is False


def test_normalize_camera_model_handles_string_and_bytes():
    assert normalize_camera_model("Canon EOS R5") == "Canon EOS R5"
    assert normalize_camera_model(b"Canon EOS R5") == "Canon EOS R5"
    assert normalize_camera_model(["Canon EOS R5"]) == "Canon EOS R5"


def test_photo_converter_respects_single_dimension_limit(tmp_path):
    source = tmp_path / "input.jpg"
    output = tmp_path / "output.jpg"

    Image.new("RGB", (2000, 1000), "white").save(source)

    success, _, _, error = PhotoConverter.convert(
        str(source),
        str(output),
        {
            "format": "JPEG",
            "max_width": 1000,
            "max_height": None,
        },
    )

    assert success, error
    with Image.open(output) as image:
        assert image.width <= 1000


def test_batch_renamer_handles_chain_rename_safely(tmp_path):
    file_a = tmp_path / "A.txt"
    file_b = tmp_path / "B.txt"
    file_a.write_text("A", encoding="utf-8")
    file_b.write_text("B", encoding="utf-8")

    renamer = BatchRenamer()
    result = renamer.execute_rename(
        [
            {"original": str(file_a), "new": str(tmp_path / "B.txt"), "new_name": "B.txt"},
            {"original": str(file_b), "new": str(tmp_path / "C.txt"), "new_name": "C.txt"},
        ],
        handle_conflicts="skip",
    )

    assert result == {"success": 2, "failed": 0, "skipped": 0}
    assert not file_a.exists()
    assert (tmp_path / "B.txt").read_text(encoding="utf-8") == "A"
    assert (tmp_path / "C.txt").read_text(encoding="utf-8") == "B"


def test_batch_renamer_overwrite_replaces_external_target(tmp_path):
    original = tmp_path / "A.txt"
    target = tmp_path / "B.txt"
    original.write_text("new", encoding="utf-8")
    target.write_text("old", encoding="utf-8")

    renamer = BatchRenamer()
    result = renamer.execute_rename(
        [
            {"original": str(original), "new": str(target), "new_name": "B.txt"},
        ],
        handle_conflicts="overwrite",
    )

    assert result == {"success": 1, "failed": 0, "skipped": 0}
    assert not original.exists()
    assert target.read_text(encoding="utf-8") == "new"


def test_photo_converter_build_output_path_uses_rename_override(tmp_path):
    source = tmp_path / "input.jpg"
    source.write_bytes(b"demo")

    converter = PhotoConverter()
    output_path = converter._build_output_path(
        str(source),
        {
            "format": "JPEG",
            "output_dir": str(tmp_path / "out"),
            "keep_original": True,
            "rename_pattern": "{name}_converted",
            "rename_overrides": {str(source): "custom_name.png"},
        },
    )

    assert output_path.endswith("custom_name.jpg")


def test_photo_converter_build_output_path_respects_output_dir_when_not_keep_original(tmp_path):
    source = tmp_path / "input.jpg"
    output_dir = tmp_path / "out"
    source.write_bytes(b"demo")

    converter = PhotoConverter()
    output_path = converter._build_output_path(
        str(source),
        {
            "format": "PNG",
            "output_dir": str(output_dir),
            "keep_original": False,
            "rename_pattern": None,
            "rename_overrides": {},
        },
    )

    assert output_path == str(output_dir / "input.png")


def test_photo_converter_deletes_original_when_keep_original_false(tmp_path):
    source = tmp_path / "input.jpg"
    source.write_bytes(b"demo")
    output = tmp_path / "input.png"

    converter = PhotoConverter()
    original_convert = converter.convert

    def fake_convert(input_path, output_path, options=None):
        with open(output_path, "wb") as file:
            file.write(b"converted")
        return True, 4, len(b"converted"), None

    converter.convert = fake_convert
    converter.convert_photos(
        [str(source)],
        {
            "format": "PNG",
            "keep_original": False,
            "output_dir": None,
            "rename_pattern": None,
            "conflict_action": "覆盖",
        },
    )
    converter.convert = original_convert

    assert not source.exists()
    assert output.exists()


def test_convert_thread_reports_skipped_count():
    class DummyConverter:
        def __init__(self):
            self.processed_files = [{"input": "a", "original_size": 1, "output_size": 1}]
            self.errors = []
            self.skipped_count = 2

        def convert_photos(self, files, options, progress_callback=None, message_callback=None):
            return None

    converter = DummyConverter()
    thread = ConvertThread(converter, ["a"], {"pre_skipped_count": 1})
    captured = {}
    thread.finished.connect(lambda result: captured.update(result))
    thread.run()

    assert captured["skipped"] == 3


def test_photo_video_processor_uses_created_time_when_modified_fallback_disabled(tmp_path):
    file_path = tmp_path / "demo.mp4"
    file_path.write_bytes(b"demo")

    processor = PhotoVideoProcessor()
    file_info = processor.get_file_info_with_config(
        str(file_path),
        {
            "extract_date_from_filename": False,
            "use_modified_date": False,
        },
    )

    assert file_info["taken_time"] == file_info["created_time"]


def test_photo_video_processor_compare_mode_skips_duplicate_by_default(tmp_path):
    source = tmp_path / "source.jpg"
    target = tmp_path / "target.jpg"
    payload = b"same-content"
    target.write_bytes(payload)
    source.write_bytes(payload)

    processor = PhotoVideoProcessor()
    result = {"success": 0, "failed": 0, "skipped": 0, "duplicates_removed": 0}

    resolved_path, resolution = processor.resolve_target_conflict(
        {"path": str(source), "name": source.name},
        str(target),
        {"conflict_mode": 3, "copy_mode": False},
        result,
        None,
    )

    assert resolved_path is None
    assert resolution == "skipped"
    assert source.exists()
    assert target.exists()
    assert result["duplicates_removed"] == 0
    assert result["skipped"] == 1
    assert result["duplicates_skipped"] == 1
    assert result.get("duplicates_trashed", 0) == 0
    assert result.get("duplicates_quarantined", 0) == 0


def test_photo_video_processor_compare_mode_can_send_duplicate_to_trash(monkeypatch, tmp_path):
    source = tmp_path / "source.jpg"
    target = tmp_path / "target.jpg"
    payload = b"same-content"
    target.write_bytes(payload)
    source.write_bytes(payload)

    trashed = []

    def fake_send_to_trash(path):
        trashed.append(path)
        os.remove(path)

    monkeypatch.setattr(photo_video_processor_module, "TRASH_SUPPORT_AVAILABLE", True)
    monkeypatch.setattr(photo_video_processor_module, "send_path_to_trash", fake_send_to_trash)

    processor = PhotoVideoProcessor()
    result = {"success": 0, "failed": 0, "skipped": 0, "duplicates_removed": 0}

    resolved_path, resolution = processor.resolve_target_conflict(
        {"path": str(source), "name": source.name},
        str(target),
        {"conflict_mode": 3, "copy_mode": False, "compare_duplicate_action": "trash"},
        result,
        None,
    )

    assert resolved_path is None
    assert resolution == "deduplicated"
    assert trashed == [str(source)]
    assert not source.exists()
    assert target.exists()
    assert result["duplicates_removed"] == 1
    assert result["duplicates_trashed"] == 1


def test_photo_video_processor_compare_mode_can_move_duplicate_to_quarantine(tmp_path):
    source_root = tmp_path / "source"
    target_root = tmp_path / "target"
    quarantine_root = tmp_path / "quarantine"
    source_dir = source_root / "sub"
    source_dir.mkdir(parents=True)
    target_root.mkdir()
    source = source_dir / "source.jpg"
    target = target_root / "target.jpg"
    payload = b"same-content"
    target.write_bytes(payload)
    source.write_bytes(payload)

    processor = PhotoVideoProcessor()
    result = {"success": 0, "failed": 0, "skipped": 0, "duplicates_removed": 0}

    resolved_path, resolution = processor.resolve_target_conflict(
        {"path": str(source), "name": source.name},
        str(target),
        {
            "conflict_mode": 3,
            "copy_mode": False,
            "source_path": str(source_root),
            "compare_duplicate_action": "quarantine",
            "compare_duplicate_dir": str(quarantine_root),
            "compare_duplicate_preserve_relative": True,
        },
        result,
        None,
    )

    assert resolved_path is None
    assert resolution == "deduplicated"
    assert not source.exists()
    assert (quarantine_root / "sub" / "source.jpg").exists()
    assert result["duplicates_removed"] == 1
    assert result["duplicates_quarantined"] == 1


def test_photo_video_processor_only_with_capture_metadata_filters_non_metadata_files(monkeypatch, tmp_path):
    source_root = tmp_path / "source"
    target_root = tmp_path / "target"
    source_root.mkdir()
    target_root.mkdir()

    processor = PhotoVideoProcessor()
    processed_names = []

    monkeypatch.setattr(
        processor,
        "scan_all_files",
        lambda *args, **kwargs: [
            {
                "path": str(source_root / "with-exif.jpg"),
                "name": "with-exif.jpg",
                "ext": ".jpg",
                "type": "image",
                "has_exif_info": True,
                "taken_time": datetime(2024, 1, 2, 3, 4, 5),
            },
            {
                "path": str(source_root / "no-exif.jpg"),
                "name": "no-exif.jpg",
                "ext": ".jpg",
                "type": "image",
                "has_exif_info": False,
                "taken_time": datetime(2024, 1, 2, 3, 4, 5),
            },
            {
                "path": str(source_root / "clip.mp4"),
                "name": "clip.mp4",
                "ext": ".mp4",
                "type": "video",
                "has_exif_info": False,
                "taken_time": datetime(2024, 1, 2, 3, 4, 5),
            },
        ],
    )

    def fake_process_single_file(file_info, config, result, message_callback):
        processed_names.append(file_info["name"])
        result["success"] += 1

    monkeypatch.setattr(processor, "process_single_file", fake_process_single_file)

    result = processor.process(
        {
            "source_path": str(source_root),
            "target_path": str(target_root),
            "selected_formats": [".jpg", ".mp4"],
            "conflict_mode": 1,
            "copy_mode": True,
            "extract_special": True,
            "only_with_capture_metadata": True,
            "create_log": False,
        }
    )

    assert processed_names == ["with-exif.jpg"]
    assert result["total"] == 1
    assert result["success"] == 1


def test_photo_video_processor_only_with_capture_metadata_keeps_special_formats_until_extraction(monkeypatch, tmp_path):
    source_root = tmp_path / "source"
    target_root = tmp_path / "target"
    source_root.mkdir()
    target_root.mkdir()

    processor = PhotoVideoProcessor()
    processed_names = []

    monkeypatch.setattr(
        processor,
        "scan_all_files",
        lambda *args, **kwargs: [
            {
                "path": str(source_root / "sample.livp"),
                "name": "sample.livp",
                "ext": ".livp",
                "type": "video",
                "has_exif_info": False,
                "taken_time": datetime(2024, 1, 2, 3, 4, 5),
            },
        ],
    )
    monkeypatch.setattr(
        processor,
        "extract_special_format",
        lambda *args, **kwargs: [
            {
                "path": str(source_root / "IMG_1.JPG"),
                "name": "IMG_1.JPG",
                "ext": ".jpg",
                "type": "image",
                "has_exif_info": True,
                "taken_time": datetime(2024, 1, 2, 3, 4, 5),
            }
        ],
    )

    def fake_process_single_file(file_info, config, result, message_callback):
        processed_names.append(file_info["name"])
        result["success"] += 1

    monkeypatch.setattr(processor, "process_single_file", fake_process_single_file)

    result = processor.process(
        {
            "source_path": str(source_root),
            "target_path": str(target_root),
            "selected_formats": [".livp"],
            "conflict_mode": 1,
            "copy_mode": True,
            "extract_special": True,
            "only_with_capture_metadata": True,
            "create_log": False,
        }
    )

    assert processed_names == ["IMG_1.JPG"]
    assert result["success"] == 1


def test_photo_video_processor_reads_mp4_container_creation_time(tmp_path):
    video_file = tmp_path / "sample.mp4"
    creation_seconds = int((datetime(2024, 1, 2, 3, 4, 5) - datetime(1904, 1, 1)).total_seconds())

    mvhd_payload = (
        b"\x00\x00\x00\x00"
        + struct.pack(">I", creation_seconds)
        + struct.pack(">I", creation_seconds)
        + b"\x00\x00\x03\xe8"
        + b"\x00\x00\x00\x00"
    )
    mvhd_box = struct.pack(">I4s", 8 + len(mvhd_payload), b"mvhd") + mvhd_payload
    moov_box = struct.pack(">I4s", 8 + len(mvhd_box), b"moov") + mvhd_box
    ftyp_payload = b"isom\x00\x00\x02\x00isomiso2"
    ftyp_box = struct.pack(">I4s", 8 + len(ftyp_payload), b"ftyp") + ftyp_payload
    video_file.write_bytes(ftyp_box + moov_box)

    processor = PhotoVideoProcessor()

    assert processor.get_video_taken_time(str(video_file)) == datetime(2024, 1, 2, 3, 4, 5)


def test_photo_video_processor_safe_replace_backs_up_old_target(tmp_path):
    source_dir = tmp_path / "incoming"
    target_dir = tmp_path / "target"
    backup_dir = tmp_path / "backup"
    source_dir.mkdir()
    target_dir.mkdir()

    source = source_dir / "sample.jpg"
    target = target_dir / "sample.jpg"
    source.write_bytes(b"new-content")
    target.write_bytes(b"old-content")

    processor = PhotoVideoProcessor()
    result = {"success": 0, "failed": 0, "skipped": 0, "duplicates_removed": 0}
    processor.process_single_file(
        {
            "path": str(source),
            "name": source.name,
            "ext": ".jpg",
            "type": "image",
            "taken_time": datetime(2024, 1, 2, 3, 4, 5),
        },
        {
            "target_path": str(target_dir),
            "classify_by": 4,
            "rename": False,
            "conflict_mode": 2,
            "copy_mode": False,
            "replace_backup_dir": str(backup_dir),
            "replace_backup_preserve_relative": True,
            "raw_formats": [],
            "compressed_formats": [],
        },
        result,
        None,
    )

    assert result["success"] == 1
    assert not source.exists()
    assert target.read_bytes() == b"new-content"
    assert (backup_dir / "sample.jpg").read_bytes() == b"old-content"


def test_photo_video_processor_safe_replace_keeps_target_when_temp_copy_fails(tmp_path, monkeypatch):
    source_dir = tmp_path / "incoming"
    target_dir = tmp_path / "target"
    source_dir.mkdir()
    target_dir.mkdir()

    source = source_dir / "sample.jpg"
    target = target_dir / "sample.jpg"
    source.write_bytes(b"new-content")
    target.write_bytes(b"old-content")

    original_copy2 = photo_video_processor_module.shutil.copy2

    def failing_copy2(src, dst, *args, **kwargs):
        if os.path.basename(dst).startswith("_replace_"):
            raise OSError("disk full")
        return original_copy2(src, dst, *args, **kwargs)

    monkeypatch.setattr(photo_video_processor_module.shutil, "copy2", failing_copy2)

    processor = PhotoVideoProcessor()
    result = {"success": 0, "failed": 0, "skipped": 0, "duplicates_removed": 0}
    processor.process_single_file(
        {
            "path": str(source),
            "name": source.name,
            "ext": ".jpg",
            "type": "image",
            "taken_time": datetime(2024, 1, 2, 3, 4, 5),
        },
        {
            "target_path": str(target_dir),
            "classify_by": 4,
            "rename": False,
            "conflict_mode": 2,
            "copy_mode": False,
            "replace_backup_dir": str(tmp_path / "backup"),
            "replace_backup_preserve_relative": True,
            "raw_formats": [],
            "compressed_formats": [],
        },
        result,
        None,
    )

    assert result["failed"] == 1
    assert source.exists()
    assert target.read_bytes() == b"old-content"


def test_photo_video_processor_classify_year_month_variants_are_distinct():
    processor = PhotoVideoProcessor()
    file_info = {
        "ext": ".jpg",
        "type": "image",
        "taken_time": datetime(2024, 3, 1, 12, 0, 0),
    }
    config = {
        "target_path": "/tmp/out",
        "raw_formats": [],
        "compressed_formats": [],
    }

    path_yyyymm = processor.get_target_directory(file_info, {**config, "classify_by": 5})
    path_yyyy_mm = processor.get_target_directory(file_info, {**config, "classify_by": 6})

    assert path_yyyymm.endswith("202403")
    assert path_yyyy_mm.endswith("2024_03")


def test_photo_video_processor_classify_by_metadata_year_month():
    processor = PhotoVideoProcessor()
    base_config = {
        "target_path": "/tmp/out",
        "raw_formats": [],
        "compressed_formats": [],
        "classify_by": 11,
    }
    photo_file = {
        "ext": ".jpg",
        "type": "image",
        "taken_time": datetime(2024, 3, 1, 12, 0, 0),
        "has_capture_metadata": True,
    }
    pic_file = {
        "ext": ".jpg",
        "type": "image",
        "taken_time": datetime(2024, 3, 1, 12, 0, 0),
        "has_capture_metadata": False,
    }

    photo_path = processor.get_target_directory(photo_file, base_config)
    pic_path = processor.get_target_directory(pic_file, base_config)

    assert photo_path.endswith(os.path.join("PHOTO", "202403"))
    assert pic_path.endswith(os.path.join("PIC", "202403"))


def test_photo_video_processor_classify_by_media_bucket_year_month():
    processor = PhotoVideoProcessor()
    base_config = {
        "target_path": "/tmp/out",
        "raw_formats": [],
        "compressed_formats": [],
        "classify_by": 12,
    }

    cases = [
        (
            {
                "ext": ".png",
                "type": "image",
                "taken_time": datetime(2024, 1, 1, 12, 0, 0),
                "has_capture_metadata": False,
            },
            os.path.join("PIC", "202401"),
        ),
        (
            {
                "ext": ".jpg",
                "type": "image",
                "taken_time": datetime(2024, 2, 1, 12, 0, 0),
                "has_capture_metadata": True,
            },
            os.path.join("PHOTO", "202402"),
        ),
        (
            {
                "ext": ".cr3",
                "type": "image",
                "taken_time": datetime(2024, 3, 1, 12, 0, 0),
                "has_capture_metadata": True,
            },
            os.path.join("RAW", "202403"),
        ),
        (
            {
                "ext": ".mp4",
                "type": "video",
                "taken_time": datetime(2024, 4, 1, 12, 0, 0),
                "has_capture_metadata": False,
            },
            os.path.join("VIDEO", "202404"),
        ),
        (
            {
                "ext": ".mov",
                "type": "video",
                "taken_time": datetime(2024, 5, 1, 12, 0, 0),
                "has_capture_metadata": True,
            },
            os.path.join("REC", "202405"),
        ),
    ]

    for file_info, expected_suffix in cases:
        target_path = processor.get_target_directory(file_info, base_config)
        assert target_path.endswith(expected_suffix)


def test_env_checker_tracks_heif_and_trash_optional_packages():
    optional_names = {package_name for package_name, _ in env_checker_module.OPTIONAL_PACKAGES}
    assert "pillow-heif" in optional_names
    assert "send2trash" in optional_names


def test_convert_photo_rejects_multiframe_to_single_frame_output(tmp_path):
    source = tmp_path / "animated.gif"
    output = tmp_path / "animated.jpg"

    frame1 = Image.new("RGB", (100, 100), "red")
    frame2 = Image.new("RGB", (100, 100), "blue")
    frame1.save(source, save_all=True, append_images=[frame2], duration=100, loop=0)

    success, _, _, error = photo_converter_module.convert_photo(
        str(source),
        str(output),
        format="JPEG",
    )

    assert not success
    assert "多帧" in error


def test_photo_video_processor_stop_processing_sets_flag():
    processor = PhotoVideoProcessor()
    processor.stop_processing()
    assert processor.stop_requested is True


def test_photo_video_organizer_preview_uses_core_folder_logic():
    app = QApplication.instance() or QApplication([])
    organizer = PhotoVideoOrganizer()
    organizer.classify_combo.setCurrentIndex(6)
    organizer.folder_prefix = "[P]_"
    organizer.folder_suffix = "_S"
    preview_text = organizer._generate_preview_text()

    assert "2023_01" in preview_text
    assert "[P]_2024_03_S" in preview_text


def test_photo_video_organizer_preview_shows_metadata_buckets():
    app = QApplication.instance() or QApplication([])
    organizer = PhotoVideoOrganizer()
    organizer.classify_combo.setCurrentIndex(11)

    preview_text = organizer._generate_preview_text()

    assert "PHOTO" in preview_text
    assert "PIC" in preview_text
    assert "202301" in preview_text
    assert "202403" in preview_text


def test_photo_video_organizer_preview_shows_media_buckets():
    app = QApplication.instance() or QApplication([])
    organizer = PhotoVideoOrganizer()
    organizer.classify_combo.setCurrentIndex(12)

    preview_text = organizer._generate_preview_text()

    assert "PIC" in preview_text
    assert "PHOTO" in preview_text
    assert "RAW" in preview_text
    assert "VIDEO" in preview_text
    assert "REC" in preview_text
    assert "202401" in preview_text
    assert "202403" in preview_text


def test_photo_video_organizer_compare_duplicate_options_follow_mode():
    app = QApplication.instance() or QApplication([])
    organizer = PhotoVideoOrganizer()

    assert organizer.compare_duplicate_action_combo.isEnabled() is False

    organizer.compare_radio.setChecked(True)
    assert organizer.compare_duplicate_action_combo.isEnabled() is True
    assert "推荐" in organizer.compare_duplicate_hint_label.text()

    organizer.copy_mode_check.setChecked(True)
    assert organizer.compare_duplicate_action_combo.isEnabled() is False
    assert "复制模式下" in organizer.compare_duplicate_hint_label.text()


def test_photo_video_organizer_conflict_panels_follow_checked_mode():
    app = QApplication.instance() or QApplication([])
    organizer = PhotoVideoOrganizer()

    organizer.replace_radio.setChecked(True)
    app.processEvents()
    assert organizer.conflict_group.checkedId() == 2
    assert organizer.replace_options_widget.isHidden() is False
    assert organizer.compare_options_widget.isHidden() is True

    organizer.compare_radio.setChecked(True)
    app.processEvents()
    assert organizer.conflict_group.checkedId() == 3
    assert organizer.replace_options_widget.isHidden() is True
    assert organizer.compare_options_widget.isHidden() is False


def test_photo_video_organizer_capture_metadata_option_exists():
    app = QApplication.instance() or QApplication([])
    organizer = PhotoVideoOrganizer()

    assert organizer.only_with_capture_metadata_check.text() == "仅整理带拍摄元数据的文件"
    assert "MP4/MOV/3GP/3G2/M4V" in organizer.only_with_capture_metadata_check.toolTip()
    assert "源文件更早" in organizer.compare_radio.toolTip()


def test_photo_video_organizer_compare_duplicate_quarantine_controls_enable_with_selection():
    app = QApplication.instance() or QApplication([])
    organizer = PhotoVideoOrganizer()

    organizer.compare_radio.setChecked(True)
    organizer.compare_duplicate_action_combo.setCurrentIndex(
        organizer.compare_duplicate_action_combo.findData("quarantine")
    )

    assert organizer.compare_duplicate_dir_btn.isEnabled() is True
    assert organizer.compare_duplicate_preserve_check.isEnabled() is True


def test_dependency_installer_base_selection_uses_only_base_packages():
    app = QApplication.instance() or QApplication([])
    dialog = DependencyInstallerDialog()

    dialog.package_status_cache = {
        "PyQt6": {"installed": False, "outdated": False},
        "Pillow": {"installed": True, "outdated": True},
        "imagehash": {"installed": False, "outdated": False},
        "rawpy": {"installed": False, "outdated": False},
        "pillow-heif": {"installed": False, "outdated": False},
        "send2trash": {"installed": False, "outdated": False},
        "pytest": {"installed": False, "outdated": False},
        "black": {"installed": False, "outdated": False},
        "flake8": {"installed": False, "outdated": False},
    }
    dialog.select_base_packages()
    selected = set(dialog.get_selected_package_names())

    assert selected == set(env_checker_module.get_base_package_names())


def test_dependency_installer_identifies_actionable_selected_packages():
    app = QApplication.instance() or QApplication([])
    dialog = DependencyInstallerDialog()

    dialog.package_status_cache = {
        "PyQt6": {"installed": True, "outdated": False},
        "Pillow": {"installed": True, "outdated": True},
        "imagehash": {"installed": False, "outdated": False},
        "rawpy": {"installed": True, "outdated": False},
        "pillow-heif": {"installed": False, "outdated": False},
        "send2trash": {"installed": True, "outdated": False},
        "pytest": {"installed": True, "outdated": False},
        "black": {"installed": True, "outdated": False},
        "flake8": {"installed": True, "outdated": False},
    }

    dialog._set_selected_package_names(["PyQt6", "Pillow", "imagehash"])

    assert set(dialog.get_actionable_selected_package_names()) == {"Pillow", "imagehash"}
    assert set(dialog.get_skipped_selected_package_names()) == {"PyQt6"}


def test_main_window_dependency_button_reflects_missing_optional(monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(main_window_module, "check_environment", lambda: (True, [], ["send2trash"]))

    window = main_window_module.MainWindow()

    assert "缺 1" in window.dependency_btn.text()
    assert "send2trash" in window.dependency_btn.toolTip()


def test_main_window_dependency_installer_is_non_modal(monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(main_window_module.DependencyInstallerDialog, "request_status_refresh", lambda self: None)

    window = main_window_module.MainWindow()
    window.open_dependency_installer()
    app.processEvents()

    assert window.dependency_dialog is not None
    assert window.dependency_dialog.isVisible() is True
    assert window.dependency_dialog.windowModality() == Qt.WindowModality.NonModal


def test_file_statistics_delete_paths_uses_trash(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    file_path = tmp_path / "demo.txt"
    file_path.write_text("demo", encoding="utf-8")

    def fake_trash(path):
        os.remove(path)

    monkeypatch.setattr(file_statistics_module, "send_path_to_trash", fake_trash)

    window = FileStatistics()
    deleted_count, failed_items, deleted_paths = window._delete_paths([str(file_path)], use_trash=True)

    assert deleted_count == 1
    assert failed_items == []
    assert deleted_paths == [str(file_path)]
    assert not file_path.exists()


def test_file_statistics_delete_paths_filters_nested_folder_targets(tmp_path):
    app = QApplication.instance() or QApplication([])
    root = tmp_path / "root"
    nested = root / "nested"
    nested.mkdir(parents=True)
    child_file = nested / "demo.txt"
    child_file.write_text("demo", encoding="utf-8")

    window = FileStatistics()
    deleted_count, failed_items, deleted_paths = window._delete_paths([str(root), str(child_file)], use_trash=False)

    assert deleted_count == 1
    assert failed_items == []
    assert deleted_paths == [str(root)]
    assert not root.exists()


def test_file_statistics_delete_selected_files_only_removes_successful_paths(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    root = tmp_path / "root"
    root.mkdir()
    removed_file = root / "removed.txt"
    kept_file = root / "kept.txt"
    removed_file.write_text("a", encoding="utf-8")
    kept_file.write_text("b", encoding="utf-8")

    window = FileStatistics()
    window.current_path = str(root)
    window.file_data = {
        ".txt": [
            {"path": str(removed_file), "name": removed_file.name, "ext": ".txt", "size": 1},
            {"path": str(kept_file), "name": kept_file.name, "ext": ".txt", "size": 1},
        ]
    }
    monkeypatch.setattr(window, "get_selected_file_paths", lambda: [str(removed_file), str(kept_file)])
    monkeypatch.setattr(window, "_confirm_delete_operation", lambda *args, **kwargs: (True, False))
    monkeypatch.setattr(
        window,
        "_delete_paths",
        lambda paths, use_trash: (1, [(str(kept_file), "占用中")], [str(removed_file)]),
    )
    monkeypatch.setattr(window, "_show_delete_result", lambda *args, **kwargs: None)
    monkeypatch.setattr(window, "refresh_statistics_view_from_memory", lambda: None)

    window.delete_selected_files()

    remaining_paths = [item["path"] for item in window.file_data[".txt"]]
    assert str(removed_file) not in remaining_paths
    assert str(kept_file) in remaining_paths


def test_file_statistics_delete_folder_items_only_removes_successful_paths(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    root = tmp_path / "root"
    folder_a = root / "a"
    folder_b = root / "b"
    folder_a.mkdir(parents=True)
    folder_b.mkdir(parents=True)
    removed_file = folder_a / "removed.txt"
    kept_file = folder_b / "kept.txt"
    removed_file.write_text("a", encoding="utf-8")
    kept_file.write_text("b", encoding="utf-8")

    window = FileStatistics()
    window.current_path = str(root)
    window.current_folder_path = str(root)
    window.file_data = {
        ".txt": [
            {"path": str(removed_file), "name": removed_file.name, "ext": ".txt", "size": 1},
            {"path": str(kept_file), "name": kept_file.name, "ext": ".txt", "size": 1},
        ]
    }
    monkeypatch.setattr(window, "_confirm_delete_operation", lambda *args, **kwargs: (True, False))
    monkeypatch.setattr(
        window,
        "_delete_paths",
        lambda paths, use_trash: (1, [(str(folder_b), "占用中")], [str(folder_a)]),
    )
    monkeypatch.setattr(window, "_show_delete_result", lambda *args, **kwargs: None)
    monkeypatch.setattr(window, "show_folder_view", lambda path: None)
    monkeypatch.setattr(window, "refresh_statistics_view_from_memory", lambda: None)

    window.delete_folder_items(
        [
            {"path": str(folder_a), "is_folder": True},
            {"path": str(folder_b), "is_folder": True},
        ]
    )

    remaining_paths = [item["path"] for item in window.file_data[".txt"]]
    assert str(removed_file) not in remaining_paths
    assert str(kept_file) in remaining_paths


def test_file_statistics_paste_copy_in_same_folder_creates_unique_name(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    source = tmp_path / "demo.txt"
    source.write_text("demo", encoding="utf-8")

    window = FileStatistics()
    window.current_folder_path = str(tmp_path)
    window.stacked_widget.setCurrentIndex(1)
    window.clipboard_files = [str(source)]
    window.clipboard_operation = 'copy'
    monkeypatch.setattr(window, "refresh_current_folder", lambda: None)

    window.paste_clipboard_items()

    duplicate = tmp_path / "demo_1.txt"
    assert duplicate.exists()
    assert duplicate.read_text(encoding="utf-8") == "demo"


def test_file_statistics_paste_skip_conflict_keeps_existing_item(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    source = tmp_path / "demo.txt"
    source.write_text("demo", encoding="utf-8")

    window = FileStatistics()
    window.current_folder_path = str(tmp_path)
    window.stacked_widget.setCurrentIndex(1)
    window.clipboard_files = [str(source)]
    window.clipboard_operation = 'copy'
    window.paste_conflict_combo.setCurrentIndex(window.paste_conflict_combo.findData("skip"))
    monkeypatch.setattr(window, "refresh_current_folder", lambda: None)

    window.paste_clipboard_items()

    assert not (tmp_path / "demo_1.txt").exists()
    assert source.read_text(encoding="utf-8") == "demo"
    assert "跳过 1 个项目" in window.status_label.text()


def test_platform_utils_roundtrip_file_clipboard(tmp_path):
    app = QApplication.instance() or QApplication([])
    source = tmp_path / "demo.txt"
    source.write_text("demo", encoding="utf-8")

    success, _ = platform_utils_module.set_file_clipboard([str(source)], "cut")
    paths, operation = platform_utils_module.get_file_clipboard_paths()

    assert success is True
    assert os.path.abspath(str(source)) in paths
    assert operation in {"copy", "cut"}


def test_file_statistics_reads_external_clipboard_for_paste(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    source_dir = tmp_path / "source"
    target_dir = tmp_path / "target"
    source_dir.mkdir()
    target_dir.mkdir()
    source = source_dir / "demo.txt"
    source.write_text("demo", encoding="utf-8")

    window = FileStatistics()
    window.current_folder_path = str(target_dir)
    window.stacked_widget.setCurrentIndex(1)
    window.clipboard_files = []
    window.clipboard_operation = None
    monkeypatch.setattr(window, "refresh_current_folder", lambda: None)

    platform_utils_module.set_file_clipboard([str(source)], "copy")
    window.update_paste_availability()
    window.paste_clipboard_items()

    pasted = target_dir / "demo.txt"
    assert pasted.exists()
    assert pasted.read_text(encoding="utf-8") == "demo"


def test_file_statistics_folder_filter_hides_non_matching_rows(tmp_path):
    app = QApplication.instance() or QApplication([])
    folder = tmp_path / "folder"
    folder.mkdir()
    (folder / "alpha.txt").write_text("a", encoding="utf-8")
    (folder / "beta.txt").write_text("b", encoding="utf-8")

    window = FileStatistics()
    window.show_folder_view(str(folder))
    window.folder_filter_edit.setText("alpha")
    app.processEvents()

    hidden_rows = []
    visible_rows = []
    for row in range(window.folder_table.rowCount()):
        name_item = window.folder_table.item(row, 0)
        if not name_item:
            continue
        raw_name = name_item.data(Qt.ItemDataRole.UserRole + 1) or name_item.text()
        if window.folder_table.isRowHidden(row):
            hidden_rows.append(raw_name)
        else:
            visible_rows.append(raw_name)

    assert "alpha.txt" in visible_rows
    assert "beta.txt" in hidden_rows
    assert "1 / 2" in window.folder_filter_count_label.text()


def test_file_statistics_folder_sort_is_preserved_on_refresh(tmp_path):
    app = QApplication.instance() or QApplication([])
    folder = tmp_path / "folder"
    folder.mkdir()
    (folder / "alpha.txt").write_text("a", encoding="utf-8")
    (folder / "beta.txt").write_text("b", encoding="utf-8")

    window = FileStatistics()
    window.current_folder_sort_column = 0
    window.current_folder_sort_order = Qt.SortOrder.DescendingOrder
    window.show_folder_view(str(folder))
    window.refresh_current_folder()

    ordered_names = []
    for row in range(window.folder_table.rowCount()):
        name_item = window.folder_table.item(row, 0)
        type_item = window.folder_table.item(row, 1)
        if not name_item or not type_item or type_item.text() == "上级目录":
            continue
        ordered_names.append(name_item.data(Qt.ItemDataRole.UserRole + 1))

    assert ordered_names[:2] == ["beta.txt", "alpha.txt"]


def test_file_statistics_clear_cache_only_removes_matching_subtree(tmp_path):
    app = QApplication.instance() or QApplication([])
    root = tmp_path / "root"
    sibling = tmp_path / "root-other"
    root.mkdir()
    sibling.mkdir()

    window = FileStatistics()
    root_cache = str(root / "child")
    sibling_cache = str(sibling / "child")
    window.folder_size_cache = {
        root_cache: {"timestamp": 0, "mtime": 0},
        sibling_cache: {"timestamp": 0, "mtime": 0},
    }

    window._clear_cache_for_path(str(root))

    assert root_cache not in window.folder_size_cache
    assert sibling_cache in window.folder_size_cache


def test_file_statistics_incremental_changes_ignore_paths_outside_scan_root(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    scan_root = tmp_path / "scan-root"
    external_root = tmp_path / "external"
    scan_root.mkdir()
    external_root.mkdir()
    scanned_file = scan_root / "keep.txt"
    external_file = external_root / "outside.txt"
    scanned_file.write_text("keep", encoding="utf-8")
    external_file.write_text("outside", encoding="utf-8")

    window = FileStatistics()
    window.current_path = str(scan_root)
    window.file_data = {
        ".txt": [
            {
                "path": str(scanned_file),
                "name": scanned_file.name,
                "ext": ".txt",
                "size": scanned_file.stat().st_size,
            }
        ]
    }
    monkeypatch.setattr(window, "refresh_statistics_view_from_memory", lambda: None)

    window.apply_incremental_file_data_changes(removed_paths=[str(external_file)])

    assert window.file_data[".txt"][0]["path"] == str(scanned_file)


def test_file_statistics_ignores_stale_folder_size_updates(tmp_path):
    app = QApplication.instance() or QApplication([])
    folder = tmp_path / "folder"
    folder.mkdir()

    window = FileStatistics()
    window.folder_table_generation = 2
    window.pending_folders = 1
    window.completed_folders = 0
    window.folder_table.setRowCount(1)
    name_item = file_statistics_module.QTableWidgetItem("folder")
    name_item.setData(Qt.ItemDataRole.UserRole, str(folder))
    window.folder_table.setItem(0, 0, name_item)

    window.update_folder_size(
        str(folder),
        {"size": 10, "disk_usage": 10, "files": 1, "folders": 0},
        generation=1,
    )

    assert window.completed_folders == 0
    assert window.folder_table.item(0, 2) is None


def test_file_statistics_context_menu_enables_paste_from_system_clipboard(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    folder = tmp_path / "folder"
    folder.mkdir()

    captured_actions = []

    class FakeMenu:
        def __init__(self, parent=None):
            self.parent = parent

        def addAction(self, action):
            captured_actions.append(action)

        def addSeparator(self):
            return None

        def exec(self, *args, **kwargs):
            return None

    window = FileStatistics()
    window.current_folder_path = str(folder)
    window.stacked_widget.setCurrentIndex(1)
    window.clipboard_files = []
    window.clipboard_operation = None
    monkeypatch.setattr(file_statistics_module, "QMenu", FakeMenu)
    monkeypatch.setattr(window, "get_effective_clipboard_state", lambda: ([str(folder / "demo.txt")], "copy"))

    window.show_folder_context_menu(window.folder_table.rect().center())

    assert captured_actions
    assert captured_actions[0].text() == "粘贴"
    assert captured_actions[0].isEnabled() is True


def test_open_file_location_uses_safe_windows_arguments(monkeypatch):
    captured = {}

    def fake_popen(args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        class DummyProcess:
            pass
        return DummyProcess()

    monkeypatch.setattr(platform_utils_module, "IS_WINDOWS", True)
    monkeypatch.setattr(platform_utils_module, "IS_MACOS", False)
    monkeypatch.setattr(platform_utils_module, "IS_LINUX", False)
    monkeypatch.setattr(platform_utils_module.subprocess, "Popen", fake_popen)

    result = platform_utils_module.open_file_location(r'C:\demo folder\file.txt')

    assert result is True
    assert captured["args"] == ["explorer", r"/select,C:\demo folder\file.txt"]
    assert "shell" not in captured["kwargs"]


def test_raw_unsupported_technical_options_are_disabled():
    app = QApplication.instance() or QApplication([])
    dialog = RawProcessingDialog()

    assert dialog.fast_load_check.isEnabled() is False
    assert dialog.use_camera_matrix_check.isEnabled() is False


def test_photo_video_processor_hash_fragment_selection():
    processor = PhotoVideoProcessor()
    digest = "abcdef1234567890"

    assert processor.get_hash_fragment(digest, "前N位", 4) == "abcd"
    assert processor.get_hash_fragment(digest, "后N位", 8) == "34567890"


def test_photo_video_processor_hash_appended_to_timestamp(monkeypatch):
    """校验码是附加到任意时间戳格式后面的，不是单独一种格式。"""
    processor = PhotoVideoProcessor()
    monkeypatch.setattr(
        processor, "calculate_file_hash",
        lambda path, algorithm_name="MD5", chunk_size=65536: "abcdef1234567890"
    )

    file_info = {
        "path": "/tmp/demo.jpg",
        "name": "demo.jpg",
        "ext": ".jpg",
        "type": "image",
        "taken_time": datetime(2024, 1, 2, 3, 4, 5),
    }
    base_config = {
        "rename": True,
        "rename_append_hash": True,
        "rename_hash_algorithm": "SHA-256",
        "rename_hash_position": "前N位",
        "rename_hash_length": 8,
        "use_type_prefix": False,
        "prefix": "",
        "suffix": "",
        "rename_numbering": 0,
    }

    # 和任何时间戳格式都能组合
    for fmt, expected_ts in [
        ("YYYYMMDD_HHMMSS", "20240102_030405"),
        ("YYYYMMDD", "20240102"),
    ]:
        result = processor.get_target_filename(file_info, {**base_config, "rename_format": fmt})
        assert result == f"{expected_ts}_abcdef12.jpg", f"格式 {fmt} 结果不符"


def test_photo_video_organizer_hash_rename_defaults():
    app = QApplication.instance() or QApplication([])
    organizer = PhotoVideoOrganizer()

    assert organizer.rename_append_hash is False
    assert organizer.rename_hash_algorithm == "SHA-256"
    assert organizer.rename_hash_position == "前N位"
    assert organizer.rename_hash_length == 8


def test_photo_video_processor_blake3_hash_or_fallback(tmp_path):
    processor = PhotoVideoProcessor()
    test_file = tmp_path / "sample.jpg"
    test_file.write_bytes(b"hello blake3")

    digest = processor.calculate_file_hash(str(test_file), "BLAKE3")
    assert len(digest) >= 8, "摘要长度至少应能截出 8 位"
    assert all(c in "0123456789abcdef" for c in digest), "摘要应为十六进制字符串"


def test_photo_video_processor_hash_io_error_propagates(monkeypatch):
    """哈希计算失败应向上传播，而不是悄悄降级。"""
    processor = PhotoVideoProcessor()

    def boom(*args, **kwargs):
        raise OSError("磁盘读取失败")

    monkeypatch.setattr(processor, "calculate_file_hash", boom)

    file_info = {
        "path": "/tmp/test.jpg",
        "name": "test.jpg",
        "ext": ".jpg",
        "type": "image",
        "taken_time": datetime(2024, 3, 15, 10, 20, 30),
    }
    config = {
        "rename": True,
        "rename_format": "YYYYMMDD_HHMMSS",
        "rename_append_hash": True,
        "rename_hash_algorithm": "SHA-256",
        "rename_hash_position": "前N位",
        "rename_hash_length": 8,
        "use_type_prefix": False,
        "prefix": "",
        "suffix": "",
        "rename_numbering": 0,
    }
    import pytest
    with pytest.raises(OSError):
        processor.get_target_filename(file_info, config)


def test_photo_video_processor_hash_chunk_size_default():
    processor = PhotoVideoProcessor()
    import inspect
    sig = inspect.signature(processor.calculate_file_hash)
    assert sig.parameters["chunk_size"].default == 65536, "chunk_size 默认值应为 64KB"


def test_resolve_raw_output_settings_rejects_unsafe_output_combinations():
    try:
        resolve_raw_output_settings("JPEG", {"colorspace": "Adobe RGB", "bit_depth": "8位"})
    except ValueError as error:
        assert "TIFF" in str(error)
    else:
        raise AssertionError("expected Adobe RGB + JPEG to be rejected")

    try:
        resolve_raw_output_settings("JPEG", {"colorspace": "sRGB", "bit_depth": "16位"})
    except ValueError as error:
        assert "PNG 或 TIFF" in str(error)
    else:
        raise AssertionError("expected 16-bit JPEG to be rejected")


def test_apply_raw_postprocess_settings_changes_image():
    image = Image.new("RGB", (8, 8), (120, 100, 80))

    processed = apply_raw_postprocess_settings(
        image,
        {
            "shadow": 40,
            "highlight": -20,
            "tint": 30,
            "saturation": 140,
            "vibrance": 130,
            "clarity": 20,
            "sharpening": 60,
        },
    )

    assert processed.tobytes() != image.tobytes()


def test_similar_photo_processor_delete_duplicates_reports_failures(monkeypatch):
    processor = SimilarPhotoProcessor()

    keep_image = {
        "path": "keep.jpg",
        "name": "keep.jpg",
        "size": 20,
        "modified": datetime(2024, 1, 1, 12, 0, 0),
    }
    duplicate_image = {
        "path": "duplicate.jpg",
        "name": "duplicate.jpg",
        "size": 10,
        "modified": datetime(2024, 1, 1, 12, 0, 0),
    }

    def failing_trash(_path):
        raise PermissionError("denied")

    monkeypatch.setattr(similar_photo_processor_module, "send_path_to_trash", failing_trash)

    result = processor.delete_duplicates(
        [{"images": [keep_image, duplicate_image]}],
        keep_strategy='largest',
        delete_mode='trash',
    )

    assert result["deleted_count"] == 0
    assert result["failed_count"] == 1
    assert result["failed_files"][0]["name"] == "duplicate.jpg"


def test_similar_photo_processor_quarantine_preserves_relative_paths(tmp_path):
    source_root = tmp_path / "photos"
    nested_dir = source_root / "2024" / "trip"
    nested_dir.mkdir(parents=True)
    duplicate_file = nested_dir / "duplicate.jpg"
    duplicate_file.write_bytes(b"duplicate")

    processor = SimilarPhotoProcessor()
    result = processor.delete_images(
        [
            {
                "path": str(duplicate_file),
                "name": duplicate_file.name,
                "size": duplicate_file.stat().st_size,
                "modified": datetime.now(),
            }
        ],
        delete_mode='quarantine',
        quarantine_dir=str(tmp_path / "pending"),
        preserve_relative=True,
        base_dir=str(source_root),
    )

    assert result["deleted_count"] == 1
    assert result["failed_count"] == 0
    assert not duplicate_file.exists()
    assert (tmp_path / "pending" / "2024" / "trip" / "duplicate.jpg").exists()
