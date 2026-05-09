# -*- coding: utf-8 -*-
"""
照片视频处理核心模块
"""
import os
import shutil
from pathlib import Path
from datetime import datetime, timedelta
import re
import struct
from PIL import Image
from PIL.ExifTags import TAGS
import json
import hashlib
import zipfile
import warnings
import logging
import tempfile
from utils.image_compat import HEIF_EXTENSIONS, HEIF_SUPPORT_AVAILABLE
from utils.file_operations import (
    TRASH_SUPPORT_AVAILABLE,
    build_staging_path,
    move_to_staging,
    send_path_to_trash,
)
from utils.platform_utils import get_file_creation_time

# 配置PIL以处理大图片
Image.MAX_IMAGE_PIXELS = 500000000  # 将限制提高到5亿像素（约22000x22000）
warnings.filterwarnings('ignore', category=Image.DecompressionBombWarning)

# 自定义警告处理器
class WarningLogger:
    def __init__(self):
        self.warnings = []
    
    def __call__(self, message, category, filename, lineno, file=None, line=None):
        self.warnings.append({
            'message': str(message),
            'category': category.__name__,
            'filename': filename,
            'lineno': lineno
        })

class PhotoVideoProcessor:
    """照片视频处理器"""

    HASH_ALGORITHM_MAP = {
        "SHA-256": "sha256",
        "MD5": "md5",
        "SHA-1": "sha1",
        "SHA-512": "sha512",
        "SHA3-256": "sha3_256",
        "BLAKE2b": "blake2b",
        "BLAKE3": "blake3",
    }
    
    # 支持的图片格式（扩展版）
    IMAGE_EXTENSIONS = {
        # 常见图片格式
        '.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.tif', '.webp', '.ico', '.jpe',
        # RAW格式
        '.raw', '.cr2', '.nef', '.arw', '.dng', '.orf', '.rw2', '.pef', '.sr2', '.srw',
        '.dcr', '.bay', '.crw', '.erf', '.raf', '.mrw', '.nrw', '.kdc', '.dcs', '.cr3',
        # Apple格式
        '.heic', '.heif',
        # 其他格式
        '.tga', '.psd', '.svg'
    }
    
    # 支持的视频格式（扩展版）
    VIDEO_EXTENSIONS = {
        '.mp4', '.avi', '.mov', '.wmv', '.flv', '.mkv', '.m4v', '.mpg', '.mpeg', 
        '.3gp', '.3g2', '.rm', '.rmvb', '.vob', '.ts', '.m2ts', '.mts', '.webm',
        '.f4v', '.divx', '.xvid', '.asf', '.ogv', '.h264', '.h265'
    }

    VIDEO_CAPTURE_METADATA_EXTENSIONS = {
        '.mp4', '.mov', '.m4v', '.3gp', '.3g2'
    }
    
    # 特殊格式（需要解压处理）
    SPECIAL_FORMATS = {
        '.livp': 'live_photo',  # iOS Live Photo
    }
    
    # 格式分类
    FORMAT_CATEGORIES = {
        '常见图片': ['.jpg', '.jpeg', '.png', '.gif', '.bmp'],
        'RAW照片': ['.raw', '.cr2', '.nef', '.arw', '.dng', '.orf', '.rw2', '.cr3'],
        'Apple格式': ['.heic', '.heif', '.livp'],
        '常见视频': ['.mp4', '.avi', '.mov', '.wmv', '.mkv'],
        '高清视频': ['.m2ts', '.mts', '.ts'],
        '其他格式': []  # 动态填充
    }
    
    # 默认的RAW格式列表
    DEFAULT_RAW_FORMATS = {
        '.raw', '.cr2', '.nef', '.arw', '.dng', '.orf', '.rw2', '.pef', '.sr2', '.srw',
        '.dcr', '.bay', '.crw', '.erf', '.raf', '.mrw', '.nrw', '.kdc', '.dcs', '.cr3'
    }
    
    # 默认的压缩格式列表
    DEFAULT_COMPRESSED_FORMATS = {
        '.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.heic', '.heif'
    }
    
    def __init__(self):
        self.log_entries = []
        self.processed_files = set()  # 记录已处理的文件
        self.remaining_files = []  # 记录未处理的文件
        self.warning_logger = WarningLogger()
        self.log_file = None
        self.session_dir = None
        self.stop_requested = False
        self.file_hash_cache = {}
        
    def process(self, config, progress_callback=None, message_callback=None):
        """处理文件"""
        self.log_entries = []
        self.processed_files = set()
        self.remaining_files = []
        self.warning_logger.warnings = []
        self.session_dir = None
        self.stop_requested = False
        self.file_hash_cache = {}

        # 设置警告处理
        old_warning_handler = warnings.showwarning
        warnings.showwarning = self.warning_logger
        
        result = {
            "total": 0,
            "success": 0,
            "failed": 0,
            "skipped": 0,
            "duplicates_removed": 0,
            "duplicates_skipped": 0,
            "duplicates_trashed": 0,
            "duplicates_quarantined": 0,
            "warnings": 0
        }
        
        try:
            # 获取选中的格式
            selected_formats = set(config.get("selected_formats", []))
            if not selected_formats:
                # 如果没有选择，使用所有格式
                selected_formats = self.IMAGE_EXTENSIONS | self.VIDEO_EXTENSIONS | set(self.SPECIAL_FORMATS.keys())
            
            # 筛选条件
            filter_camera = config.get("filter_by_camera", False)
            camera_keyword = config.get("camera_keyword", "").lower()
            only_with_capture_metadata = config.get(
                "only_with_capture_metadata",
                config.get("only_with_exif", False),
            )
            
            # 创建会话日志目录
            if config.get("create_log", True):
                self.create_session_log_directory(config["target_path"])
            
            # 扫描文件
            if message_callback:
                message_callback("正在扫描文件...")
            
            excluded_paths = [self.session_dir]
            source_path = os.path.normpath(config["source_path"])
            target_path = os.path.normpath(config["target_path"])
            if target_path != source_path and self._is_path_within(target_path, source_path):
                excluded_paths.append(target_path)

            all_files = self.scan_all_files(
                config["source_path"],
                config=config,
                excluded_paths=excluded_paths
            )
            files_to_process = []
            
            # 分类文件
            for file_info in all_files:
                if self.stop_requested:
                    break
                # 检查格式
                if file_info['ext'] not in selected_formats:
                    self.remaining_files.append(file_info)
                    continue

                # 仅处理带 EXIF 的图片/RAW；特殊格式交给后续解包后判断。
                if only_with_capture_metadata:
                    if not (
                        file_info['ext'] in self.SPECIAL_FORMATS and config.get("extract_special", True)
                    ) and not file_info.get(
                        "has_capture_metadata",
                        file_info.get("has_exif_info", False),
                    ):
                        continue
                
                # 检查相机型号筛选
                if filter_camera and camera_keyword:
                    if file_info['ext'] in self.SPECIAL_FORMATS and config.get("extract_special", True):
                        files_to_process.append(file_info)
                        self.processed_files.add(file_info['path'])
                        continue

                    # 只有图片支持相机型号筛选
                    if file_info['type'] != 'image':
                        # 如果非图片文件被筛选掉，归入未处理文件（或者跳过）
                        self.remaining_files.append(file_info)
                        continue
                        
                    camera_text = self.get_image_camera_text(file_info['path'])
                    if not camera_text or camera_keyword not in camera_text:
                        # 读取失败视作不匹配
                        self.remaining_files.append(file_info)
                        continue

                files_to_process.append(file_info)
                self.processed_files.add(file_info['path'])
            
            result["total"] = len(files_to_process)
            
            if result["total"] == 0:
                if message_callback:
                    message_callback("未找到任何符合条件的文件")
                self.log_info("未找到任何符合条件的文件")
                # 处理剩余文件
                if config.get("organize_remaining", False) and self.remaining_files:
                    self.organize_remaining_files(config, message_callback)
                return result
            
            if message_callback:
                message_callback(f"找到 {result['total']} 个文件")
            self.log_info(f"开始处理 {result['total']} 个文件")
            
            # 处理每个文件
            for i, file_info in enumerate(files_to_process):
                if self.stop_requested:
                    break
                try:
                    if progress_callback:
                        progress = int((i + 1) / result["total"] * 100)
                        progress_callback(progress)
                    
                    # 检查是否需要解压处理
                    if file_info['ext'] in self.SPECIAL_FORMATS and config.get("extract_special", True):
                        extracted_files = self.extract_special_format(file_info, config, message_callback)
                        if extracted_files:
                            cleanup_dirs = {
                                extracted_file.get('_cleanup_dir')
                                for extracted_file in extracted_files
                                if extracted_file.get('_cleanup_dir')
                            }
                            if only_with_capture_metadata:
                                extracted_files = [
                                    extracted_file
                                    for extracted_file in extracted_files
                                    if extracted_file.get(
                                        "has_capture_metadata",
                                        extracted_file.get("has_exif_info", False),
                                    )
                                ]
                                if not extracted_files:
                                    for cleanup_dir in cleanup_dirs:
                                        shutil.rmtree(cleanup_dir, ignore_errors=True)
                                    continue
                            if filter_camera and camera_keyword:
                                matched_extracted_files = []
                                for extracted_file in extracted_files:
                                    if extracted_file['type'] != 'image':
                                        continue
                                    camera_text = self.get_image_camera_text(extracted_file['path'])
                                    if camera_text and camera_keyword in camera_text:
                                        matched_extracted_files.append(extracted_file)

                                if not matched_extracted_files:
                                    for cleanup_dir in cleanup_dirs:
                                        shutil.rmtree(cleanup_dir, ignore_errors=True)
                                    self.remaining_files.append(file_info)
                                    continue

                                extracted_files = matched_extracted_files
                            extracted_files_handled = True
                            try:
                                # 处理解压出的文件
                                for extracted_file in extracted_files:
                                    before = (
                                        result["success"],
                                        result["duplicates_removed"],
                                        result["skipped"],
                                        result["failed"]
                                    )
                                    self.process_single_file(extracted_file, config, result, message_callback)
                                    after = (
                                        result["success"],
                                        result["duplicates_removed"],
                                        result["skipped"],
                                        result["failed"]
                                    )
                                    handled = (
                                        after[0] > before[0] or
                                        after[1] > before[1]
                                    )
                                    if after[2] > before[2] or after[3] > before[3] or not handled:
                                        extracted_files_handled = False
                                # 删除原始文件（如果设置了移动模式）
                                if not config.get("copy_mode", False) and extracted_files_handled:
                                    os.remove(file_info['path'])
                            finally:
                                for cleanup_dir in cleanup_dirs:
                                    shutil.rmtree(cleanup_dir, ignore_errors=True)
                        else:
                            # 解压失败，按普通文件处理
                            self.process_single_file(file_info, config, result, message_callback)
                    else:
                        self.process_single_file(file_info, config, result, message_callback)
                        
                except Exception as e:
                    result["failed"] += 1
                    error_msg = f"处理失败: {file_info['name']} - {str(e)}"
                    if message_callback:
                        message_callback(error_msg)
                    self.log_error(error_msg)
            
            # 处理剩余文件
            if config.get("organize_remaining", False) and self.remaining_files:
                self.organize_remaining_files(config, message_callback)
            
            # 记录警告
            result["warnings"] = len(self.warning_logger.warnings)
            if self.warning_logger.warnings:
                self.log_warnings()
                
        finally:
            # 关闭日志文件
            self.close_log()
            # 恢复原始警告处理器
            warnings.showwarning = old_warning_handler
            
        return result
        
    def create_session_log_directory(self, target_path):
        """创建会话日志目录"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.session_dir = os.path.join(target_path, "_logs", f"session_{timestamp}")
        os.makedirs(self.session_dir, exist_ok=True)
        
        # 创建主日志文件
        log_path = os.path.join(self.session_dir, "organize.log")
        self.log_file = open(log_path, "w", encoding="utf-8")
        
        # 写入日志头
        self.log_file.write("=" * 60 + "\n")
        self.log_file.write("文件整理日志\n")
        self.log_file.write(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        self.log_file.write("=" * 60 + "\n\n")
        
    def log_info(self, message):
        """记录信息日志"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_entry = f"[{timestamp}] INFO: {message}"
        if self.log_file:
            self.log_file.write(log_entry + "\n")
            self.log_file.flush()
            
    def log_error(self, message):
        """记录错误日志"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_entry = f"[{timestamp}] ERROR: {message}"
        if self.log_file:
            self.log_file.write(log_entry + "\n")
            self.log_file.flush()
            
    def log_warning(self, message):
        """记录警告日志"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_entry = f"[{timestamp}] WARNING: {message}"
        if self.log_file:
            self.log_file.write(log_entry + "\n")
            self.log_file.flush()
            
    def log_warnings(self):
        """记录所有收集的警告"""
        if not self.warning_logger.warnings:
            return
            
        # 创建警告日志文件
        warnings_path = os.path.join(self.session_dir, "warnings.log")
        with open(warnings_path, "w", encoding="utf-8") as f:
            f.write("=" * 60 + "\n")
            f.write("警告信息汇总\n")
            f.write(f"总计: {len(self.warning_logger.warnings)} 条警告\n")
            f.write("=" * 60 + "\n\n")
            
            # 按文件分组警告
            file_warnings = {}
            for warning in self.warning_logger.warnings:
                filename = warning['filename']
                if filename not in file_warnings:
                    file_warnings[filename] = []
                file_warnings[filename].append(warning)
            
            # 写入警告
            for filename, warnings in file_warnings.items():
                f.write(f"\n文件: {filename}\n")
                f.write("-" * 40 + "\n")
                for w in warnings:
                    f.write(f"  行 {w['lineno']}: {w['category']} - {w['message']}\n")
                    
        self.log_info(f"共记录 {len(self.warning_logger.warnings)} 条警告，详见 warnings.log")
        
    def close_log(self):
        """关闭日志文件"""
        if self.log_file:
            self.log_file.write("\n" + "=" * 60 + "\n")
            self.log_file.write(f"结束时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            self.log_file.write("=" * 60 + "\n")
            self.log_file.close()
            self.log_file = None
        
    def process_single_file(self, file_info, config, result, message_callback):
        """处理单个文件"""
        try:
            # 获取目标路径
            target_dir = self.get_target_directory(file_info, config)
            
            # 创建目标目录
            os.makedirs(target_dir, exist_ok=True)
            
            # 获取目标文件名
            target_name = self.get_target_filename(file_info, config)
            target_path = os.path.join(target_dir, target_name)
            
            # 处理文件冲突
            target_path, resolution = self.resolve_target_conflict(
                file_info,
                target_path,
                config,
                result,
                message_callback
            )
            if resolution not in {"process", "replace"}:
                return
            
            action = self._transfer_file(
                file_info,
                target_path,
                config,
                replace_existing=(resolution == "replace"),
                message_callback=message_callback,
            )
            
            result["success"] += 1
            
            # 记录日志
            self.log_info(f"{action}: {file_info['path']} -> {target_path}")
            
            if message_callback:
                message_callback(f"成功{action}: {file_info['name']}")
                
        except Exception as e:
            result["failed"] += 1
            error_msg = f"处理失败: {file_info['name']} - {str(e)}"
            if message_callback:
                message_callback(error_msg)
            self.log_error(error_msg)
        
        return None

    def stop_processing(self):
        """请求停止处理。"""
        self.stop_requested = True

    def _is_image_extension(self, ext):
        """判断扩展名是否属于图片/RAW链路。"""
        return ext in self.IMAGE_EXTENSIONS or ext in self.DEFAULT_RAW_FORMATS

    def _is_supported_media_extension(self, ext):
        """判断扩展名是否属于当前支持的媒体格式。"""
        return (
            self._is_image_extension(ext)
            or ext in self.VIDEO_EXTENSIONS
            or ext in self.SPECIAL_FORMATS
        )

    def _get_replace_backup_root(self, config):
        """获取替换时的旧目标备份目录。"""
        configured_root = config.get("replace_backup_dir", "").strip()
        if configured_root:
            return configured_root
        return os.path.join(config["target_path"], "_replace_backup")

    def _backup_existing_target(self, target_path, config):
        """在替换前备份旧目标文件。"""
        if not os.path.exists(target_path):
            return None

        backup_root = self._get_replace_backup_root(config)
        backup_path = build_staging_path(
            target_path,
            backup_root,
            relative_root=config.get("target_path"),
            preserve_relative=config.get("replace_backup_preserve_relative", True),
        )
        os.makedirs(os.path.dirname(backup_path), exist_ok=True)
        shutil.copy2(target_path, backup_path)
        self.log_info(f"备份被替换的旧目标文件: {target_path} -> {backup_path}")
        return backup_path

    def _safe_replace_file(self, file_info, target_path, config, message_callback=None):
        """安全替换目标文件：先写临时文件，再原子替换。"""
        source_path = file_info["path"]
        temp_fd, temp_path = tempfile.mkstemp(
            prefix="_replace_",
            suffix=os.path.splitext(target_path)[1],
            dir=os.path.dirname(target_path),
        )
        os.close(temp_fd)

        try:
            shutil.copy2(source_path, temp_path)
            self._backup_existing_target(target_path, config)
            os.replace(temp_path, target_path)
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

        if not config.get("copy_mode", False) and os.path.exists(source_path):
            try:
                os.remove(source_path)
            except Exception as error:
                warning_msg = f"已安全替换目标，但无法删除源文件: {file_info['name']} - {str(error)}"
                if message_callback:
                    message_callback(warning_msg)
                self.log_warning(warning_msg)

    def _transfer_file(self, file_info, target_path, config, replace_existing=False, message_callback=None):
        """统一执行复制、移动或安全替换。"""
        if replace_existing:
            self._safe_replace_file(file_info, target_path, config, message_callback)
            return "安全替换"

        if config.get("copy_mode", False):
            shutil.copy2(file_info["path"], target_path)
            return "复制"

        shutil.move(file_info["path"], target_path)
        return "移动"

    def _handle_duplicate_source(self, file_info, config, result, message_callback=None):
        """在“比较内容”模式下处理重复源文件。"""
        source_path = file_info["path"]
        duplicate_action = config.get("compare_duplicate_action", "skip")

        if duplicate_action == "skip":
            result["skipped"] += 1
            result["duplicates_skipped"] = result.get("duplicates_skipped", 0) + 1
            if message_callback:
                message_callback(f"跳过重复源文件: {file_info['name']}")
            self.log_info(f"跳过重复源文件: {source_path}")
            return "skipped"

        if duplicate_action == "trash":
            if not TRASH_SUPPORT_AVAILABLE:
                raise RuntimeError("当前环境未安装 send2trash，无法把重复文件移到系统回收站")
            send_path_to_trash(source_path)
            result["duplicates_trashed"] = result.get("duplicates_trashed", 0) + 1
            if message_callback:
                message_callback(f"重复文件已移到系统回收站: {file_info['name']}")
            self.log_info(f"重复源文件已移到系统回收站: {source_path}")
        elif duplicate_action == "quarantine":
            quarantine_dir = config.get("compare_duplicate_dir", "").strip()
            if not quarantine_dir:
                raise RuntimeError("未设置重复文件待删除目录")
            staged_path = move_to_staging(
                source_path,
                quarantine_dir,
                relative_root=config.get("source_path"),
                preserve_relative=config.get("compare_duplicate_preserve_relative", True),
            )
            result["duplicates_quarantined"] = result.get("duplicates_quarantined", 0) + 1
            if message_callback:
                message_callback(f"重复文件已移到待删除目录: {file_info['name']}")
            self.log_info(f"重复源文件已移到待删除目录: {source_path} -> {staged_path}")
        else:
            result["skipped"] += 1
            result["duplicates_skipped"] = result.get("duplicates_skipped", 0) + 1
            if message_callback:
                message_callback(f"跳过重复源文件: {file_info['name']}")
            self.log_info(f"跳过重复源文件: {source_path} (未知处理策略: {duplicate_action})")
            return "skipped"

        result["duplicates_removed"] += 1
        return "deduplicated"

    def _extract_zip_safely(self, archive_path, destination_dir):
        """安全解压 ZIP，阻止路径穿越到目标目录外。"""
        destination_abs = os.path.abspath(destination_dir)
        with zipfile.ZipFile(archive_path, 'r') as zip_ref:
            for member in zip_ref.infolist():
                member_name = member.filename
                if not member_name:
                    continue

                target_abs = os.path.abspath(os.path.join(destination_abs, member_name))
                try:
                    if os.path.commonpath([destination_abs, target_abs]) != destination_abs:
                        raise ValueError(f"压缩包包含不安全路径: {member_name}")
                except ValueError as error:
                    raise ValueError(f"压缩包包含不安全路径: {member_name}") from error

            zip_ref.extractall(destination_abs)

    def resolve_target_conflict(self, file_info, target_path, config, result, message_callback):
        """统一处理目标文件冲突。"""
        source_path = file_info["path"]
        source_key = os.path.normcase(os.path.abspath(source_path))
        target_key = os.path.normcase(os.path.abspath(target_path))

        if source_key == target_key:
            result["skipped"] += 1
            if message_callback:
                message_callback(f"跳过: {file_info['name']} (源文件与目标路径相同)")
            self.log_info(f"跳过: {source_path} (源文件与目标路径相同)")
            return None, "skipped"

        if not os.path.exists(target_path):
            return target_path, "process"

        conflict_mode = config.get("conflict_mode", 1)
        if conflict_mode == 0:  # 跳过
            result["skipped"] += 1
            if message_callback:
                message_callback(f"跳过: {file_info['name']} (文件已存在)")
            self.log_info(f"跳过: {source_path} (目标已存在: {target_path})")
            return None, "skipped"

        if conflict_mode == 1:  # 自动重命名
            return self.get_unique_filename(target_path, config), "process"

        if conflict_mode == 2:  # 安全替换
            self.log_info(f"准备安全替换目标文件: {target_path}")
            return target_path, "replace"

        if conflict_mode == 3:  # 比较内容，保留较早的
            if self.files_are_identical(source_path, target_path):
                source_time = os.path.getmtime(source_path)
                target_time = os.path.getmtime(target_path)

                if source_time < target_time:
                    self.log_info(f"准备使用较早文件安全替换较新的重复文件: {target_path}")
                    return target_path, "replace"

                if config.get("copy_mode", False):
                    result["skipped"] += 1
                    if message_callback:
                        message_callback(f"跳过重复文件: {file_info['name']}")
                    self.log_info(f"跳过重复文件复制: {source_path} (与 {target_path} 内容相同)")
                    return None, "skipped"

                return None, self._handle_duplicate_source(file_info, config, result, message_callback)

            return self.get_unique_filename(target_path, config), "process"

        return target_path, "process"
        
    def _is_path_within(self, path, parent_path):
        """判断路径是否位于某个父路径之内。"""
        try:
            normalized_path = os.path.normpath(path)
            normalized_parent = os.path.normpath(parent_path)
            return os.path.commonpath([normalized_path, normalized_parent]) == normalized_parent
        except ValueError:
            return False

    def scan_all_files(self, source_path, config=None, excluded_paths=None):
        """扫描所有文件（不限格式）"""
        files = []
        excluded_paths = [os.path.normpath(path) for path in (excluded_paths or []) if path]
        
        for root, dirs, filenames in os.walk(source_path):
            if self.stop_requested:
                break
            dirs[:] = [
                dir_name for dir_name in dirs
                if not any(
                    self._is_path_within(os.path.join(root, dir_name), excluded_path)
                    for excluded_path in excluded_paths
                )
            ]
            for filename in filenames:
                if self.stop_requested:
                    break
                file_path = os.path.join(root, filename)
                ext = os.path.splitext(filename)[1].lower()
                if config and self._is_supported_media_extension(ext):
                    file_info = self.get_file_info_with_config(file_path, config)
                else:
                    file_info = self.get_file_info(file_path)
                files.append(file_info)
                    
        return files
        
    def scan_files(self, source_path):
        """扫描文件"""
        files = []
        for root, dirs, filenames in os.walk(source_path):
            for filename in filenames:
                file_path = os.path.join(root, filename)
                ext = os.path.splitext(filename)[1].lower()
                
                # 检查是否为支持的格式
                if self._is_supported_media_extension(ext) and ext not in self.SPECIAL_FORMATS:
                    file_info = self.get_file_info(file_path)
                    files.append(file_info)
                    
        return files
        
    def scan_files_with_config(self, source_path, config):
        """扫描文件（带配置支持）"""
        files = []
        for root, dirs, filenames in os.walk(source_path):
            for filename in filenames:
                file_path = os.path.join(root, filename)
                ext = os.path.splitext(filename)[1].lower()
                
                # 检查是否为支持的格式
                if self._is_supported_media_extension(ext) and ext not in self.SPECIAL_FORMATS:
                    file_info = self.get_file_info_with_config(file_path, config)
                    files.append(file_info)
                    
        return files
        
    def get_file_info(self, file_path):
        """获取文件信息"""
        stat = os.stat(file_path)
        ext = os.path.splitext(file_path)[1].lower()
        
        file_info = {
            "path": file_path,
            "name": os.path.basename(file_path),
            "ext": ext,
            "size": stat.st_size,
            "type": "image" if self._is_image_extension(ext) else "video",
            "modified_time": datetime.fromtimestamp(stat.st_mtime),
            "created_time": get_file_creation_time(file_path, stat),
            "taken_time": None,
            "has_exif_info": False,
            "has_capture_metadata": False,
        }
        
        # 尝试获取拍摄时间
        if file_info["type"] == "image":
            exifdata = self.get_image_exif_data(file_path)
            file_info["has_exif_info"] = bool(exifdata)
            file_info["has_capture_metadata"] = bool(exifdata)
            taken_time = self._extract_exif_datetime(exifdata) if exifdata else None
            if taken_time:
                file_info["taken_time"] = taken_time
        else:
            video_metadata_time = self.get_video_taken_time(file_path)
            if video_metadata_time:
                file_info["taken_time"] = video_metadata_time
                file_info["has_capture_metadata"] = True
            
        # 如果没有拍摄时间，尝试其他方法获取（基于配置）
        if not file_info["taken_time"]:
            # 这里需要传入配置，但当前没有配置参数，所以暂时使用默认行为
            file_info["taken_time"] = file_info["modified_time"]
            
        return file_info
        
    def get_file_info_with_config(self, file_path, config):
        """获取文件信息（带配置支持）"""
        stat = os.stat(file_path)
        ext = os.path.splitext(file_path)[1].lower()
        
        file_info = {
            "path": file_path,
            "name": os.path.basename(file_path),
            "ext": ext,
            "size": stat.st_size,
            "type": "image" if self._is_image_extension(ext) else "video",
            "modified_time": datetime.fromtimestamp(stat.st_mtime),
            "created_time": get_file_creation_time(file_path, stat),
            "taken_time": None,
            "has_exif_info": False,
            "has_capture_metadata": False,
        }
        
        # 尝试获取拍摄时间（优先级最高）
        if file_info["type"] == "image":
            exifdata = self.get_image_exif_data(file_path)
            file_info["has_exif_info"] = bool(exifdata)
            file_info["has_capture_metadata"] = bool(exifdata)
            taken_time = self._extract_exif_datetime(exifdata) if exifdata else None
            if taken_time:
                file_info["taken_time"] = taken_time
        else:
            video_metadata_time = self.get_video_taken_time(file_path)
            if video_metadata_time:
                file_info["taken_time"] = video_metadata_time
                file_info["has_capture_metadata"] = True
            
        # 如果没有拍摄时间，尝试从文件名提取（如果启用）
        if not file_info["taken_time"] and config.get("extract_date_from_filename", False):
            filename_date = self.extract_date_from_filename(file_info["name"])
            if filename_date:
                file_info["taken_time"] = filename_date
                if hasattr(self, 'log_entries'):
                    self.log_entries.append(f"从文件名提取日期: {file_info['name']} -> {filename_date}")
            
        # 如果仍然没有拍摄时间，根据配置决定是否使用修改日期
        if not file_info["taken_time"]:
            if config.get("use_modified_date", False):
                file_info["taken_time"] = file_info["modified_time"]
                if hasattr(self, 'log_entries'):
                    self.log_entries.append(f"使用修改日期: {file_info['name']} -> {file_info['modified_time']}")
            else:
                file_info["taken_time"] = file_info["created_time"]
                if hasattr(self, 'log_entries'):
                    self.log_entries.append(f"使用创建日期: {file_info['name']} -> {file_info['created_time']}")
            
        return file_info
        
    def get_image_exif_data(self, file_path):
        """读取图片 EXIF 原始数据。"""
        try:
            ext = os.path.splitext(file_path)[1].lower()

            # HEIC/HEIF 依赖可选插件；未安装时安全回退到文件时间。
            if ext in HEIF_EXTENSIONS and not HEIF_SUPPORT_AVAILABLE:
                return None
            
            # 对于大文件，先检查文件大小
            file_size = os.path.getsize(file_path)
            if file_size > 100 * 1024 * 1024:  # 100MB以上的文件
                # 对于超大文件，可能是RAW格式，暂时跳过EXIF读取
                return None

            with Image.open(file_path) as image:
                # 限制处理的图片大小，避免内存问题
                if image.width * image.height > 100000000:  # 1亿像素以上
                    # 对于超大图片，尝试获取EXIF但不加载完整图像
                    exifdata = image._getexif() if hasattr(image, '_getexif') else None
                else:
                    exifdata = image.getexif()

                if exifdata:
                    return exifdata
        except Exception as e:
            # 记录错误但继续处理
            if hasattr(self, 'log_entries'):
                self.log_entries.append(f"无法读取EXIF信息: {file_path} - {str(e)}")
            
        return None

    def get_image_taken_time(self, file_path):
        """获取图片拍摄时间"""
        exifdata = self.get_image_exif_data(file_path)
        if exifdata:
            return self._extract_exif_datetime(exifdata)
        return None

    def _extract_exif_datetime(self, exifdata):
        """按优先级提取 EXIF 时间，优先使用原始拍摄时间。"""
        preferred_tags = ["DateTimeOriginal", "DateTimeDigitized", "DateTime"]
        for preferred_tag in preferred_tags:
            for tag_id in exifdata:
                tag = TAGS.get(tag_id, tag_id)
                if tag != preferred_tag:
                    continue

                data = exifdata.get(tag_id)
                if not data:
                    continue

                try:
                    return datetime.strptime(str(data), "%Y:%m:%d %H:%M:%S")
                except Exception:
                    continue

        return None

    def get_image_camera_text(self, file_path):
        """获取图片的相机厂商和型号文本。"""
        try:
            exif = self.get_image_exif_data(file_path)
            if not exif:
                return ""

            make = str(exif.get(271, "")).strip()
            model = str(exif.get(272, "")).strip()
            combined = f"{make} {model}".strip().lower()
            return combined
        except Exception:
            return ""

    def _iter_mp4_boxes(self, file_obj, start, end):
        """迭代 MP4/MOV 盒结构。"""
        file_obj.seek(start)
        while file_obj.tell() + 8 <= end:
            box_start = file_obj.tell()
            header = file_obj.read(8)
            if len(header) < 8:
                return

            box_size = struct.unpack(">I", header[:4])[0]
            box_type = header[4:8].decode("latin-1", errors="ignore")
            header_size = 8

            if box_size == 1:
                extended_size_raw = file_obj.read(8)
                if len(extended_size_raw) < 8:
                    return
                box_size = struct.unpack(">Q", extended_size_raw)[0]
                header_size = 16
            elif box_size == 0:
                box_size = end - box_start

            if box_size < header_size:
                return

            box_end = box_start + box_size
            if box_end > end:
                return

            yield box_type, box_start + header_size, box_end
            file_obj.seek(box_end)

    def _coerce_quicktime_timestamp(self, raw_seconds):
        """将 QuickTime 时间戳转换为 datetime。"""
        if raw_seconds is None or raw_seconds <= 0:
            return None

        try:
            timestamp = datetime(1904, 1, 1) + timedelta(seconds=int(raw_seconds))
        except Exception:
            return None

        if timestamp.year < 1990 or timestamp.year > 2100:
            return None
        return timestamp

    def get_video_taken_time(self, file_path):
        """尝试从常见视频容器读取拍摄时间元数据。"""
        ext = os.path.splitext(file_path)[1].lower()
        if ext not in self.VIDEO_CAPTURE_METADATA_EXTENSIONS:
            return None

        try:
            with open(file_path, "rb") as file_obj:
                file_obj.seek(0, os.SEEK_END)
                file_end = file_obj.tell()

                moov_range = None
                for box_type, box_data_start, box_end in self._iter_mp4_boxes(file_obj, 0, file_end):
                    if box_type == "moov":
                        moov_range = (box_data_start, box_end)
                        break

                if not moov_range:
                    return None

                for box_type, box_data_start, _box_end in self._iter_mp4_boxes(
                    file_obj, moov_range[0], moov_range[1]
                ):
                    if box_type != "mvhd":
                        continue

                    file_obj.seek(box_data_start)
                    version_raw = file_obj.read(1)
                    if not version_raw:
                        return None
                    version = version_raw[0]
                    file_obj.read(3)

                    if version == 1:
                        creation_time = struct.unpack(">Q", file_obj.read(8))[0]
                    else:
                        creation_time = struct.unpack(">I", file_obj.read(4))[0]

                    return self._coerce_quicktime_timestamp(creation_time)
        except Exception:
            return None

        return None
        
    def get_target_directory(self, file_info, config):
        """获取目标目录"""
        base_dir = config["target_path"]
        classify_by = config.get("classify_by", 0)
        
        # 获取格式分类设置
        raw_formats = set(config.get("raw_formats", [])) or self.DEFAULT_RAW_FORMATS
        compressed_formats = set(config.get("compressed_formats", [])) or self.DEFAULT_COMPRESSED_FORMATS
        
        # 获取自定义文件夹名称
        raw_folder_name = config.get("raw_folder_name", "RAW")
        compressed_folder_name = config.get("compressed_folder_name", "压缩照片")
        video_folder_name = config.get("video_folder_name", "视频")
        
        # 获取文件夹重命名配置
        folder_rename = config.get("folder_rename", False)
        photo_folder_name = config.get("photo_folder_name", "照片") if folder_rename else "照片"
        video_folder_name_2 = config.get("video_folder_name_2", "视频") if folder_rename else "视频"
        year_folder_format = config.get("year_folder_format", 0)
        month_folder_format = config.get("month_folder_format", 0)
        year_month_format = config.get("year_month_format", 0)
        folder_separator = config.get("folder_separator", 0)
        
        # 获取前缀后缀设置
        folder_prefix = config.get("folder_prefix", "")
        folder_suffix = config.get("folder_suffix", "")
        
        def apply_prefix_suffix(folder_name):
            """应用前缀和后缀"""
            return f"{folder_prefix}{folder_name}{folder_suffix}"
        
        # 获取分隔符
        separators = ["_", "-", " ", "", "_"]  # 最后一个作为默认值
        separator = separators[folder_separator] if folder_separator < len(separators) else "_"
        
        # 处理自定义分隔符
        if folder_separator == 4:  # 自定义分隔符
            custom_separator = config.get("folder_separator_custom", "_")
            separator = custom_separator if custom_separator else "_"
        
        # 判断文件的格式类型
        ext = file_info["ext"].lower()
        if ext in raw_formats:
            format_type = raw_folder_name
        elif ext in compressed_formats:
            format_type = compressed_folder_name
        elif ext in self.VIDEO_EXTENSIONS:
            format_type = video_folder_name
        else:
            format_type = "其他"

        has_capture_metadata = file_info.get(
            "has_capture_metadata",
            file_info.get("has_exif_info", False),
        )

        metadata_type = (
            "PHOTO"
            if has_capture_metadata
            else "PIC"
        )

        if ext in raw_formats:
            media_bucket = "RAW"
        elif file_info["type"] == "image":
            media_bucket = "PHOTO" if has_capture_metadata else "PIC"
        else:
            media_bucket = "REC" if has_capture_metadata else "VIDEO"
        
        def format_year(year):
            """格式化年份"""
            if not folder_rename:
                return str(year)
            if year_folder_format == 1:
                return f"{year}年"
            elif year_folder_format == 2:
                return f"Year{separator}{year}"
            elif year_folder_format == 3:
                custom = config.get("year_folder_custom", str(year))
                return custom.replace('{year}', str(year))
            else:
                return str(year)
        
        def format_month(month):
            """格式化月份"""
            if not folder_rename:
                return f"{month:02d}月"
            if month_folder_format == 1:
                return f"{month:02d}"
            elif month_folder_format == 2:
                return f"Month{separator}{month:02d}"
            elif month_folder_format == 3:
                month_names = ["", "一月", "二月", "三月", "四月", "五月", "六月", 
                              "七月", "八月", "九月", "十月", "十一月", "十二月"]
                return month_names[month]
            elif month_folder_format == 4:
                month_names = ["", "January", "February", "March", "April", "May", "June",
                              "July", "August", "September", "October", "November", "December"]
                return month_names[month]
            elif month_folder_format == 5:
                custom = config.get("month_folder_custom", f"{month:02d}月")
                return custom.replace('{month}', f"{month:02d}")
            else:
                return f"{month:02d}月"
        
        def format_year_month(year, month):
            """格式化年月组合"""
            if not folder_rename:
                return f"{year}{month:02d}"
            if year_month_format == 1:
                return f"{year}{separator}{month:02d}"
            elif year_month_format == 2:
                return f"{year}-{month:02d}"
            elif year_month_format == 3:
                return f"{year}年{month:02d}月"
            elif year_month_format == 4:
                custom = config.get("year_month_custom", f"{year}{month:02d}")
                return custom.replace('{year}', str(year)).replace('{month}', f"{month:02d}")
            else:
                return f"{year}{month:02d}"
        
        if classify_by == 0:  # 文件类型
            sub_dir = photo_folder_name if file_info["type"] == "image" else video_folder_name_2
            return os.path.join(base_dir, apply_prefix_suffix(sub_dir))
            
        elif classify_by == 1:  # 拍摄日期（年/月）
            taken_time = file_info["taken_time"]
            year_str = format_year(taken_time.year)
            month_str = format_month(taken_time.month)
            return os.path.join(base_dir, apply_prefix_suffix(year_str), apply_prefix_suffix(month_str))
            
        elif classify_by == 2:  # 拍摄日期（年）
            taken_time = file_info["taken_time"]
            year_str = format_year(taken_time.year)
            return os.path.join(base_dir, apply_prefix_suffix(year_str))
            
        elif classify_by == 3:  # 文件类型 + 拍摄日期
            type_dir = photo_folder_name if file_info["type"] == "image" else video_folder_name_2
            taken_time = file_info["taken_time"]
            year_str = format_year(taken_time.year)
            month_str = format_month(taken_time.month)
            return os.path.join(base_dir, apply_prefix_suffix(type_dir), apply_prefix_suffix(year_str), apply_prefix_suffix(month_str))
            
        elif classify_by == 4:  # 不分类
            return base_dir
            
        elif classify_by == 5:  # 按年月（YYYYMM）
            taken_time = file_info["taken_time"]
            sub_dir = f"{taken_time.year}{taken_time.month:02d}"
            return os.path.join(base_dir, apply_prefix_suffix(sub_dir))
            
        elif classify_by == 6:  # 按年月（YYYY_MM）
            taken_time = file_info["taken_time"]
            sub_dir = f"{taken_time.year}_{taken_time.month:02d}"
            return os.path.join(base_dir, apply_prefix_suffix(sub_dir))
            
        elif classify_by == 7:  # 按格式类型（RAW/压缩/视频）
            return os.path.join(base_dir, apply_prefix_suffix(format_type))
            
        elif classify_by == 8:  # 按年月 + 格式类型
            taken_time = file_info["taken_time"]
            year_month_str = format_year_month(taken_time.year, taken_time.month)
            sub_dir = f"{year_month_str}{separator}{format_type}"
            return os.path.join(base_dir, apply_prefix_suffix(sub_dir))
            
        elif classify_by == 9:  # 按格式类型 + 年月
            taken_time = file_info["taken_time"]
            year_month_str = format_year_month(taken_time.year, taken_time.month)
            sub_dir = f"{format_type}{separator}{year_month_str}"
            return os.path.join(base_dir, apply_prefix_suffix(sub_dir))
            
        elif classify_by == 10:  # 按文件扩展名 + 年月
            taken_time = file_info["taken_time"]
            year_month_str = format_year_month(taken_time.year, taken_time.month)
            # 去掉点号，转为大写
            ext_name = file_info["ext"][1:].upper() if file_info["ext"] else "UNKNOWN"
            sub_dir = f"{ext_name}{separator}{year_month_str}"
            return os.path.join(base_dir, apply_prefix_suffix(sub_dir))

        elif classify_by == 11:  # 按年月和元数据
            taken_time = file_info["taken_time"]
            year_month_str = format_year_month(taken_time.year, taken_time.month)
            return os.path.join(
                base_dir,
                apply_prefix_suffix(metadata_type),
                apply_prefix_suffix(year_month_str),
            )

        elif classify_by == 12:  # 按素材类型 + 年月（PIC/PHOTO/RAW/VIDEO/REC）
            taken_time = file_info["taken_time"]
            year_month_str = format_year_month(taken_time.year, taken_time.month)
            return os.path.join(
                base_dir,
                apply_prefix_suffix(media_bucket),
                apply_prefix_suffix(year_month_str),
            )
            
        else:  # 默认不分类
            return base_dir
            
    def get_target_filename(self, file_info, config):
        """获取目标文件名"""
        if not config.get("rename", False):
            return file_info["name"]
            
        # 获取拍摄时间
        taken_time = file_info["taken_time"]
        
        # 根据格式生成文件名
        format_str = config.get("rename_format", "YYYYMMDD_HHMMSS")
        
        if format_str == "YYYYMMDD_HHMMSS":
            base_name = taken_time.strftime("%Y%m%d_%H%M%S")
        elif format_str == "YYYY-MM-DD_HH-MM-SS":
            base_name = taken_time.strftime("%Y-%m-%d_%H-%M-%S")
        elif format_str == "YYYYMMDD":
            base_name = taken_time.strftime("%Y%m%d")
        elif format_str == "YYYY年MM月DD日":
            base_name = taken_time.strftime("%Y年%m月%d日")
        elif format_str == "YYYYMMDD_HHMM":
            base_name = taken_time.strftime("%Y%m%d_%H%M")
        else:
            base_name = taken_time.strftime("%Y%m%d_%H%M%S")

        # 附加校验码（独立高级选项）
        if config.get("rename_append_hash", False):
            hash_algorithm = config.get("rename_hash_algorithm", "SHA-256")
            hash_position = config.get("rename_hash_position", "前N位")
            hash_length = config.get("rename_hash_length", 8)
            hash_digest = self.calculate_file_hash(file_info["path"], hash_algorithm)
            hash_fragment = self.get_hash_fragment(hash_digest, hash_position, hash_length)
            base_name = f"{base_name}_{hash_fragment}"
            
        # 根据文件类型选择前缀
        if config.get("use_type_prefix", False):
            # 获取格式分类设置
            raw_formats = set(config.get("raw_formats", [])) or self.DEFAULT_RAW_FORMATS
            compressed_formats = set(config.get("compressed_formats", [])) or self.DEFAULT_COMPRESSED_FORMATS
            
            # 判断文件类型
            ext = file_info["ext"].lower()
            if ext in raw_formats:
                prefix = config.get("raw_prefix", "RAW_")
            elif ext in compressed_formats or (ext in self.IMAGE_EXTENSIONS and ext not in raw_formats):
                prefix = config.get("img_prefix", "IMG_")
            elif ext in self.VIDEO_EXTENSIONS:
                prefix = config.get("video_prefix", "VID_")
            else:
                prefix = config.get("prefix", "")
        else:
            # 使用统一前缀
            prefix = config.get("prefix", "")
            
        suffix = config.get("suffix", "")
        
        # 如果使用预留位数方式，在后缀后添加起始编号
        numbering = config.get("rename_numbering", 0)
        if numbering == 2:  # 预留位数
            digits = config.get("rename_digits", 2)
            start = config.get("rename_start", 1)
            number_str = str(start).zfill(digits)
            suffix = f"{suffix}{number_str}"
        
        # 组合文件名
        new_name = f"{prefix}{base_name}{suffix}{file_info['ext']}"
        
        return new_name
        
    def get_unique_filename(self, file_path, config):
        """获取唯一的文件名"""
        directory = os.path.dirname(file_path)
        base_name = os.path.splitext(os.path.basename(file_path))[0]
        ext = os.path.splitext(file_path)[1]
        
        # 获取重命名配置
        numbering = config.get("rename_numbering", 0)
        digits = config.get("rename_digits", 2)
        start = config.get("rename_start", 1)
        
        if numbering == 2:  # 预留位数方式
            # 检查base_name是否已经包含预留的编号
            import re
            pattern = f"(\\d{{{digits}}})$"
            match = re.search(pattern, base_name)
            
            if match:
                # 已经有编号，提取基础名称
                base_without_number = base_name[:match.start()]
                current_num = int(match.group(1))
            else:
                # 没有编号，添加起始编号
                base_without_number = base_name
                current_num = start
            
            # 生成新的文件名
            counter = current_num
            while True:
                number_str = str(counter).zfill(digits)
                new_name = f"{base_without_number}{number_str}{ext}"
                new_path = os.path.join(directory, new_name)
                if not os.path.exists(new_path):
                    return new_path
                counter += 1
                
        elif numbering == 1:  # 括号编号方式
            # 检查是否已有括号编号
            pattern = r"\((\d+)\)$"
            match = re.search(pattern, base_name)
            
            if match:
                # 已有编号
                base_without_number = base_name[:match.start()]
                counter = 1
            else:
                # 第一个文件不加编号
                if not os.path.exists(file_path):
                    return file_path
                base_without_number = base_name
                counter = 1
            
            # 生成新的文件名
            while True:
                new_name = f"{base_without_number}({counter}){ext}"
                new_path = os.path.join(directory, new_name)
                if not os.path.exists(new_path):
                    return new_path
                counter += 1
                
        else:  # 默认：后缀递增方式
            counter = 1
            new_path = file_path
            
            while os.path.exists(new_path):
                new_name = f"{base_name}_{counter}{ext}"
                new_path = os.path.join(directory, new_name)
                counter += 1
                
            return new_path
        
    def create_log_file(self, target_path):
        """创建日志文件（废弃，保留兼容性）"""
        # 新的日志系统在create_session_log_directory中实现
        return None
        
    def files_are_identical(self, file1_path, file2_path):
        """比较两个文件是否完全相同"""
        try:
            # 先比较文件大小（O(1) 快速排除）
            if os.path.getsize(file1_path) != os.path.getsize(file2_path):
                return False
            
            # 内容哈希比较
            hash1 = self.calculate_file_hash(file1_path)
            hash2 = self.calculate_file_hash(file2_path)
            
            return hash1 == hash2
        except Exception as exc:
            if hasattr(self, 'log_entries'):
                self.log_entries.append(
                    f"比较文件内容失败，视作不相同: {file1_path} vs {file2_path} ({exc})"
                )
            return False

    
    def normalize_hash_algorithm(self, algorithm_name):
        """将 UI 算法名称归一化为 hashlib 可用名称。"""
        return self.HASH_ALGORITHM_MAP.get(algorithm_name, "sha256")

    def get_hash_fragment(self, digest, position, length):
        """根据位置和长度截取校验码片段。"""
        valid_length = length if length in {4, 8, 16, 32} else 8
        if position == "后N位":
            return digest[-valid_length:]
        return digest[:valid_length]

    def calculate_file_hash(self, file_path, algorithm_name="MD5", chunk_size=65536):
        """计算文件哈希值。

        chunk_size 默认 64KB，对大文件（RAW / 视频）比 8KB 快约 6-8 倍，
        同时保持对小文件友好的内存占用。
        """
        algorithm = self.normalize_hash_algorithm(algorithm_name)
        stat = os.stat(file_path)
        cache_key = (file_path, stat.st_size, stat.st_mtime_ns, algorithm)
        cached_digest = self.file_hash_cache.get(cache_key)
        if cached_digest:
            return cached_digest

        try:
            if algorithm == "blake3":
                try:
                    import blake3 as _blake3
                    hasher = _blake3.blake3()
                    with open(file_path, "rb") as f:
                        while chunk := f.read(chunk_size):
                            hasher.update(chunk)
                    digest = hasher.hexdigest()
                except ImportError:
                    # 降级到 SHA-256
                    if hasattr(self, 'log_entries'):
                        self.log_entries.append(
                            f"blake3 未安装，已降级为 SHA-256 计算: {file_path}"
                        )
                    hash_obj = hashlib.new("sha256")
                    with open(file_path, "rb") as f:
                        while chunk := f.read(chunk_size):
                            hash_obj.update(chunk)
                    digest = hash_obj.hexdigest()
            else:
                hash_obj = hashlib.new(algorithm)
                with open(file_path, "rb") as f:
                    while chunk := f.read(chunk_size):
                        hash_obj.update(chunk)
                digest = hash_obj.hexdigest()

            self.file_hash_cache[cache_key] = digest
            return digest
        except OSError as exc:
            if hasattr(self, 'log_entries'):
                self.log_entries.append(f"无法计算文件哈希 {file_path}: {exc}")
            raise
        
    def extract_special_format(self, file_info, config, message_callback):
        """解压特殊格式文件"""
        extracted_files = []
        
        if file_info['ext'] == '.livp':
            # 处理Live Photo
            temp_dir = None
            try:
                temp_dir = tempfile.mkdtemp(
                    prefix='_temp_extract_',
                    dir=os.path.dirname(file_info['path'])
                )
                
                # 尝试直接解压
                try:
                    self._extract_zip_safely(file_info['path'], temp_dir)
                except:
                    # 尝试改名为.zip后解压
                    temp_zip = os.path.join(temp_dir, os.path.basename(file_info['path']) + '.zip')
                    shutil.copy2(file_info['path'], temp_zip)
                    try:
                        self._extract_zip_safely(temp_zip, temp_dir)
                    finally:
                        os.remove(temp_zip)
                
                # 扫描解压出的文件
                for root, dirs, files in os.walk(temp_dir):
                    for file in files:
                        extracted_path = os.path.join(root, file)
                        ext = os.path.splitext(file)[1].lower()
                        if self._is_supported_media_extension(ext) and ext not in self.SPECIAL_FORMATS:
                            extracted_info = self.get_file_info(extracted_path)
                            # 保留原始文件的拍摄时间
                            extracted_info['taken_time'] = file_info['taken_time']
                            extracted_info['_cleanup_dir'] = temp_dir
                            extracted_files.append(extracted_info)

                if message_callback and extracted_files:
                    message_callback(f"成功解压 {file_info['name']}，得到 {len(extracted_files)} 个文件")
                    
            except Exception as e:
                if message_callback:
                    message_callback(f"解压 {file_info['name']} 失败: {str(e)}")
                if temp_dir:
                    shutil.rmtree(temp_dir, ignore_errors=True)
            else:
                if temp_dir and not extracted_files:
                    shutil.rmtree(temp_dir, ignore_errors=True)
                    
        return extracted_files
        
    def organize_remaining_files(self, config, message_callback):
        """整理剩余文件"""
        if not self.remaining_files:
            return
            
        if message_callback:
            message_callback(f"正在整理 {len(self.remaining_files)} 个剩余文件...")
            
        # 目标目录
        remaining_dir = os.path.join(config["target_path"], "_未整理文件")
        
        for file_info in self.remaining_files:
            try:
                # 保持原有的目录结构
                rel_path = os.path.relpath(file_info['path'], config['source_path'])
                target_path = os.path.join(remaining_dir, rel_path)
                target_dir = os.path.dirname(target_path)
                
                # 创建目录
                os.makedirs(target_dir, exist_ok=True)

                target_path, resolution = self.resolve_target_conflict(
                    file_info,
                    target_path,
                    config,
                    {
                        "success": 0,
                        "failed": 0,
                        "skipped": 0,
                        "duplicates_removed": 0
                    },
                    message_callback
                )
                if resolution not in {"process", "replace"}:
                    continue
                
                self._transfer_file(
                    file_info,
                    target_path,
                    config,
                    replace_existing=(resolution == "replace"),
                    message_callback=message_callback,
                )
                    
            except Exception as e:
                if message_callback:
                    message_callback(f"处理剩余文件失败: {file_info['name']} - {str(e)}")
                    
        if message_callback:
            message_callback("剩余文件整理完成")
        
    def extract_date_from_filename(self, filename):
        """从文件名中提取日期"""
        date_patterns = [
            (r'(?<!\d)(\d{4})(\d{2})(\d{2})[_\- ](\d{2})(\d{2})(\d{2})(?!\d)', True),
            (r'(?<!\d)(\d{4})[_\-](\d{2})[_\-](\d{2})[ T](\d{2})[:_\-](\d{2})[:_\-](\d{2})(?!\d)', True),
            (r'(?<![A-Za-z0-9])(?:IMG|DSC|PXL|MVIMG|VID|Screenshot)[_\-]?(\d{4})(\d{2})(\d{2})[_\-]?(\d{2})(\d{2})(\d{2})(?!\d)', True),
            (r'(?<![A-Za-z0-9])(?:IMG|DSC|PXL|MVIMG|VID|Screenshot)[_\-]?(\d{4})(\d{2})(\d{2})(?!\d)', False),
            (r'(?<!\d)(\d{4})[_\-](\d{2})[_\-](\d{2})(?!\d)', False),
            (r'(?<!\d)(\d{4})年(\d{2})月(\d{2})日', False),
            (r'(?<!\d)(\d{4})(\d{2})(\d{2})(?!\d)', False),
        ]
        
        for pattern, has_time in date_patterns:
            match = re.search(pattern, filename, re.IGNORECASE)
            if match:
                try:
                    groups = match.groups()
                    year, month, day = map(int, groups[:3])
                    if not (1900 <= year <= 2099):
                        continue

                    if has_time:
                        hour, minute, second = map(int, groups[3:6])
                    else:
                        hour, minute, second = 12, 0, 0

                    return datetime(year, month, day, hour, minute, second)
                except (ValueError, TypeError):
                    continue
                    
        return None 