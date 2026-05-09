# -*- coding: utf-8 -*-
"""
照片视频整理界面
"""
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QFileDialog, QComboBox, QCheckBox, QLineEdit,
    QGroupBox, QRadioButton, QTextEdit, QProgressBar,
    QTabWidget, QScrollArea, QButtonGroup, QGridLayout,
    QFrame, QDialog, QSpinBox
)
from PyQt6.QtCore import Qt, pyqtSignal, QThread, QTimer
from PyQt6.QtGui import QFont
from core.photo_video_processor import PhotoVideoProcessor
import os
import json
from datetime import datetime
from utils.file_operations import TRASH_SUPPORT_AVAILABLE

class ProcessThread(QThread):
    """处理线程"""
    progress = pyqtSignal(int)
    message = pyqtSignal(str)
    result_ready = pyqtSignal(dict)
    
    def __init__(self, processor, config):
        super().__init__()
        self.processor = processor
        self.config = config
        
    def run(self):
        """运行处理"""
        result = self.processor.process(
            self.config,
            progress_callback=self.progress.emit,
            message_callback=self.message.emit
        )
        self.result_ready.emit(result)

    def stop(self):
        """请求停止处理。"""
        self.processor.stop_processing()

class PhotoVideoOrganizer(QMainWindow):
    finished = pyqtSignal()
    
    def __init__(self):
        super().__init__()
        self.processor = PhotoVideoProcessor()
        self.source_path = ""
        self.target_path = ""
        self.format_checkboxes = {}
        # 初始化重命名相关属性
        self.rename_numbering = 0  # 0=后缀递增, 1=括号编号, 2=预留位数
        self.rename_digits = 2     # 预留位数
        self.rename_start = 1      # 起始编号
        self.rename_hash_algorithm = "SHA-256"
        self.rename_hash_position = "前N位"
        self.rename_hash_length = 8
        self.rename_append_hash = False
        # 初始化分类前缀属性
        self.use_type_prefix = True  # 默认使用分类前缀
        self.img_prefix = "IMG_"
        self.raw_prefix = "RAW_"
        self.video_prefix = "VID_"
        # 添加缺少的属性
        self.raw_formats_edit = None
        self.compressed_formats_edit = None
        self.raw_folder_name_edit = None
        self.compressed_folder_name_edit = None
        self.video_folder_name_edit = None
        self.init_ui()
        
    def init_ui(self):
        """初始化界面"""
        self.setWindowTitle("照片视频整理")
        self.resize(900, 520)
        self.setMinimumSize(780, 500)
        
        # 创建中心部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 主布局
        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(6)
        main_layout.setContentsMargins(10, 10, 10, 6)
        
        # 标题
        title_label = QLabel("📷 照片视频整理")
        title_font = QFont()
        title_font.setPointSize(16)
        title_font.setBold(True)
        title_label.setFont(title_font)
        main_layout.addWidget(title_label)
        
        # 主内容放入滚动区域，兼容较低分辨率
        content_scroll = QScrollArea()
        content_scroll.setWidgetResizable(True)
        content_scroll.setFrameShape(QFrame.Shape.NoFrame)
        main_layout.addWidget(content_scroll, 1)

        content_widget = QWidget()
        content_scroll.setWidget(content_widget)

        # 主要内容区域（左右分栏）
        content_layout = QHBoxLayout(content_widget)
        content_layout.setSpacing(2)
        content_layout.setContentsMargins(0, 0, 0, 0)
        
        # 左侧面板
        left_panel = QWidget()
        left_panel.setFixedWidth(320)
        left_layout = QVBoxLayout(left_panel)
        left_layout.setSpacing(4)  # 减小组件间距
        left_layout.setContentsMargins(0, 0, 4, 0)
        
        # 右侧面板
        right_panel = QWidget()
        right_panel.setMinimumWidth(380)
        right_layout = QVBoxLayout(right_panel)
        right_layout.setSpacing(4)  # 与左侧板块间距保持一致
        right_layout.setContentsMargins(4, 0, 0, 0)
        
        # === 左侧面板内容 ===
        
        # 路径选择组（紧凑布局）
        path_group = QGroupBox("路径设置")
        path_layout = QGridLayout()
        path_layout.setSpacing(4)  # 进一步减小间距
        path_layout.setContentsMargins(6, 6, 6, 6)
        
        # 源路径
        path_layout.addWidget(QLabel("源文件夹："), 0, 0)
        self.source_label = QLabel("未选择")
        self.source_label.setStyleSheet("padding: 4px; border-radius: 3px; font-style: italic;")  # 减小内边距
        path_layout.addWidget(self.source_label, 0, 1)
        self.source_btn = QPushButton("选择")
        self.source_btn.setMaximumWidth(60)
        self.source_btn.clicked.connect(self.select_source)
        path_layout.addWidget(self.source_btn, 0, 2)
        
        # 目标路径
        path_layout.addWidget(QLabel("目标文件夹："), 1, 0)
        self.target_label = QLabel("未选择")
        self.target_label.setStyleSheet("padding: 4px; border-radius: 3px; font-style: italic;")  # 减小内边距
        path_layout.addWidget(self.target_label, 1, 1)
        self.target_btn = QPushButton("选择")
        self.target_btn.setMaximumWidth(60)
        self.target_btn.clicked.connect(self.select_target)
        path_layout.addWidget(self.target_btn, 1, 2)
        
        path_layout.setColumnStretch(1, 1)
        path_group.setLayout(path_layout)
        self.path_group_box = path_group
        left_layout.addWidget(path_group)
        
        # 文件格式选择
        format_group = QGroupBox("文件格式")
        format_layout = QVBoxLayout()
        format_layout.setSpacing(4)
        format_layout.setContentsMargins(6, 6, 6, 6)
        
        format_button_layout = QHBoxLayout()
        self.format_select_btn = QPushButton("🔧 选择文件格式")
        self.format_select_btn.setMaximumWidth(150)
        self.format_select_btn.clicked.connect(self.show_format_selection_dialog)
        format_button_layout.addWidget(self.format_select_btn)
        
        self.format_count_label = QLabel("已选择：全部格式")
        self.format_count_label.setStyleSheet("color: #27ae60; font-size: 12px;")
        format_button_layout.addWidget(self.format_count_label)
        format_button_layout.addStretch()
        
        format_layout.addLayout(format_button_layout)

        heif_hint_label = QLabel("提示：HEIC/HEIF 的完整读取与元数据支持依赖 pillow-heif。")
        heif_hint_label.setWordWrap(True)
        heif_hint_label.setStyleSheet("color: #7f8c8d; font-size: 11px;")
        format_layout.addWidget(heif_hint_label)
        
        # 相机型号筛选
        camera_filter_layout = QHBoxLayout()
        self.filter_by_camera_check = QCheckBox("按相机型号筛选")
        self.filter_by_camera_check.stateChanged.connect(self.toggle_camera_filter)
        camera_filter_layout.addWidget(self.filter_by_camera_check)
        
        self.camera_keyword_edit = QLineEdit()
        self.camera_keyword_edit.setPlaceholderText("输入型号关键字，如 Canon, iPhone")
        self.camera_keyword_edit.setEnabled(False)
        camera_filter_layout.addWidget(self.camera_keyword_edit)
        
        format_layout.addLayout(camera_filter_layout)
        
        format_group.setLayout(format_layout)
        self.format_group_box = format_group
        left_layout.addWidget(format_group)
        
        # 初始化格式复选框（隐藏）
        self.format_checkboxes = {}
        self._init_format_checkboxes()
        
        # 整理选项组
        options_group = QGroupBox("整理选项")
        options_layout = QGridLayout()
        options_layout.setSpacing(4)  # 减小间距
        options_layout.setContentsMargins(6, 6, 6, 6)
        
        # 分类设置
        options_layout.addWidget(QLabel("分类方式："), 0, 0)
        self.classify_combo = QComboBox()
        self.classify_combo.addItems([
            "文件类型（照片/视频）",
            "拍摄日期（年/月）",
            "拍摄日期（年）",
            "文件类型 + 拍摄日期",
            "不分类",
            "按年月（YYYYMM）",
            "按年月（YYYY_MM）", 
            "按格式类型（RAW/压缩/视频）",
            "按年月 + 格式类型",
            "按格式类型 + 年月",
            "按文件扩展名 + 年月",
            "按年月和元数据（PHOTO/PIC）",
            "按素材类型 + 年月（PIC/PHOTO/RAW/VIDEO/REC）",
        ])
        self.classify_combo.currentIndexChanged.connect(self.update_naming_preview)
        options_layout.addWidget(self.classify_combo, 0, 1)
        
        # 重命名设置 - 统一使用弹窗设置
        self.rename_check = QCheckBox("重命名文件")
        self.rename_check.stateChanged.connect(self.toggle_rename_options)
        options_layout.addWidget(self.rename_check, 1, 0)
        
        self.rename_settings_btn = QPushButton("重命名设置")
        self.rename_settings_btn.setEnabled(False)
        self.rename_settings_btn.clicked.connect(self.show_rename_settings)
        options_layout.addWidget(self.rename_settings_btn, 1, 1)
        
        # 文件夹重命名设置 - 统一使用弹窗设置
        self.folder_rename_check = QCheckBox("重命名文件夹")
        self.folder_rename_check.stateChanged.connect(self.toggle_folder_rename_options)
        options_layout.addWidget(self.folder_rename_check, 2, 0)
        
        self.folder_rename_settings_btn = QPushButton("文件夹设置")
        self.folder_rename_settings_btn.setEnabled(False)
        self.folder_rename_settings_btn.clicked.connect(self.show_folder_rename_settings)
        options_layout.addWidget(self.folder_rename_settings_btn, 2, 1)
        
        # 保留原有的隐藏控件
        self.format_combo = QComboBox()
        self.format_combo.addItems([
            "YYYYMMDD_HHMMSS",
            "YYYY-MM-DD_HH-MM-SS",
            "YYYYMMDD",
            "YYYY年MM月DD日"
        ])
        self.format_combo.setVisible(False)
        
        self.prefix_edit = QLineEdit()
        self.prefix_edit.setText("IMG_")
        self.prefix_edit.setVisible(False)
        self.suffix_edit = QLineEdit()
        self.suffix_edit.setVisible(False)
        
        options_group.setLayout(options_layout)
        self.options_group_box = options_group
        left_layout.addWidget(options_group)
        
        # 冲突处理组
        conflict_group = QGroupBox("文件冲突处理")
        conflict_layout = QVBoxLayout()
        conflict_layout.setSpacing(4)
        conflict_layout.setContentsMargins(6, 6, 6, 6)
        
        # 冲突模式选择
        mode_layout = QGridLayout()
        mode_layout.setSpacing(4)
        self.conflict_group = QButtonGroup()
        
        self.skip_radio = QRadioButton("跳过")
        self.conflict_group.addButton(self.skip_radio, 0)
        mode_layout.addWidget(self.skip_radio, 0, 0)
        
        self.rename_radio = QRadioButton("自动重命名")
        self.rename_radio.setChecked(True)
        self.conflict_group.addButton(self.rename_radio, 1)
        mode_layout.addWidget(self.rename_radio, 0, 1)
        
        self.replace_radio = QRadioButton("安全替换")
        self.replace_radio.setToolTip("先备份旧目标文件，再使用同目录临时文件安全替换")
        self.conflict_group.addButton(self.replace_radio, 2)
        mode_layout.addWidget(self.replace_radio, 1, 0)
        
        self.compare_radio = QRadioButton("比较内容")
        self.compare_radio.setToolTip("内容相同且源文件更早时，会用较早源文件安全替换目标；否则默认只跳过重复源文件，不直接删除")
        self.conflict_group.addButton(self.compare_radio, 3)
        mode_layout.addWidget(self.compare_radio, 1, 1)
        
        conflict_layout.addLayout(mode_layout)
        
        # 安全替换的高级选项 (默认折叠/隐藏，仅在选择安全替换时显示)
        self.replace_options_widget = QWidget()
        replace_options_layout = QGridLayout(self.replace_options_widget)
        replace_options_layout.setContentsMargins(0, 0, 0, 0)
        replace_options_layout.setSpacing(4)
        
        self.replace_backup_dir_btn = QPushButton("旧目标备份目录")
        self.replace_backup_dir_btn.clicked.connect(self.select_replace_backup_dir)
        replace_options_layout.addWidget(self.replace_backup_dir_btn, 0, 0)

        self.replace_backup_dir_label = QLabel("未设置（默认使用目标文件夹/_replace_backup）")
        self.replace_backup_dir_label.setWordWrap(True)
        self.replace_backup_dir_label.setStyleSheet("color: #7f8c8d; font-size: 11px;")
        replace_options_layout.addWidget(self.replace_backup_dir_label, 0, 1)

        self.replace_backup_preserve_check = QCheckBox("备份时保留目标相对子路径")
        self.replace_backup_preserve_check.setChecked(True)
        self.replace_backup_preserve_check.setToolTip("以目标文件夹为根保留原有目录结构，便于回查旧文件")
        replace_options_layout.addWidget(self.replace_backup_preserve_check, 1, 0, 1, 2)

        self.replace_backup_hint_label = QLabel("未指定目录时会自动使用目标文件夹下的 _replace_backup。")
        self.replace_backup_hint_label.setWordWrap(True)
        self.replace_backup_hint_label.setStyleSheet("color: #7f8c8d; font-size: 11px;")
        replace_options_layout.addWidget(self.replace_backup_hint_label, 2, 0, 1, 2)
        
        self.replace_options_widget.setVisible(False)
        
        # 比较内容的高级选项 (默认折叠/隐藏，仅在选择比较内容时显示)
        self.compare_options_widget = QWidget()
        compare_options_layout = QGridLayout(self.compare_options_widget)
        compare_options_layout.setContentsMargins(0, 0, 0, 0)
        compare_options_layout.setSpacing(4)
        
        self.compare_duplicate_action_label = QLabel("重复处理:")
        self.compare_duplicate_action_label.setToolTip("当检测到内容完全相同且源文件不是更早版本时，决定如何处理源文件")
        compare_options_layout.addWidget(self.compare_duplicate_action_label, 0, 0)

        self.compare_duplicate_action_combo = QComboBox()
        self.compare_duplicate_action_combo.addItem("跳过重复源文件（推荐）", "skip")
        trash_option_text = "移到系统回收站" if TRASH_SUPPORT_AVAILABLE else "移到系统回收站（需 send2trash）"
        self.compare_duplicate_action_combo.addItem(trash_option_text, "trash")
        self.compare_duplicate_action_combo.addItem("移动到待删除目录", "quarantine")
        self.compare_duplicate_action_combo.setMaximumWidth(220)
        self.compare_duplicate_action_combo.setToolTip(
            "默认只跳过重复源文件，更保守；高级用户可改为移到系统回收站或待删除目录"
        )
        compare_options_layout.addWidget(self.compare_duplicate_action_combo, 0, 1)

        self.compare_duplicate_dir_btn = QPushButton("待删除目录")
        self.compare_duplicate_dir_btn.clicked.connect(self.select_compare_duplicate_dir)
        compare_options_layout.addWidget(self.compare_duplicate_dir_btn, 1, 0)

        self.compare_duplicate_dir_label = QLabel("未设置")
        self.compare_duplicate_dir_label.setWordWrap(True)
        self.compare_duplicate_dir_label.setStyleSheet("color: #7f8c8d; font-size: 11px;")
        compare_options_layout.addWidget(self.compare_duplicate_dir_label, 1, 1)

        self.compare_duplicate_preserve_check = QCheckBox("移动时保留源相对子路径")
        self.compare_duplicate_preserve_check.setChecked(True)
        self.compare_duplicate_preserve_check.setToolTip("以源文件夹为根保留原有目录结构，便于后续人工复核")
        compare_options_layout.addWidget(self.compare_duplicate_preserve_check, 2, 0, 1, 2)

        self.compare_duplicate_hint_label = QLabel()
        self.compare_duplicate_hint_label.setWordWrap(True)
        self.compare_duplicate_hint_label.setStyleSheet("color: #7f8c8d; font-size: 11px;")
        compare_options_layout.addWidget(self.compare_duplicate_hint_label, 3, 0, 1, 2)
        
        conflict_layout.addWidget(self.replace_options_widget)
        conflict_layout.addWidget(self.compare_options_widget)
        conflict_layout.addStretch()
        
        self.compare_options_widget.setVisible(False)
        
        conflict_group.setLayout(conflict_layout)
        self.conflict_group_box = conflict_group
        
        # 绑定冲突模式切换事件
        self.conflict_group.idToggled.connect(self.on_conflict_mode_changed)
        
        self.compare_duplicate_action_combo.currentIndexChanged.connect(self.update_compare_duplicate_options)
        
        # 高级选项组
        advanced_group = QGroupBox("高级选项")
        advanced_layout = QGridLayout()
        advanced_layout.setSpacing(4)  # 减小间距
        advanced_layout.setContentsMargins(6, 6, 6, 6)
        
        self.log_check = QCheckBox("记录详细日志")
        self.log_check.setChecked(True)
        advanced_layout.addWidget(self.log_check, 0, 0)
        
        self.copy_mode_check = QCheckBox("复制模式")
        self.copy_mode_check.setToolTip("保留原文件")
        advanced_layout.addWidget(self.copy_mode_check, 0, 1)
        
        self.organize_remaining_check = QCheckBox("整理剩余文件")
        self.organize_remaining_check.setToolTip("将未选择格式的文件整理到单独文件夹")
        advanced_layout.addWidget(self.organize_remaining_check, 1, 0)
        
        self.extract_special_check = QCheckBox("解压特殊格式")
        self.extract_special_check.setChecked(True)
        self.extract_special_check.setToolTip("自动解压LIVP等特殊格式")
        advanced_layout.addWidget(self.extract_special_check, 1, 1)
        
        self.use_modified_date_check = QCheckBox("无拍摄日期时用修改日期")
        self.use_modified_date_check.setToolTip("当无法获取拍摄日期时，使用文件修改日期进行分类")
        advanced_layout.addWidget(self.use_modified_date_check, 2, 0)
        
        self.extract_date_from_filename_check = QCheckBox("从文件名提取日期")
        self.extract_date_from_filename_check.setToolTip("尝试从文件名中提取日期信息进行分类")
        advanced_layout.addWidget(self.extract_date_from_filename_check, 2, 1)

        self.only_with_capture_metadata_check = QCheckBox("仅整理带拍摄元数据的文件")
        self.only_with_capture_metadata_check.setToolTip(
            "只处理带拍摄元数据的素材。当前支持：图片/RAW 的 EXIF，以及常见 MP4/MOV/3GP/3G2/M4V 视频容器中的拍摄时间元数据。"
            " 文件名日期、创建时间、修改时间不算拍摄元数据。"
        )
        advanced_layout.addWidget(self.only_with_capture_metadata_check, 3, 0, 1, 2)
        self.only_with_exif_check = self.only_with_capture_metadata_check
        
        advanced_group.setLayout(advanced_layout)
        self.advanced_group_box = advanced_group
        left_layout.addWidget(advanced_group)
        
        # 初始化高级选项显示状态
        self.on_conflict_mode_changed(1)  # 默认是自动重命名
        self.update_compare_duplicate_options()
        
        # 绑定复制模式切换事件
        self.copy_mode_check.toggled.connect(self.update_compare_duplicate_options)
        self.update_replace_backup_options()
        self.update_compare_duplicate_options()
        
        left_layout.addStretch()
        
        # === 右侧面板内容 ===
        
        # 顶部区域：左侧冲突处理，右侧结构示例与开始按钮上下排列
        top_section_layout = QHBoxLayout()
        top_section_layout.setSpacing(10)
        top_section_layout.setContentsMargins(0, 0, 0, 0)

        conflict_group.setMinimumHeight(150)
        top_section_layout.addWidget(conflict_group, 1, Qt.AlignmentFlag.AlignTop)
        
        right_top_widget = QWidget()
        right_top_layout = QVBoxLayout(right_top_widget)
        right_top_layout.setSpacing(10)
        right_top_layout.setContentsMargins(0, 0, 0, 0)
        self.right_top_widget = right_top_widget
        
        # 文件夹结构示例
        preview_group = QGroupBox("文件夹结构示例")
        preview_layout = QVBoxLayout()
        preview_layout.setSpacing(4)
        preview_layout.setContentsMargins(6, 6, 6, 6)
        
        self.preview_label = QLabel()
        self.preview_label.setStyleSheet("font-family: monospace; padding: 4px;")  # 减小内边距
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.preview_label.setMinimumHeight(78)
        preview_layout.addWidget(self.preview_label)
        preview_layout.addStretch()
        
        preview_group.setLayout(preview_layout)
        self.preview_group_box = preview_group
        right_top_layout.addWidget(preview_group)
        
        # 初始化预览
        self.update_naming_preview()
        
        # 开始整理按钮
        self.start_btn = QPushButton("🚀 开始整理")
        self.start_btn.setEnabled(False)
        self.start_btn.setFixedHeight(48)
        self.start_btn.setStyleSheet("""
            QPushButton:enabled {
                background-color: #27ae60;
                color: white;
                font-weight: bold;
                border-radius: 4px;
                font-size: 16px;
                border: none;
                padding: 6px 12px;
            }
            QPushButton:disabled {
                background-color: #95a5a6;
                color: white;
                border-radius: 4px;
                font-size: 16px;
                border: none;
                padding: 6px 12px;
            }
            QPushButton:hover:enabled {
                background-color: #219a52;
            }
            QPushButton:pressed:enabled {
                background-color: #1e8449;
            }
        """)
        self.start_btn.clicked.connect(self.start_processing)
        right_top_layout.addWidget(self.start_btn)
        
        top_section_layout.addWidget(right_top_widget, 1, Qt.AlignmentFlag.AlignTop)
        
        right_layout.addLayout(top_section_layout)

        # 日志区域
        log_group = QGroupBox("处理日志")
        log_layout = QVBoxLayout()
        log_layout.setSpacing(6)
        log_layout.setContentsMargins(6, 6, 6, 6)

        # 日志文本框
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMinimumHeight(72)
        self.log_text.setStyleSheet("""
            QTextEdit {
                font-size: 11px; 
                font-family: monospace;
                border-radius: 3px;
                padding: 6px;
            }
        """)
        log_layout.addWidget(self.log_text, 1)

        log_footer_layout = QHBoxLayout()
        log_footer_layout.setContentsMargins(0, 0, 0, 0)
        log_footer_layout.setSpacing(12)

        self.progress_bar = QProgressBar()
        self.progress_bar.setMinimum(0)
        self.progress_bar.setMaximum(100)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setFormat("等待开始...")
        self.progress_bar.setFixedHeight(18)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                border: 1px solid grey;
                border-radius: 4px;
                text-align: center;
                font-weight: bold;
            }
            QProgressBar::chunk {
                background-color: #3498db;
                border-radius: 3px;
            }
        """)
        log_footer_layout.addWidget(self.progress_bar, 1)
        
        clear_log_btn = QPushButton("清空日志")
        clear_log_btn.setMaximumWidth(80)
        clear_log_btn.setStyleSheet("""
            QPushButton {
                background-color: #6c757d;
                color: white;
                border: none;
                padding: 4px 8px;
                border-radius: 3px;
                font-size: 11px;
            }
            QPushButton:hover {
                background-color: #5a6268;
            }
        """)
        clear_log_btn.clicked.connect(lambda: self.log_text.clear())
        log_footer_layout.addWidget(clear_log_btn)
        log_layout.addLayout(log_footer_layout)

        log_group.setLayout(log_layout)
        self.log_group_box = log_group
        right_layout.addWidget(log_group)
        right_layout.addStretch(1)
        
        # 添加左右面板到主布局
        content_layout.addWidget(left_panel)
        content_layout.addWidget(right_panel)
        content_layout.setStretch(0, 1)
        content_layout.setStretch(1, 1)
        QTimer.singleShot(0, self._sync_right_panel_heights)
        
        # 创建临时隐藏的输入字段（为了保持兼容性）
        self.raw_formats_edit = QLineEdit()
        self.raw_formats_edit.setText(".raw .cr2 .nef .arw .dng .orf .rw2 .pef .sr2 .srw .raf .cr3")
        self.raw_formats_edit.setVisible(False)
        
        self.compressed_formats_edit = QLineEdit()
        self.compressed_formats_edit.setText(".jpg .jpeg .png .gif .bmp .webp .heic .heif")
        self.compressed_formats_edit.setVisible(False)
        
        self.raw_folder_name_edit = QLineEdit()
        self.raw_folder_name_edit.setText("RAW")
        self.raw_folder_name_edit.setVisible(False)
        
        self.compressed_folder_name_edit = QLineEdit() 
        self.compressed_folder_name_edit.setText("IMG")
        self.compressed_folder_name_edit.setVisible(False)
        
        self.video_folder_name_edit = QLineEdit()
        self.video_folder_name_edit.setText("VID")
        self.video_folder_name_edit.setVisible(False)
        
    def _init_format_checkboxes(self):
        """初始化格式复选框"""
        for category, formats in self.get_format_categories():
            for fmt in formats:
                checkbox = QCheckBox(fmt)
                checkbox.setChecked(True)  # 默认选中
                checkbox.setVisible(False)  # 隐藏
                self.format_checkboxes[fmt] = checkbox

    def get_format_categories(self):
        """基于核心处理器能力生成格式分类。"""
        return [
            ("常见图片", ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.tiff', '.tif', '.ico', '.jpe']),
            ("RAW照片", ['.raw', '.cr2', '.nef', '.arw', '.dng', '.orf', '.rw2', '.pef', '.sr2', '.srw', '.dcr', '.bay', '.crw', '.erf', '.raf', '.mrw', '.nrw', '.kdc', '.dcs', '.cr3']),
            ("Apple格式", ['.heic', '.heif', '.livp']),
            ("常见视频", ['.mp4', '.avi', '.mov', '.wmv', '.mkv', '.flv', '.m4v', '.mpg', '.mpeg', '.webm']),
            ("高清视频", ['.m2ts', '.mts', '.ts', '.vob', '.3gp', '.3g2', '.asf', '.ogv', '.rm', '.rmvb', '.f4v', '.divx', '.xvid', '.h264', '.h265']),
            ("其他格式", ['.svg', '.psd', '.tga'])
        ]

    def show_format_selection_dialog(self):
        """显示文件格式选择弹窗"""
        dialog = QDialog(self)
        dialog.setWindowTitle("选择文件格式")
        dialog.setMinimumWidth(500)
        dialog.setMinimumHeight(400)
        
        layout = QVBoxLayout(dialog)
        
        # 说明
        info_label = QLabel("选择要整理的文件格式：")
        info_label.setStyleSheet("font-weight: bold; margin-bottom: 10px;")
        layout.addWidget(info_label)
        
        # 快速选择按钮
        button_layout = QHBoxLayout()
        button_layout.addWidget(QLabel("快速选择："))
        
        select_all_btn = QPushButton("全选")
        select_all_btn.setMaximumWidth(60)
        select_all_btn.clicked.connect(lambda: self._set_all_formats_checked(True))
        button_layout.addWidget(select_all_btn)
        
        select_none_btn = QPushButton("清空")
        select_none_btn.setMaximumWidth(60)
        select_none_btn.clicked.connect(lambda: self._set_all_formats_checked(False))
        button_layout.addWidget(select_none_btn)
        
        select_common_btn = QPushButton("常用")
        select_common_btn.setMaximumWidth(60)
        select_common_btn.clicked.connect(self._select_common_formats)
        button_layout.addWidget(select_common_btn)
        
        button_layout.addStretch()
        layout.addLayout(button_layout)
        
        # 格式复选框网格
        scroll_area = QScrollArea()
        scroll_widget = QWidget()
        formats_grid = QGridLayout(scroll_widget)
        formats_grid.setSpacing(5)
        
        # 创建临时复选框引用
        temp_checkboxes = {}
        
        row = 0
        for category, formats in self.get_format_categories():
            # 分类标题
            category_label = QLabel(f"<b>{category}：</b>")
            formats_grid.addWidget(category_label, row, 0, 1, 4)
            row += 1
            
            # 格式复选框
            col = 0
            for fmt in formats:
                checkbox = QCheckBox(fmt)
                # 保持之前的选择状态
                if fmt in self.format_checkboxes and self.format_checkboxes[fmt]:
                    checkbox.setChecked(self.format_checkboxes[fmt].isChecked())
                else:
                    checkbox.setChecked(True)  # 默认选中
                temp_checkboxes[fmt] = checkbox
                formats_grid.addWidget(checkbox, row, col)
                col += 1
                if col >= 4:  # 每行4个
                    col = 0
                    row += 1
            if col > 0:
                row += 1
                
        scroll_widget.setLayout(formats_grid)
        scroll_area.setWidget(scroll_widget)
        scroll_area.setWidgetResizable(True)
        layout.addWidget(scroll_area)
        
        # 按钮
        button_layout = QHBoxLayout()
        
        ok_btn = QPushButton("确定")
        ok_btn.clicked.connect(lambda: self._apply_format_selection(temp_checkboxes, dialog))
        button_layout.addWidget(ok_btn)
        
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(dialog.reject)
        button_layout.addWidget(cancel_btn)
        
        layout.addLayout(button_layout)
        
        # 保存临时引用以便快速选择按钮使用
        self._temp_format_checkboxes = temp_checkboxes
        
        dialog.exec()
        
        # 清理临时引用
        if hasattr(self, '_temp_format_checkboxes'):
            delattr(self, '_temp_format_checkboxes')
            
    def _set_all_formats_checked(self, checked):
        """设置所有格式的选择状态"""
        if hasattr(self, '_temp_format_checkboxes'):
            for checkbox in self._temp_format_checkboxes.values():
                checkbox.setChecked(checked)
                
    def _select_common_formats(self):
        """选择常用格式"""
        if hasattr(self, '_temp_format_checkboxes'):
            common_formats = {'.jpg', '.jpeg', '.png', '.gif', '.mp4', '.mov', '.heic'}
            for fmt, checkbox in self._temp_format_checkboxes.items():
                checkbox.setChecked(fmt in common_formats)
                
    def _apply_format_selection(self, temp_checkboxes, dialog):
        """应用格式选择"""
        # 更新主复选框字典
        for fmt, checkbox in temp_checkboxes.items():
            if fmt not in self.format_checkboxes:
                self.format_checkboxes[fmt] = QCheckBox(fmt)  # 创建隐藏的复选框
                self.format_checkboxes[fmt].setVisible(False)
            self.format_checkboxes[fmt].setChecked(checkbox.isChecked())
            
        # 更新显示的计数
        selected_count = sum(1 for checkbox in self.format_checkboxes.values() 
                           if checkbox and checkbox.isChecked())
        total_count = len(self.format_checkboxes)
        
        if selected_count == total_count:
            self.format_count_label.setText("已选择：全部格式")
            self.format_count_label.setStyleSheet("color: #27ae60; font-size: 12px;")
        elif selected_count == 0:
            self.format_count_label.setText("已选择：无")
            self.format_count_label.setStyleSheet("color: #e74c3c; font-size: 12px;")
        else:
            self.format_count_label.setText(f"已选择：{selected_count}/{total_count}")
            self.format_count_label.setStyleSheet("color: #f39c12; font-size: 12px;")
            
        dialog.accept() 

    def check_ready(self):
        """检查是否可以开始"""
        ready = bool(self.source_path and self.target_path)
        self.start_btn.setEnabled(ready)
            
    def select_source(self):
        """选择源文件夹"""
        path = QFileDialog.getExistingDirectory(self, "选择源文件夹")
        if path:
            self.source_path = path
            self.source_label.setText(path)
            self.source_label.setStyleSheet("padding: 5px; border-radius: 3px; font-weight: bold;")
            self.check_ready()
            
    def select_target(self):
        """选择目标文件夹"""
        path = QFileDialog.getExistingDirectory(self, "选择目标文件夹")
        if path:
            self.target_path = path
            self.target_label.setText(path)
            self.target_label.setStyleSheet("padding: 5px; border-radius: 3px; font-weight: bold;")
            self.check_ready()

    def select_replace_backup_dir(self):
        """选择旧目标备份目录"""
        path = QFileDialog.getExistingDirectory(self, "选择旧目标备份目录")
        if path:
            self.replace_backup_dir = path
            self.replace_backup_dir_label.setText(path)
            self.replace_backup_dir_label.setStyleSheet("font-size: 11px; font-weight: bold;")

    def select_compare_duplicate_dir(self):
        """选择重复文件待删除目录"""
        path = QFileDialog.getExistingDirectory(self, "选择重复文件待删除目录")
        if path:
            self.compare_duplicate_dir = path
            self.compare_duplicate_dir_label.setText(path)
            self.compare_duplicate_dir_label.setStyleSheet("font-size: 11px; font-weight: bold;")

    def update_replace_backup_options(self):
        """根据冲突模式启用或禁用安全替换备份设置。"""
        enabled = self.replace_radio.isChecked()
        self.replace_backup_dir_btn.setEnabled(enabled)
        self.replace_backup_preserve_check.setEnabled(enabled)
        self.replace_backup_hint_label.setEnabled(enabled)
        self.replace_backup_dir_label.setEnabled(enabled)

    def _sync_right_panel_heights(self):
        """根据左侧板块高度同步右侧两大区域，避免切换选项时框体跳动。"""
        required_attrs = (
            "path_group_box",
            "format_group_box",
            "options_group_box",
            "advanced_group_box",
            "conflict_group_box",
            "right_top_widget",
            "log_group_box",
        )
        if not all(hasattr(self, attr) for attr in required_attrs):
            return

        left_spacing = 4
        conflict_height = (
            self.path_group_box.sizeHint().height()
            + self.format_group_box.sizeHint().height()
            + left_spacing
        )
        log_height = (
            self.options_group_box.sizeHint().height()
            + self.advanced_group_box.sizeHint().height()
            + left_spacing
        )

        self.conflict_group_box.setFixedHeight(conflict_height)
        self.right_top_widget.setFixedHeight(conflict_height)
        self.log_group_box.setFixedHeight(log_height)

    def on_conflict_mode_changed(self, *_):
        """处理冲突模式切换事件"""
        button_id = self.conflict_group.checkedId()
        # 2 是安全替换，3 是比较内容
        self.replace_options_widget.setVisible(button_id == 2)
        self.compare_options_widget.setVisible(button_id == 3)
        self.update_replace_backup_options()
        self.update_compare_duplicate_options()
        self._sync_right_panel_heights()

    def update_compare_duplicate_options(self):
        """根据冲突模式与复制模式启用或禁用重复处理设置。"""
        compare_enabled = self.compare_radio.isChecked()
        effective_enabled = compare_enabled and not self.copy_mode_check.isChecked()
        action_mode = self.compare_duplicate_action_combo.currentData() or "skip"
        quarantine_enabled = effective_enabled and action_mode == "quarantine"

        self.compare_duplicate_action_label.setEnabled(compare_enabled)
        self.compare_duplicate_action_combo.setEnabled(effective_enabled)
        self.compare_duplicate_dir_btn.setEnabled(quarantine_enabled)
        self.compare_duplicate_dir_label.setEnabled(quarantine_enabled)
        self.compare_duplicate_preserve_check.setEnabled(quarantine_enabled)
        self.compare_duplicate_hint_label.setEnabled(compare_enabled)
        self.compare_duplicate_dir_btn.setVisible(compare_enabled and action_mode == "quarantine")
        self.compare_duplicate_dir_label.setVisible(compare_enabled and action_mode == "quarantine")
        self.compare_duplicate_preserve_check.setVisible(compare_enabled and action_mode == "quarantine")

        if not compare_enabled:
            hint_text = "仅“比较内容”模式生效；默认推荐只跳过重复源文件，不做删除。"
        elif self.copy_mode_check.isChecked():
            hint_text = "复制模式下不会删除或移走源文件；发现重复内容时会直接跳过复制。"
        elif action_mode == "skip":
            hint_text = "推荐：只跳过重复源文件，不做删除，最不容易误伤原始文件。"
        elif action_mode == "trash":
            if TRASH_SUPPORT_AVAILABLE:
                hint_text = "重复源文件会移到系统回收站，可在系统中恢复。"
            else:
                hint_text = "当前环境未安装 send2trash，系统回收站模式不可用。"
        else:
            hint_text = "重复源文件会移到指定目录，适合先人工复核，再决定最终删除。"

        self.compare_duplicate_hint_label.setText(hint_text)
        self._sync_right_panel_heights()
            
    def toggle_rename_options(self, state):
        """切换重命名选项"""
        enabled = state == Qt.CheckState.Checked.value
        self.rename_settings_btn.setEnabled(enabled)
        
    def toggle_folder_rename_options(self, state):
        """切换文件夹重命名选项"""
        enabled = state == Qt.CheckState.Checked.value
        self.folder_rename_settings_btn.setEnabled(enabled)

    def toggle_camera_filter(self, state):
        """切换相机筛选输入框"""
        enabled = state == Qt.CheckState.Checked.value
        self.camera_keyword_edit.setEnabled(enabled)
        if enabled:
            self.camera_keyword_edit.setFocus()

    def start_processing(self):
        """开始处理"""
        if not self.source_path or not self.target_path:
            self.add_log("错误：请先选择源文件夹和目标文件夹")
            return

        if os.path.normcase(os.path.abspath(self.source_path)) == os.path.normcase(os.path.abspath(self.target_path)):
            self.add_log("错误：为避免数据覆盖和误整理，不支持原地整理。请选择不同的目标文件夹。")
            return

        # 获取选中的格式
        selected_formats = []
        for fmt, checkbox in self.format_checkboxes.items():
            if checkbox.isChecked():
                selected_formats.append(fmt)
        
        if not selected_formats:
            self.add_log("错误：未选择任何文件格式")
            return
        
        # 获取配置
        config = {
            "source_path": self.source_path,
            "target_path": self.target_path,
            "selected_formats": selected_formats,
            "classify_by": self.classify_combo.currentIndex(),
            "rename": self.rename_check.isChecked(),
            "rename_format": self.format_combo.currentText(),
            "prefix": self.prefix_edit.text(),
            "suffix": self.suffix_edit.text(),
            "conflict_mode": self.conflict_group.checkedId(),
            "create_log": self.log_check.isChecked(),
            "copy_mode": self.copy_mode_check.isChecked(),
            "organize_remaining": self.organize_remaining_check.isChecked(),
            "extract_special": self.extract_special_check.isChecked(),
            # 新增的日期处理选项
            "use_modified_date": self.use_modified_date_check.isChecked(),
            "extract_date_from_filename": self.extract_date_from_filename_check.isChecked(),
            "only_with_capture_metadata": self.only_with_capture_metadata_check.isChecked(),
            # 格式分类设置
            "raw_formats": self.raw_formats_edit.text().strip().split() if self.raw_formats_edit.text().strip() else [],
            "compressed_formats": self.compressed_formats_edit.text().strip().split() if self.compressed_formats_edit.text().strip() else [],
            # 文件夹命名设置
            "raw_folder_name": self.raw_folder_name_edit.text() or "RAW",
            "compressed_folder_name": self.compressed_folder_name_edit.text() or "IMG",
            "video_folder_name": self.video_folder_name_edit.text() or "VID",
            # 文件夹重命名设置
            "folder_rename": self.folder_rename_check.isChecked(),
            "photo_folder_name": getattr(self, 'photo_folder_name', '照片'),
            "video_folder_name_2": getattr(self, 'video_folder_name_2', '视频'),
            "year_folder_format": getattr(self, 'year_folder_format', 0),
            "month_folder_format": getattr(self, 'month_folder_format', 0),
            "year_month_format": getattr(self, 'year_month_format', 0),
            "folder_separator": getattr(self, 'folder_separator', 0),
            # 自定义格式设置
            "year_folder_custom": getattr(self, 'year_folder_custom', ''),
            "month_folder_custom": getattr(self, 'month_folder_custom', ''),
            "year_month_custom": getattr(self, 'year_month_custom', ''),
            "folder_separator_custom": getattr(self, 'folder_separator_custom', ''),
            # 前缀后缀设置
            "folder_prefix": getattr(self, 'folder_prefix', ''),
            "folder_suffix": getattr(self, 'folder_suffix', ''),
            # 重命名设置
            "rename_numbering": getattr(self, 'rename_numbering', 0),
            "rename_digits": getattr(self, 'rename_digits', 2),
            "rename_start": getattr(self, 'rename_start', 1),
            "rename_append_hash": getattr(self, 'rename_append_hash', False),
            "rename_hash_algorithm": getattr(self, 'rename_hash_algorithm', 'SHA-256'),
            "rename_hash_position": getattr(self, 'rename_hash_position', '前N位'),
            "rename_hash_length": getattr(self, 'rename_hash_length', 8),
            # 分类前缀设置
            "use_type_prefix": getattr(self, 'use_type_prefix', True),
            "img_prefix": getattr(self, 'img_prefix', 'IMG_'),
            "raw_prefix": getattr(self, 'raw_prefix', 'RAW_'),
            "video_prefix": getattr(self, 'video_prefix', 'VID_'),
            # 相机筛选
            "filter_by_camera": self.filter_by_camera_check.isChecked(),
            "camera_keyword": self.camera_keyword_edit.text().strip()
        }

        config["replace_backup_dir"] = getattr(self, 'replace_backup_dir', '').strip()
        config["replace_backup_preserve_relative"] = self.replace_backup_preserve_check.isChecked()
        config["compare_duplicate_action"] = self.compare_duplicate_action_combo.currentData() or "skip"
        config["compare_duplicate_dir"] = getattr(self, 'compare_duplicate_dir', '').strip()
        config["compare_duplicate_preserve_relative"] = self.compare_duplicate_preserve_check.isChecked()

        if config["conflict_mode"] == 3 and not config["copy_mode"]:
            if config["compare_duplicate_action"] == "trash" and not TRASH_SUPPORT_AVAILABLE:
                self.add_log("错误：当前环境未安装 send2trash，无法把重复文件移到系统回收站。")
                return
            if config["compare_duplicate_action"] == "quarantine" and not config["compare_duplicate_dir"]:
                self.add_log("错误：请先为“比较内容”模式选择重复文件待删除目录。")
                return
        
        # 禁用控件
        self.start_btn.setEnabled(False)
        
        # 清空日志
        self.log_text.clear()
        self.progress_bar.setFormat("准备中...")
        self.add_log("开始处理...")
        self.add_log(f"源文件夹: {config['source_path']}")
        self.add_log(f"目标文件夹: {config['target_path']}")
        self.add_log(f"选中的格式: {', '.join(selected_formats)}")
        if config["only_with_capture_metadata"]:
            self.add_log(
                "提示：已启用“仅整理带拍摄元数据的文件”；"
                "当前会保留带 EXIF 的图片/RAW，以及可读到拍摄时间元数据的常见视频；"
                "文件名日期和修改时间不会被当作拍摄元数据。"
            )
        if config["conflict_mode"] == 2 and not config["replace_backup_dir"]:
            self.add_log("提示：安全替换未单独指定备份目录，将使用目标文件夹下的 _replace_backup")
        if config["conflict_mode"] == 3:
            if config["copy_mode"]:
                self.add_log("提示：比较内容 + 复制模式下，重复源文件只会跳过，不会删除或移走。")
            elif config["compare_duplicate_action"] == "trash":
                self.add_log("提示：比较内容发现重复时，会把重复源文件移到系统回收站。")
            elif config["compare_duplicate_action"] == "quarantine":
                self.add_log(
                    "提示：比较内容发现重复时，会把重复源文件移到待删除目录："
                    f"{config['compare_duplicate_dir']}"
                )
            else:
                self.add_log("提示：比较内容发现重复时，默认只跳过重复源文件。")
        
        # 创建并启动处理线程
        self.process_thread = ProcessThread(self.processor, config)
        self.process_thread.progress.connect(self.update_progress)
        self.process_thread.message.connect(self.add_log)
        self.process_thread.result_ready.connect(self.processing_finished)
        self.process_thread.finished.connect(self.process_thread.deleteLater)
        self.process_thread.start()
        
    def update_progress(self, value):
        """更新进度"""
        self.progress_bar.setValue(value)
        if value > 0:
            self.progress_bar.setFormat(f"处理中... {value}%")
        
    def add_log(self, message):
        """添加日志"""
        self.log_text.append(message)
        
    def processing_finished(self, result):
        """处理完成"""
        self.add_log("\n处理完成！")
        self.add_log(f"总文件数: {result.get('total', 0)}")
        self.add_log(f"成功处理: {result.get('success', 0)}")
        self.add_log(f"失败: {result.get('failed', 0)}")
        self.add_log(f"跳过: {result.get('skipped', 0)}")
        duplicate_skipped = result.get('duplicates_skipped', 0)
        duplicate_trashed = result.get('duplicates_trashed', 0)
        duplicate_quarantined = result.get('duplicates_quarantined', 0)
        if duplicate_skipped or duplicate_trashed or duplicate_quarantined:
            self.add_log("重复源文件处理统计:")
            self.add_log(f"- 跳过: {duplicate_skipped}")
            self.add_log(f"- 移到回收站: {duplicate_trashed}")
            self.add_log(f"- 移到待删除目录: {duplicate_quarantined}")
        
        self.progress_bar.setFormat("处理完成")
        self.start_btn.setEnabled(True)
            
    def closeEvent(self, event):
        """关闭事件"""
        if hasattr(self, 'process_thread') and self.process_thread.isRunning():
            self.process_thread.stop()
            self.process_thread.wait()
        self.finished.emit()
        event.accept()

    def show_rename_settings(self):
        """显示重命名设置"""
        dialog = QDialog(self)
        dialog.setWindowTitle("重命名设置")
        dialog.setMinimumWidth(600)
        dialog.setMinimumHeight(500)
        
        layout = QVBoxLayout(dialog)
        
        # 基本格式设置
        format_group = QGroupBox("时间格式")
        format_layout = QVBoxLayout()
        
        format_info = QLabel("选择文件的时间戳格式：")
        format_info.setStyleSheet("margin-bottom: 10px; font-size: 12px; font-style: italic;")
        format_layout.addWidget(format_info)
        
        format_combo = QComboBox()
        format_combo.addItems([
            "YYYYMMDD_HHMMSS",
            "YYYY-MM-DD_HH-MM-SS",
            "YYYYMMDD",
            "YYYY年MM月DD日"
        ])
        format_combo.setCurrentText(self.format_combo.currentText())
        format_layout.addWidget(format_combo)

        format_group.setLayout(format_layout)
        layout.addWidget(format_group)

        # 校验码设置（高级，默认折叠）
        hash_outer_group = QGroupBox("校验码（高级）")
        hash_outer_layout = QVBoxLayout()

        hash_enable_check = QCheckBox("附加校验码到文件名末尾（确保同内容文件名相同、不同内容文件名不同）")
        hash_enable_check.setChecked(getattr(self, 'rename_append_hash', False))
        hash_outer_layout.addWidget(hash_enable_check)

        hash_detail_widget = QWidget()
        hash_layout = QGridLayout(hash_detail_widget)
        hash_layout.setSpacing(8)
        hash_layout.setContentsMargins(20, 4, 0, 4)

        hash_layout.addWidget(QLabel("算法："), 0, 0)
        hash_algorithm_combo = QComboBox()
        hash_algorithm_combo.addItems(["SHA-256", "MD5", "SHA-1", "SHA-512", "SHA3-256", "BLAKE2b", "BLAKE3"])
        hash_algorithm_combo.setCurrentText(self.rename_hash_algorithm)
        hash_layout.addWidget(hash_algorithm_combo, 0, 1)

        hash_layout.addWidget(QLabel("截取位置："), 1, 0)
        hash_position_combo = QComboBox()
        hash_position_combo.addItems(["前N位", "后N位"])
        hash_position_combo.setCurrentText(self.rename_hash_position)
        hash_layout.addWidget(hash_position_combo, 1, 1)

        hash_layout.addWidget(QLabel("长度："), 2, 0)
        hash_length_combo = QComboBox()
        hash_length_combo.addItems(["4", "8", "16", "32"])
        hash_length_combo.setCurrentText(str(self.rename_hash_length))
        hash_layout.addWidget(hash_length_combo, 2, 1)

        hash_hint = QLabel(
            "推荐：SHA-256 + 前8位。位数越长碰撞概率越低，16 位更稳妥。\n"
            "BLAKE3 需安装 blake3 包（requirements-full.txt 已包含，可选安装）。\n"
            "注：Apple Silicon 上 SHA-256 有芯片硬件加速，实际速度与 BLAKE3 持平甚至更快；\n"
            "在 Intel/AMD 处理器上 BLAKE3 更有优势。"
        )
        hash_hint.setWordWrap(True)
        hash_hint.setStyleSheet("color: #666; font-size: 11px;")
        hash_layout.addWidget(hash_hint, 3, 0, 1, 2)

        hash_outer_layout.addWidget(hash_detail_widget)
        hash_outer_group.setLayout(hash_outer_layout)
        layout.addWidget(hash_outer_group)

        def toggle_hash_detail():
            hash_detail_widget.setEnabled(hash_enable_check.isChecked())

        hash_enable_check.toggled.connect(toggle_hash_detail)
        toggle_hash_detail()
        
        # 前缀设置组
        prefix_group = QGroupBox("前缀设置") 
        prefix_layout = QVBoxLayout()
        
        # 使用分类前缀的选项
        type_prefix_check = QCheckBox("使用分类前缀（根据文件类型自动选择前缀）")
        type_prefix_check.setChecked(self.use_type_prefix)
        prefix_layout.addWidget(type_prefix_check)
        
        # 分类前缀设置区域
        type_prefix_widget = QWidget()
        type_prefix_grid = QGridLayout(type_prefix_widget)
        type_prefix_grid.setContentsMargins(20, 10, 10, 10)
        
        type_prefix_grid.addWidget(QLabel("压缩照片前缀："), 0, 0)
        img_prefix_edit = QLineEdit()
        img_prefix_edit.setText(self.img_prefix)
        img_prefix_edit.setPlaceholderText("如：IMG_")
        type_prefix_grid.addWidget(img_prefix_edit, 0, 1)
        
        type_prefix_grid.addWidget(QLabel("RAW照片前缀："), 1, 0)
        raw_prefix_edit = QLineEdit()
        raw_prefix_edit.setText(self.raw_prefix)
        raw_prefix_edit.setPlaceholderText("如：RAW_")
        type_prefix_grid.addWidget(raw_prefix_edit, 1, 1)
        
        type_prefix_grid.addWidget(QLabel("视频文件前缀："), 2, 0)
        video_prefix_edit = QLineEdit()
        video_prefix_edit.setText(self.video_prefix)
        video_prefix_edit.setPlaceholderText("如：VID_")
        type_prefix_grid.addWidget(video_prefix_edit, 2, 1)
        
        prefix_layout.addWidget(type_prefix_widget)
        
        # 统一前缀设置
        prefix_layout.addWidget(QLabel("统一前缀（当不使用分类前缀时）："))
        unified_prefix_edit = QLineEdit()
        unified_prefix_edit.setText(self.prefix_edit.text())
        unified_prefix_edit.setPlaceholderText("如：IMG_")
        prefix_layout.addWidget(unified_prefix_edit)
        
        # 绑定切换事件
        def toggle_prefix_mode():
            type_prefix_widget.setEnabled(type_prefix_check.isChecked())
            unified_prefix_edit.setEnabled(not type_prefix_check.isChecked())
        
        type_prefix_check.stateChanged.connect(lambda: toggle_prefix_mode())
        toggle_prefix_mode()  # 初始化状态
        
        prefix_group.setLayout(prefix_layout)
        layout.addWidget(prefix_group)
        
        # 后缀设置
        suffix_group = QGroupBox("后缀设置")
        suffix_layout = QVBoxLayout()
        
        suffix_layout.addWidget(QLabel("文件后缀（在扩展名前）："))
        suffix_edit = QLineEdit()
        suffix_edit.setText(self.suffix_edit.text())
        suffix_edit.setPlaceholderText("如：_edited")
        suffix_layout.addWidget(suffix_edit)
        
        suffix_group.setLayout(suffix_layout)
        layout.addWidget(suffix_group)
        
        # 编号方式设置
        numbering_group = QGroupBox("重复文件编号方式")
        numbering_layout = QVBoxLayout()
        
        numbering_radio_group = QButtonGroup()
        
        suffix_radio = QRadioButton("后缀递增（文件名_1, 文件名_2）")
        suffix_radio.setChecked(self.rename_numbering == 0)
        numbering_radio_group.addButton(suffix_radio, 0)
        numbering_layout.addWidget(suffix_radio)
        
        bracket_radio = QRadioButton("括号编号（文件名(1), 文件名(2)）")
        bracket_radio.setChecked(self.rename_numbering == 1)
        numbering_radio_group.addButton(bracket_radio, 1)
        numbering_layout.addWidget(bracket_radio)
        
        digit_radio = QRadioButton("预留位数（文件名01, 文件名02）")
        digit_radio.setChecked(self.rename_numbering == 2)
        numbering_radio_group.addButton(digit_radio, 2)
        numbering_layout.addWidget(digit_radio)
        
        # 预留位数设置
        digit_layout = QHBoxLayout()
        digit_layout.addWidget(QLabel("预留位数："))
        digit_spin = QSpinBox()
        digit_spin.setMinimum(1)
        digit_spin.setMaximum(6)
        digit_spin.setValue(self.rename_digits)
        digit_spin.setEnabled(self.rename_numbering == 2)
        digit_layout.addWidget(digit_spin)
        
        digit_layout.addWidget(QLabel("起始编号："))
        start_spin = QSpinBox()
        start_spin.setMinimum(0)
        start_spin.setMaximum(999)
        start_spin.setValue(self.rename_start)
        digit_layout.addWidget(start_spin)
        
        digit_layout.addStretch()
        numbering_layout.addLayout(digit_layout)
        
        # 绑定状态切换
        def toggle_digit_settings():
            digit_spin.setEnabled(numbering_radio_group.checkedId() == 2)
            
        numbering_radio_group.idClicked.connect(lambda: toggle_digit_settings())
        
        numbering_group.setLayout(numbering_layout)
        layout.addWidget(numbering_group)
        
        # 预览区域
        preview_group = QGroupBox("重命名预览")
        preview_layout = QVBoxLayout()
        
        preview_text = QLabel()
        preview_text.setStyleSheet("font-family: monospace; padding: 10px; border-radius: 3px;")
        preview_text.setMinimumHeight(80)
        
        def update_preview():
            sample_files = [
                ("IMG_1234.jpg", "压缩照片"),
                ("DSC_5678.cr2", "RAW照片"), 
                ("MVI_9012.mp4", "视频文件")
            ]
            
            preview_html = "<b>重命名效果预览：</b><br><br>"
            
            for original, file_type in sample_files:
                if type_prefix_check.isChecked():
                    if file_type == "压缩照片":
                        prefix = img_prefix_edit.text()
                    elif file_type == "RAW照片":
                        prefix = raw_prefix_edit.text()
                    else:
                        prefix = video_prefix_edit.text()
                else:
                    prefix = unified_prefix_edit.text()
                
                time_format = format_combo.currentText()
                suffix = suffix_edit.text()
                ext = "." + original.split(".")[-1]
                
                if time_format == "YYYYMMDD_HHMMSS":
                    time_str = "20240115_143052"
                elif time_format == "YYYY-MM-DD_HH-MM-SS":
                    time_str = "2024-01-15_14-30-52"
                elif time_format == "YYYYMMDD":
                    time_str = "20240115"
                else:
                    time_str = "2024年01月15日"

                if hash_enable_check.isChecked():
                    hash_algorithm = hash_algorithm_combo.currentText()
                    hash_position = hash_position_combo.currentText()
                    hash_length = int(hash_length_combo.currentText())
                    sample_digests = {
                        "SHA-256":  "7f83b1657ff1fc53b92dc18148a1d65dfa13501430b73c7f8f2a1f5c5c6d5c9a",
                        "MD5":      "5d41402abc4b2a76b9719d911017c592",
                        "SHA-1":    "2aae6c35c94fcfb415dbe95f408b9ce91ee846ed",
                        "SHA-512":  "3615f80c9d293ed7402687f94b22c1b7c0d5f4f6d6b0d3255bfef95601890afd80709",
                        "SHA3-256": "36f028580bb02cc8272a9a020f4200e346e276ae664e45ee80745574e2f5ab80",
                        "BLAKE2b":  "a8add4bdddfd93e4877d2746e62817b16c7f0e4c8a7c9d3174b11a2f1c6e9f44",
                        "BLAKE3":   "b3d4f8e2c1a09d7f5e6b3c2a1d8f4e7c9b0a2d5f8e1c4b7a3d6f9e2c5b8a1d4",
                    }
                    digest = sample_digests.get(hash_algorithm, sample_digests["SHA-256"])
                    hash_fragment = digest[:hash_length] if hash_position == "前N位" else digest[-hash_length:]
                    time_str = f"{time_str}_{hash_fragment}"

                new_name = f"{prefix}{time_str}{suffix}{ext}"
                preview_html += f"{file_type}：{original} → <b>{new_name}</b><br>"
                
            preview_text.setText(preview_html)
        
        # 绑定预览更新
        format_combo.currentTextChanged.connect(update_preview)
        type_prefix_check.stateChanged.connect(update_preview)
        img_prefix_edit.textChanged.connect(update_preview)
        raw_prefix_edit.textChanged.connect(update_preview)
        video_prefix_edit.textChanged.connect(update_preview)
        unified_prefix_edit.textChanged.connect(update_preview)
        suffix_edit.textChanged.connect(update_preview)
        hash_enable_check.toggled.connect(update_preview)
        hash_algorithm_combo.currentTextChanged.connect(update_preview)
        hash_position_combo.currentTextChanged.connect(update_preview)
        hash_length_combo.currentTextChanged.connect(update_preview)
        
        update_preview()  # 初始化预览
        
        preview_layout.addWidget(preview_text)
        preview_group.setLayout(preview_layout)
        layout.addWidget(preview_group)
        
        # 按钮
        button_layout = QHBoxLayout()
        
        ok_btn = QPushButton("确定")
        ok_btn.clicked.connect(lambda: self._apply_rename_settings(
            dialog, format_combo, type_prefix_check, img_prefix_edit, 
            raw_prefix_edit, video_prefix_edit, unified_prefix_edit, 
            suffix_edit, numbering_radio_group, digit_spin, start_spin,
            hash_algorithm_combo, hash_position_combo, hash_length_combo,
            hash_enable_check
        ))
        button_layout.addWidget(ok_btn)
        
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(dialog.reject)
        button_layout.addWidget(cancel_btn)
        
        layout.addLayout(button_layout)
        dialog.exec()
        
    def _apply_rename_settings(self, dialog, format_combo, type_prefix_check, 
                              img_prefix_edit, raw_prefix_edit, video_prefix_edit,
                              unified_prefix_edit, suffix_edit, numbering_radio_group,
                              digit_spin, start_spin, hash_algorithm_combo,
                              hash_position_combo, hash_length_combo,
                              hash_enable_check):
        """应用重命名设置"""
        # 保存设置
        self.format_combo.setCurrentText(format_combo.currentText())
        self.use_type_prefix = type_prefix_check.isChecked()
        self.img_prefix = img_prefix_edit.text()
        self.raw_prefix = raw_prefix_edit.text()
        self.video_prefix = video_prefix_edit.text()
        self.prefix_edit.setText(unified_prefix_edit.text())
        self.suffix_edit.setText(suffix_edit.text())
        self.rename_numbering = numbering_radio_group.checkedId()
        self.rename_digits = digit_spin.value()
        self.rename_start = start_spin.value()
        self.rename_append_hash = hash_enable_check.isChecked()
        self.rename_hash_algorithm = hash_algorithm_combo.currentText()
        self.rename_hash_position = hash_position_combo.currentText()
        self.rename_hash_length = int(hash_length_combo.currentText())
        
        dialog.accept()

    def show_folder_rename_settings(self):
        """显示文件夹重命名设置"""
        dialog = QDialog(self)
        dialog.setWindowTitle("文件夹重命名设置")
        dialog.setMinimumWidth(700)
        dialog.setMinimumHeight(600)
        
        layout = QVBoxLayout(dialog)
        
        # 滚动区域（内容可能很长）
        scroll_area = QScrollArea()
        scroll_widget = QWidget()
        scroll_layout = QVBoxLayout(scroll_widget)
        
        # 基础文件夹命名
        basic_group = QGroupBox("基础文件夹命名")
        basic_layout = QGridLayout()
        basic_layout.setSpacing(10)
        
        basic_layout.addWidget(QLabel("照片文件夹名称："), 0, 0)
        photo_folder_edit = QLineEdit()
        photo_folder_edit.setText(getattr(self, 'photo_folder_name', '照片'))
        photo_folder_edit.setPlaceholderText("如：照片、Pictures、Photos")
        basic_layout.addWidget(photo_folder_edit, 0, 1)
        
        basic_layout.addWidget(QLabel("视频文件夹名称："), 1, 0)
        video_folder_edit = QLineEdit()
        video_folder_edit.setText(getattr(self, 'video_folder_name_2', '视频'))
        video_folder_edit.setPlaceholderText("如：视频、Videos、Movies")
        basic_layout.addWidget(video_folder_edit, 1, 1)
        
        basic_group.setLayout(basic_layout)
        scroll_layout.addWidget(basic_group)
        
        # 格式分类文件夹命名
        format_group = QGroupBox("格式分类文件夹命名")
        format_layout = QGridLayout()
        format_layout.setSpacing(10)
        
        format_layout.addWidget(QLabel("RAW文件夹名称："), 0, 0)
        raw_folder_edit = QLineEdit()
        raw_folder_edit.setText(self.raw_folder_name_edit.text())
        raw_folder_edit.setPlaceholderText("如：RAW、原片、NEG")
        format_layout.addWidget(raw_folder_edit, 0, 1)
        
        format_layout.addWidget(QLabel("压缩照片文件夹名称："), 1, 0)
        compressed_folder_edit = QLineEdit()
        compressed_folder_edit.setText(self.compressed_folder_name_edit.text())
        compressed_folder_edit.setPlaceholderText("如：IMG、JPG、照片")
        format_layout.addWidget(compressed_folder_edit, 1, 1)
        
        format_layout.addWidget(QLabel("视频格式文件夹名称："), 2, 0)
        video_format_folder_edit = QLineEdit()
        video_format_folder_edit.setText(self.video_folder_name_edit.text())
        video_format_folder_edit.setPlaceholderText("如：VID、MOV、视频")
        format_layout.addWidget(video_format_folder_edit, 2, 1)
        
        format_group.setLayout(format_layout)
        scroll_layout.addWidget(format_group)
        
        # 通用前缀后缀设置
        prefix_suffix_group = QGroupBox("通用前缀后缀设置")
        prefix_suffix_layout = QGridLayout()
        prefix_suffix_layout.setSpacing(10)
        
        prefix_suffix_layout.addWidget(QLabel("文件夹前缀："), 0, 0)
        folder_prefix_edit = QLineEdit()
        folder_prefix_edit.setText(getattr(self, 'folder_prefix', ''))
        folder_prefix_edit.setPlaceholderText("如：[私人]、★、备份_")
        prefix_suffix_layout.addWidget(folder_prefix_edit, 0, 1)
        
        prefix_suffix_layout.addWidget(QLabel("文件夹后缀："), 1, 0)
        folder_suffix_edit = QLineEdit()
        folder_suffix_edit.setText(getattr(self, 'folder_suffix', ''))
        folder_suffix_edit.setPlaceholderText("如：_已整理、★、_bak")
        prefix_suffix_layout.addWidget(folder_suffix_edit, 1, 1)
        
        prefix_suffix_info = QLabel("前缀后缀将应用于所有层级的文件夹名称")
        prefix_suffix_info.setStyleSheet("color: #666; font-size: 11px; font-style: italic;")
        prefix_suffix_layout.addWidget(prefix_suffix_info, 2, 0, 1, 2)
        
        prefix_suffix_group.setLayout(prefix_suffix_layout)
        scroll_layout.addWidget(prefix_suffix_group)
        
        # 年份文件夹格式
        year_group = QGroupBox("年份文件夹格式")
        year_layout = QVBoxLayout()
        
        year_radio_group = QButtonGroup()
        
        year_formats = [
            ("2024", "纯数字年份"),
            ("2024年", "年份+中文"),
            ("Year_2024", "英文前缀+年份"),
            ("自定义格式", "自定义格式")
        ]
        
        current_year_format = getattr(self, 'year_folder_format', 0)
        
        for i, (example, desc) in enumerate(year_formats):
            radio = QRadioButton(f"{example}  ({desc})")
            radio.setChecked(current_year_format == i)
            year_radio_group.addButton(radio, i)
            year_layout.addWidget(radio)
        
        # 自定义年份格式
        year_custom_layout = QHBoxLayout()
        year_custom_layout.addWidget(QLabel("自定义格式："))
        year_custom_edit = QLineEdit()
        year_custom_edit.setText(getattr(self, 'year_folder_custom', '{year}'))
        year_custom_edit.setPlaceholderText("使用 {year} 代表年份，如：Year_{year}")
        year_custom_edit.setEnabled(current_year_format == 3)
        year_custom_layout.addWidget(year_custom_edit)
        year_layout.addLayout(year_custom_layout)
        
        # 绑定年份格式切换
        year_radio_group.idClicked.connect(lambda id: year_custom_edit.setEnabled(id == 3))
        
        year_group.setLayout(year_layout)
        scroll_layout.addWidget(year_group)
        
        # 月份文件夹格式
        month_group = QGroupBox("月份文件夹格式")
        month_layout = QVBoxLayout()
        
        month_radio_group = QButtonGroup()
        
        month_formats = [
            ("01月", "数字+中文"),
            ("01", "纯数字"),
            ("Month_01", "英文前缀+数字"),
            ("一月", "中文月份"),
            ("January", "英文月份"),
            ("自定义格式", "自定义格式")
        ]
        
        current_month_format = getattr(self, 'month_folder_format', 0)
        
        for i, (example, desc) in enumerate(month_formats):
            radio = QRadioButton(f"{example}  ({desc})")
            radio.setChecked(current_month_format == i)
            month_radio_group.addButton(radio, i)
            month_layout.addWidget(radio)
        
        # 自定义月份格式
        month_custom_layout = QHBoxLayout()
        month_custom_layout.addWidget(QLabel("自定义格式："))
        month_custom_edit = QLineEdit()
        month_custom_edit.setText(getattr(self, 'month_folder_custom', '{month}月'))
        month_custom_edit.setPlaceholderText("使用 {month} 代表月份，如：Month_{month}")
        month_custom_edit.setEnabled(current_month_format == 5)
        month_custom_layout.addWidget(month_custom_edit)
        month_layout.addLayout(month_custom_layout)
        
        # 绑定月份格式切换
        month_radio_group.idClicked.connect(lambda id: month_custom_edit.setEnabled(id == 5))
        
        month_group.setLayout(month_layout)
        scroll_layout.addWidget(month_group)
        
        # 年月组合格式
        year_month_group = QGroupBox("年月组合格式")
        year_month_layout = QVBoxLayout()
        
        year_month_radio_group = QButtonGroup()
        
        year_month_formats = [
            ("202401", "YYYYMM"),
            ("2024_01", "YYYY_MM"),
            ("2024-01", "YYYY-MM"),
            ("2024年01月", "中文年月"),
            ("自定义格式", "自定义格式")
        ]
        
        current_year_month_format = getattr(self, 'year_month_format', 0)
        
        for i, (example, desc) in enumerate(year_month_formats):
            radio = QRadioButton(f"{example}  ({desc})")
            radio.setChecked(current_year_month_format == i)
            year_month_radio_group.addButton(radio, i)
            year_month_layout.addWidget(radio)
        
        # 自定义年月格式
        year_month_custom_layout = QHBoxLayout()
        year_month_custom_layout.addWidget(QLabel("自定义格式："))
        year_month_custom_edit = QLineEdit()
        year_month_custom_edit.setText(getattr(self, 'year_month_custom', '{year}{month}'))
        year_month_custom_edit.setPlaceholderText("使用 {year} 和 {month} 代表年月，如：{year}年{month}月")
        year_month_custom_edit.setEnabled(current_year_month_format == 4)
        year_month_custom_layout.addWidget(year_month_custom_edit)
        year_month_layout.addLayout(year_month_custom_layout)
        
        # 绑定年月格式切换
        year_month_radio_group.idClicked.connect(lambda id: year_month_custom_edit.setEnabled(id == 4))
        
        year_month_group.setLayout(year_month_layout)
        scroll_layout.addWidget(year_month_group)
        
        # 分隔符设置
        separator_group = QGroupBox("文件夹分隔符")
        separator_layout = QVBoxLayout()
        
        separator_radio_group = QButtonGroup()
        
        separator_formats = [
            ("_", "下划线"),
            ("-", "短横线"),
            (" ", "空格"),
            ("", "无分隔符"),
            ("自定义", "自定义分隔符")
        ]
        
        current_separator_format = getattr(self, 'folder_separator', 0)
        
        for i, (example, desc) in enumerate(separator_formats):
            radio = QRadioButton(f"'{example}'  ({desc})")
            radio.setChecked(current_separator_format == i)
            separator_radio_group.addButton(radio, i)
            separator_layout.addWidget(radio)
        
        # 自定义分隔符
        separator_custom_layout = QHBoxLayout()
        separator_custom_layout.addWidget(QLabel("自定义分隔符："))
        separator_custom_edit = QLineEdit()
        separator_custom_edit.setText(getattr(self, 'folder_separator_custom', '_'))
        separator_custom_edit.setPlaceholderText("如：_、-、.、|")
        separator_custom_edit.setMaximumWidth(100)
        separator_custom_edit.setEnabled(current_separator_format == 4)
        separator_custom_layout.addWidget(separator_custom_edit)
        separator_custom_layout.addStretch()
        separator_layout.addLayout(separator_custom_layout)
        
        # 绑定分隔符格式切换
        separator_radio_group.idClicked.connect(lambda id: separator_custom_edit.setEnabled(id == 4))
        
        separator_group.setLayout(separator_layout)
        scroll_layout.addWidget(separator_group)
        
        # 预览区域
        preview_group = QGroupBox("文件夹命名预览")
        preview_layout = QVBoxLayout()
        preview_layout.setSpacing(4)
        preview_layout.setContentsMargins(6, 6, 6, 6)
        
        preview_text = QLabel()
        preview_text.setStyleSheet("font-family: monospace; padding: 15px; border-radius: 3px;")
        preview_text.setMinimumHeight(150)
        
        def update_folder_preview():
            preview_text.setText(
                self._generate_preview_text(
                    overrides={
                        "raw_folder_name": raw_folder_edit.text() or "RAW",
                        "compressed_folder_name": compressed_folder_edit.text() or "IMG",
                        "video_folder_name": video_format_folder_edit.text() or "VID",
                        "photo_folder_name": photo_folder_edit.text() or "照片",
                        "video_folder_name_2": video_folder_edit.text() or "视频",
                        "folder_prefix": folder_prefix_edit.text(),
                        "folder_suffix": folder_suffix_edit.text(),
                        "year_folder_format": year_radio_group.checkedId(),
                        "month_folder_format": month_radio_group.checkedId(),
                        "year_month_format": year_month_radio_group.checkedId(),
                        "folder_separator": separator_radio_group.checkedId(),
                        "year_folder_custom": year_custom_edit.text(),
                        "month_folder_custom": month_custom_edit.text(),
                        "year_month_custom": year_month_custom_edit.text(),
                        "folder_separator_custom": separator_custom_edit.text(),
                        "folder_rename": True,
                    }
                )
            )
        
        # 绑定预览更新
        for widget in [folder_prefix_edit, folder_suffix_edit, raw_folder_edit, 
                      compressed_folder_edit, video_format_folder_edit]:
            widget.textChanged.connect(update_folder_preview)

        for group in [year_radio_group, month_radio_group, year_month_radio_group, separator_radio_group]:
            group.idClicked.connect(lambda _id: update_folder_preview())

        for widget in [year_custom_edit, month_custom_edit, year_month_custom_edit, separator_custom_edit, photo_folder_edit, video_folder_edit]:
            widget.textChanged.connect(update_folder_preview)
        
        update_folder_preview()  # 初始化预览
        
        preview_layout.addWidget(preview_text)
        preview_group.setLayout(preview_layout)
        scroll_layout.addWidget(preview_group)
        
        # 设置滚动区域
        scroll_widget.setLayout(scroll_layout)
        scroll_area.setWidget(scroll_widget)
        scroll_area.setWidgetResizable(True)
        layout.addWidget(scroll_area)
        
        # 按钮
        button_layout = QHBoxLayout()
        
        ok_btn = QPushButton("确定")
        ok_btn.clicked.connect(lambda: self._apply_folder_rename_settings(
            dialog, photo_folder_edit, video_folder_edit, raw_folder_edit,
            compressed_folder_edit, video_format_folder_edit, folder_prefix_edit,
            folder_suffix_edit, year_radio_group, month_radio_group,
            year_month_radio_group, separator_radio_group, year_custom_edit,
            month_custom_edit, year_month_custom_edit, separator_custom_edit
        ))
        button_layout.addWidget(ok_btn)
        
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(dialog.reject)
        button_layout.addWidget(cancel_btn)
        
        layout.addLayout(button_layout)
        dialog.exec()
        
    def _apply_folder_rename_settings(self, dialog, photo_folder_edit, video_folder_edit,
                                     raw_folder_edit, compressed_folder_edit, 
                                     video_format_folder_edit, folder_prefix_edit,
                                     folder_suffix_edit, year_radio_group, month_radio_group,
                                     year_month_radio_group, separator_radio_group,
                                     year_custom_edit, month_custom_edit, year_month_custom_edit,
                                     separator_custom_edit):
        """应用文件夹重命名设置"""
        # 保存基础设置
        self.photo_folder_name = photo_folder_edit.text()
        self.video_folder_name_2 = video_folder_edit.text()
        self.raw_folder_name_edit.setText(raw_folder_edit.text())
        self.compressed_folder_name_edit.setText(compressed_folder_edit.text())
        self.video_folder_name_edit.setText(video_format_folder_edit.text())
        
        # 保存前缀后缀
        self.folder_prefix = folder_prefix_edit.text()
        self.folder_suffix = folder_suffix_edit.text()
        
        # 保存格式设置
        self.year_folder_format = year_radio_group.checkedId()
        self.month_folder_format = month_radio_group.checkedId()
        self.year_month_format = year_month_radio_group.checkedId()
        self.folder_separator = separator_radio_group.checkedId()
        
        # 保存自定义格式
        self.year_folder_custom = year_custom_edit.text()
        self.month_folder_custom = month_custom_edit.text()
        self.year_month_custom = year_month_custom_edit.text()
        self.folder_separator_custom = separator_custom_edit.text()
        
        # 更新预览
        self.update_naming_preview()
        
        dialog.accept()

    def _build_preview_config(self, classify_index=None, overrides=None):
        """构建用于预览的最小处理配置。"""
        overrides = overrides or {}

        raw_formats_text = overrides.get(
            'raw_formats_text',
            self.raw_formats_edit.text() if self.raw_formats_edit else ""
        )
        compressed_formats_text = overrides.get(
            'compressed_formats_text',
            self.compressed_formats_edit.text() if self.compressed_formats_edit else ""
        )

        return {
            "target_path": overrides.get("target_path", "/目标文件夹"),
            "classify_by": self.classify_combo.currentIndex() if classify_index is None else classify_index,
            "raw_formats": raw_formats_text.strip().split() if raw_formats_text.strip() else [],
            "compressed_formats": compressed_formats_text.strip().split() if compressed_formats_text.strip() else [],
            "raw_folder_name": overrides.get(
                "raw_folder_name",
                self.raw_folder_name_edit.text() if self.raw_folder_name_edit else "RAW"
            ) or "RAW",
            "compressed_folder_name": overrides.get(
                "compressed_folder_name",
                self.compressed_folder_name_edit.text() if self.compressed_folder_name_edit else "IMG"
            ) or "IMG",
            "video_folder_name": overrides.get(
                "video_folder_name",
                self.video_folder_name_edit.text() if self.video_folder_name_edit else "VID"
            ) or "VID",
            "folder_rename": overrides.get("folder_rename", self.folder_rename_check.isChecked()),
            "photo_folder_name": overrides.get("photo_folder_name", getattr(self, 'photo_folder_name', '照片')),
            "video_folder_name_2": overrides.get("video_folder_name_2", getattr(self, 'video_folder_name_2', '视频')),
            "year_folder_format": overrides.get("year_folder_format", getattr(self, 'year_folder_format', 0)),
            "month_folder_format": overrides.get("month_folder_format", getattr(self, 'month_folder_format', 0)),
            "year_month_format": overrides.get("year_month_format", getattr(self, 'year_month_format', 0)),
            "folder_separator": overrides.get("folder_separator", getattr(self, 'folder_separator', 0)),
            "year_folder_custom": overrides.get("year_folder_custom", getattr(self, 'year_folder_custom', '')),
            "month_folder_custom": overrides.get("month_folder_custom", getattr(self, 'month_folder_custom', '')),
            "year_month_custom": overrides.get("year_month_custom", getattr(self, 'year_month_custom', '')),
            "folder_separator_custom": overrides.get("folder_separator_custom", getattr(self, 'folder_separator_custom', '')),
            "folder_prefix": overrides.get("folder_prefix", getattr(self, 'folder_prefix', '')),
            "folder_suffix": overrides.get("folder_suffix", getattr(self, 'folder_suffix', '')),
        }

    def _build_preview_samples(self, classify_index):
        """根据分类方式构造示例文件。"""
        def sample(ext, file_type, year, month, day=1):
            return {
                "ext": ext,
                "type": file_type,
                "taken_time": datetime(year, month, day, 12, 0, 0),
                "has_capture_metadata": True,
            }

        if classify_index == 0:
            return [sample(".jpg", "image", 2023, 1), sample(".mp4", "video", 2024, 3)]
        if classify_index == 1:
            return [sample(".jpg", "image", 2023, 1), sample(".jpg", "image", 2023, 2), sample(".jpg", "image", 2024, 3)]
        if classify_index == 2:
            return [sample(".jpg", "image", 2023, 1), sample(".jpg", "image", 2024, 3)]
        if classify_index == 3:
            return [sample(".jpg", "image", 2023, 1), sample(".mp4", "video", 2023, 2)]
        if classify_index == 4:
            return []
        if classify_index == 5:
            return [sample(".jpg", "image", 2023, 1), sample(".jpg", "image", 2023, 2), sample(".jpg", "image", 2024, 3)]
        if classify_index == 6:
            return [sample(".jpg", "image", 2023, 1), sample(".jpg", "image", 2023, 2), sample(".jpg", "image", 2024, 3)]
        if classify_index == 7:
            return [sample(".cr3", "image", 2023, 1), sample(".jpg", "image", 2023, 1), sample(".mp4", "video", 2023, 2)]
        if classify_index == 8:
            return [sample(".cr3", "image", 2023, 1), sample(".jpg", "image", 2023, 1), sample(".mp4", "video", 2023, 2), sample(".cr2", "image", 2024, 3)]
        if classify_index == 9:
            return [sample(".cr3", "image", 2023, 1), sample(".jpg", "image", 2023, 1), sample(".mp4", "video", 2023, 2), sample(".cr2", "image", 2024, 3)]
        if classify_index == 10:
            return [sample(".jpg", "image", 2023, 1), sample(".dng", "image", 2023, 2), sample(".mp4", "video", 2023, 3), sample(".cr2", "image", 2024, 1)]
        if classify_index == 11:
            return [
                sample(".jpg", "image", 2023, 1),
                {
                    **sample(".jpg", "image", 2024, 3),
                    "has_capture_metadata": False,
                },
            ]
        if classify_index == 12:
            return [
                {
                    **sample(".png", "image", 2023, 1),
                    "has_capture_metadata": False,
                },
                sample(".jpg", "image", 2023, 2),
                sample(".cr3", "image", 2024, 1),
                {
                    **sample(".mp4", "video", 2024, 2),
                    "has_capture_metadata": False,
                },
                sample(".mov", "video", 2024, 3),
            ]
        return []

    def _render_preview_tree(self, target_path, relative_paths):
        """把相对路径列表渲染为树形文本。"""
        if not relative_paths:
            return "📁 目标文件夹\n  （所有文件直接放在目标文件夹）"

        tree = {}
        for relative_path in relative_paths:
            parts = [part for part in relative_path.split(os.sep) if part and part != "."]
            current = tree
            for part in parts:
                current = current.setdefault(part, {})

        lines = ["📁 目标文件夹"]

        def visit(node, depth):
            for name in sorted(node.keys()):
                lines.append(f"{'  ' * depth}📁 {name}")
                visit(node[name], depth + 1)

        visit(tree, 1)
        return "\n".join(lines)

    def _generate_preview_text(self, classify_index=None, overrides=None):
        """根据核心整理逻辑生成预览文本。"""
        classify_index = self.classify_combo.currentIndex() if classify_index is None else classify_index
        config = self._build_preview_config(classify_index=classify_index, overrides=overrides)
        sample_files = self._build_preview_samples(classify_index)

        if not sample_files:
            return "文件夹结构示例：\n\n📁 目标文件夹\n  （所有文件直接放在目标文件夹）"

        relative_paths = []
        for file_info in sample_files:
            target_dir = self.processor.get_target_directory(file_info, config)
            relative_path = os.path.relpath(target_dir, config["target_path"])
            relative_paths.append(relative_path)

        preview_text = "文件夹结构示例：\n\n"
        preview_text += self._render_preview_tree(config["target_path"], relative_paths)

        if config.get("folder_prefix") or config.get("folder_suffix"):
            preview_text += "\n\n💡 前缀后缀设置："
            if config.get("folder_prefix"):
                preview_text += f"\n   前缀：'{config['folder_prefix']}'"
            if config.get("folder_suffix"):
                preview_text += f"\n   后缀：'{config['folder_suffix']}'"

        return preview_text

    def update_naming_preview(self):
        """更新命名预览"""
        self.preview_label.setText(self._generate_preview_text())