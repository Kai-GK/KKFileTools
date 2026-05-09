# -*- coding: utf-8 -*-
"""
主窗口界面
"""
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QPushButton,
    QLabel, QFrame, QHBoxLayout, QGridLayout
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QIcon
from core.env_checker import check_environment
from .photo_video_organizer import PhotoVideoOrganizer
from .dependency_installer_dialog import DependencyInstallerDialog
from .file_statistics import FileStatistics
from .similar_photo_finder import SimilarPhotoFinder
from .empty_folder_cleaner_ui import EmptyFolderCleanerUI
from .batch_renamer_ui import BatchRenamerUI
from .photo_converter_ui import PhotoConverterUI
from .search_generator_ui import SearchGeneratorUI
from .duplicate_finder_ui import DuplicateFinderUI

# 检查imagehash是否可用
try:
    import imagehash
    IMAGEHASH_AVAILABLE = True
except ImportError:
    IMAGEHASH_AVAILABLE = False

# 检查rawpy是否可用
try:
    import rawpy
    RAWPY_AVAILABLE = True
except ImportError:
    RAWPY_AVAILABLE = False

# 检查send2trash是否可用
try:
    import send2trash
    SEND2TRASH_AVAILABLE = True
except ImportError:
    SEND2TRASH_AVAILABLE = False

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        # 存储所有打开的窗口
        self.open_windows = []
        self.missing_required = []
        self.missing_optional = []
        self.dependency_dialog = None
        self.init_ui()
        
    def init_ui(self):
        """初始化界面"""
        self.setWindowTitle("文件整理工具")
        self.setGeometry(100, 100, 850, 600)
        
        # 创建中心部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 主布局
        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(20)
        main_layout.setContentsMargins(30, 30, 30, 30)

        utility_layout = QHBoxLayout()
        utility_layout.addStretch()
        self.dependency_btn = QPushButton()
        self.dependency_btn.setFixedHeight(30)
        self.dependency_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dependency_btn.clicked.connect(self.open_dependency_installer)
        utility_layout.addWidget(self.dependency_btn)
        main_layout.addLayout(utility_layout)
        
        # 标题
        title_label = QLabel("文件整理工具")
        title_font = QFont()
        title_font.setPointSize(24)
        title_font.setBold(True)
        title_label.setFont(title_font)
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(title_label)
        
        # 功能描述
        desc_label = QLabel("请选择您需要的功能（可同时打开多个工具）：")
        desc_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc_label.setStyleSheet("color: palette(window-text); font-size: 14px;")
        main_layout.addWidget(desc_label)
        
        # 功能按钮网格布局（调整为3x3）
        button_grid = QGridLayout()
        button_grid.setSpacing(15)
        
        # 第一行
        # 照片视频整理按钮
        photo_video_btn = self.create_function_button(
            "📷", "照片视频整理", 
            "整理图片和视频文件",
            "#3498db"
        )
        photo_video_btn.clicked.connect(self.open_photo_video_organizer)
        button_grid.addWidget(photo_video_btn, 0, 0)
        
        # 文件统计按钮
        statistics_btn = self.create_function_button(
            "📊", "文件统计",
            "统计文件类型和大小",
            "#e67e22"
        )
        statistics_btn.clicked.connect(self.open_file_statistics)
        button_grid.addWidget(statistics_btn, 0, 1)
        
        # 相似照片查找按钮
        similar_photo_desc = "查找并清理重复照片"
        if not IMAGEHASH_AVAILABLE:
            similar_photo_desc += "\n(需安装imagehash)"
        if not SEND2TRASH_AVAILABLE:
            similar_photo_desc += "\n(回收站需安装send2trash)"
            
        similar_photo_btn = self.create_function_button(
            "🔍", "相似照片查找",
            similar_photo_desc,
            "#9b59b6"
        )
        similar_photo_btn.clicked.connect(self.open_similar_photo_finder)
        button_grid.addWidget(similar_photo_btn, 0, 2)
        
        # 第二行
        # 空文件夹清理按钮
        empty_folder_btn = self.create_function_button(
            "🗑️", "空文件夹清理",
            "清理空文件夹和小文件",
            "#16a085"
        )
        empty_folder_btn.clicked.connect(self.open_empty_folder_cleaner)
        button_grid.addWidget(empty_folder_btn, 1, 0)
        
        # 批量重命名按钮
        rename_btn = self.create_function_button(
            "✏️", "批量重命名",
            "批量修改文件名称",
            "#f39c12"
        )
        rename_btn.clicked.connect(self.open_batch_renamer)
        button_grid.addWidget(rename_btn, 1, 1)
        
        # 照片转码压缩按钮
        converter_desc = "转换格式和压缩照片"
        if not RAWPY_AVAILABLE:
            converter_desc += "\n(RAW需安装rawpy)"
        converter_desc += "\n(HEIC/HEIF完整支持需pillow-heif)"
            
        converter_btn = self.create_function_button(
            "🖼️", "照片转码压缩",
            converter_desc,
            "#e74c3c"
        )
        converter_btn.clicked.connect(self.open_photo_converter)
        button_grid.addWidget(converter_btn, 1, 2)
        
        # 第三行
        # 搜索规则生成器按钮 (整合了正则和Everything)
        search_gen_btn = self.create_function_button(
            "🔍", "搜索生成器",
            "正则 & Everything 语法生成",
            "#2ecc71"
        )
        search_gen_btn.clicked.connect(self.open_search_generator)
        button_grid.addWidget(search_gen_btn, 2, 0)

        # 重复排查按钮
        duplicate_btn = self.create_function_button(
            "🔁", "重复排查",
            "查找重复文件和相同文件",
            "#8e44ad"
        )
        duplicate_btn.clicked.connect(self.open_duplicate_finder)
        button_grid.addWidget(duplicate_btn, 2, 1)
        
        # 添加按钮网格到主布局
        button_container = QWidget()
        button_container.setLayout(button_grid)
        main_layout.addWidget(button_container)
        
        main_layout.addStretch()
        
        # 底部信息
        info_layout = QHBoxLayout()
        
        version_label = QLabel("版本 1.5.0 | 完整功能版")
        version_label.setStyleSheet("color: palette(window-text); font-size: 12px;")
        info_layout.addWidget(version_label)
        
        info_layout.addStretch()
        
        # 添加打开窗口计数
        self.window_count_label = QLabel("当前打开: 0 个窗口")
        self.window_count_label.setStyleSheet("color: palette(window-text); font-size: 12px;")
        info_layout.addWidget(self.window_count_label)
        
        info_widget = QWidget()
        info_widget.setLayout(info_layout)
        main_layout.addWidget(info_widget)
        self.refresh_dependency_button()
        
    def create_function_button(self, icon, title, desc, color, enabled=True):
        """创建功能按钮"""
        button = QPushButton()
        button.setEnabled(enabled)
        
        # 创建按钮内容布局
        layout = QVBoxLayout()
        layout.setSpacing(5)
        
        # 图标
        icon_label = QLabel(icon)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_label.setStyleSheet(
            f"font-size: 36px; color: {color if enabled else 'palette(mid)'};"
        )
        layout.addWidget(icon_label)
        
        # 标题
        title_label = QLabel(title)
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_label.setStyleSheet(
            f"font-size: 16px; font-weight: bold; color: {'palette(button-text)' if enabled else 'palette(mid)'};"
        )
        layout.addWidget(title_label)
        
        # 描述
        desc_label = QLabel(desc)
        desc_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc_label.setWordWrap(True)
        desc_label.setMaximumWidth(180)
        desc_label.setStyleSheet(
            f"font-size: 12px; color: {'palette(button-text)' if enabled else 'palette(mid)'};"
        )
        layout.addWidget(desc_label)
        
        # 设置按钮布局
        button_widget = QWidget()
        button_widget.setLayout(layout)
        button.setLayout(QVBoxLayout())
        button.layout().addWidget(button_widget)
        
        # 设置按钮样式
        button.setFixedSize(200, 150)
        if enabled:
            button.setStyleSheet(f"""
                QPushButton {{
                    border: 2px solid {color};
                    border-radius: 10px;
                    background-color: palette(button);
                    color: palette(button-text);
                }}
                QPushButton:hover {{
                    background-color: {color}20;
                    border: 3px solid {color};
                }}
                QPushButton:pressed {{
                    background-color: {color}30;
                }}
            """)
        else:
            button.setStyleSheet("""
                QPushButton {
                    border: 2px solid palette(mid);
                    border-radius: 10px;
                    background-color: palette(window);
                    color: palette(mid);
                }
            """)
            
        return button

    def refresh_dependency_button(self):
        """刷新依赖按钮状态。"""
        _, self.missing_required, self.missing_optional = check_environment()

        if self.missing_required:
            self.dependency_btn.setText(f"安装依赖（缺核心 {len(self.missing_required)}）")
            self.dependency_btn.setToolTip(
                "当前缺少核心依赖：\n" + "\n".join(self.missing_required) + "\n\n点击打开依赖安装器。"
            )
            self.dependency_btn.setStyleSheet("""
                QPushButton {
                    background-color: #fdecea;
                    color: #c0392b;
                    border: 1px solid #e74c3c;
                    border-radius: 15px;
                    padding: 4px 12px;
                    font-size: 12px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #f9d6d2;
                }
            """)
            return

        if self.missing_optional:
            self.dependency_btn.setText(f"环境与依赖（缺 {len(self.missing_optional)}）")
            self.dependency_btn.setToolTip(
                "当前缺少扩展模块：\n" + "\n".join(self.missing_optional) + "\n\n点击打开依赖安装器。"
            )
            self.dependency_btn.setStyleSheet("""
                QPushButton {
                    background-color: #fef5e7;
                    color: #b9770e;
                    border: 1px solid #f5cba7;
                    border-radius: 15px;
                    padding: 4px 12px;
                    font-size: 12px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #fdebd0;
                }
            """)
            return

        self.dependency_btn.setText("环境与依赖")
        self.dependency_btn.setToolTip("管理依赖安装、补齐扩展功能或开发工具。")
        self.dependency_btn.setStyleSheet("""
            QPushButton {
                background-color: palette(button);
                color: palette(button-text);
                border: 1px solid palette(mid);
                border-radius: 15px;
                padding: 4px 12px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: palette(alternate-base);
            }
        """)
        
    def open_photo_video_organizer(self):
        """打开照片视频整理界面"""
        photo_video_window = PhotoVideoOrganizer()
        photo_video_window.setWindowTitle(f"照片视频整理 #{len([w for w in self.open_windows if isinstance(w, PhotoVideoOrganizer)]) + 1}")
        photo_video_window.show()
        
        # 添加到打开的窗口列表
        self.open_windows.append(photo_video_window)
        self.update_window_count()
        
        # 当窗口关闭时，从列表中移除
        photo_video_window.finished.connect(lambda: self.remove_window(photo_video_window))
        
    def open_file_statistics(self):
        """打开文件统计界面"""
        statistics_window = FileStatistics()
        statistics_window.setWindowTitle(f"文件统计 #{len([w for w in self.open_windows if isinstance(w, FileStatistics)]) + 1}")
        statistics_window.show()
        
        # 添加到打开的窗口列表
        self.open_windows.append(statistics_window)
        self.update_window_count()
        
        # 当窗口关闭时，从列表中移除
        statistics_window.finished.connect(lambda: self.remove_window(statistics_window))
        
    def open_similar_photo_finder(self):
        """打开相似照片查找界面"""
        similar_photo_window = SimilarPhotoFinder()
        similar_photo_window.setWindowTitle(f"相似照片查找 #{len([w for w in self.open_windows if isinstance(w, SimilarPhotoFinder)]) + 1}")
        similar_photo_window.show()
        
        # 添加到打开的窗口列表
        self.open_windows.append(similar_photo_window)
        self.update_window_count()
        
        # 当窗口关闭时，从列表中移除
        similar_photo_window.finished.connect(lambda: self.remove_window(similar_photo_window))
        
    def open_empty_folder_cleaner(self):
        """打开空文件夹清理界面"""
        empty_folder_window = EmptyFolderCleanerUI()
        empty_folder_window.setWindowTitle(f"空文件夹清理 #{len([w for w in self.open_windows if isinstance(w, EmptyFolderCleanerUI)]) + 1}")
        empty_folder_window.show()
        
        # 添加到打开的窗口列表
        self.open_windows.append(empty_folder_window)
        self.update_window_count()
        
        # 当窗口关闭时，从列表中移除
        empty_folder_window.finished.connect(lambda: self.remove_window(empty_folder_window))
        
    def open_batch_renamer(self):
        """打开批量重命名界面"""
        batch_renamer_window = BatchRenamerUI()
        batch_renamer_window.setWindowTitle(f"批量重命名 #{len([w for w in self.open_windows if isinstance(w, BatchRenamerUI)]) + 1}")
        batch_renamer_window.show()
        
        # 添加到打开的窗口列表
        self.open_windows.append(batch_renamer_window)
        self.update_window_count()
        
        # 当窗口关闭时，从列表中移除
        batch_renamer_window.finished.connect(lambda: self.remove_window(batch_renamer_window))
        
    def open_photo_converter(self):
        """打开照片转码压缩界面"""
        photo_converter_window = PhotoConverterUI()
        photo_converter_window.setWindowTitle(f"照片转码压缩 #{len([w for w in self.open_windows if isinstance(w, PhotoConverterUI)]) + 1}")
        photo_converter_window.show()
        
        # 添加到打开的窗口列表
        self.open_windows.append(photo_converter_window)
        self.update_window_count()
        
        # 当窗口关闭时，从列表中移除
        photo_converter_window.finished.connect(lambda: self.remove_window(photo_converter_window))

    def open_search_generator(self):
        """打开搜索规则生成器 (整合版)"""
        search_window = SearchGeneratorUI()
        search_window.setWindowTitle(f"搜索规则生成器 #{len([w for w in self.open_windows if isinstance(w, SearchGeneratorUI)]) + 1}")
        search_window.show()

        self.open_windows.append(search_window)
        self.update_window_count()
        search_window.finished.connect(lambda: self.remove_window(search_window))

    def open_duplicate_finder(self):
        """打开重复文件排查界面"""
        duplicate_window = DuplicateFinderUI()
        duplicate_window.setWindowTitle(f"重复排查 #{len([w for w in self.open_windows if isinstance(w, DuplicateFinderUI)]) + 1}")
        duplicate_window.show()

        self.open_windows.append(duplicate_window)
        self.update_window_count()
        duplicate_window.finished.connect(lambda: self.remove_window(duplicate_window))

    def open_dependency_installer(self):
        """打开依赖安装器。"""
        if self.dependency_dialog is None:
            self.dependency_dialog = DependencyInstallerDialog(self)
            self.dependency_dialog.status_changed.connect(self.refresh_dependency_button)

        self.dependency_dialog.show()
        self.dependency_dialog.raise_()
        self.dependency_dialog.activateWindow()
        self.dependency_dialog.request_status_refresh()
        
    def remove_window(self, window):
        """从打开的窗口列表中移除窗口"""
        if window in self.open_windows:
            self.open_windows.remove(window)
            self.update_window_count()
    
    def update_window_count(self):
        """更新窗口计数显示"""
        count = len(self.open_windows)
        self.window_count_label.setText(f"当前打开: {count} 个窗口")
    
    def closeEvent(self, event):
        """主窗口关闭时，关闭所有子窗口"""
        if self.dependency_dialog is not None and not self.dependency_dialog.close():
            event.ignore()
            return

        # 关闭所有打开的窗口
        for window in list(self.open_windows):
            window.close()
            if window.isVisible():
                event.ignore()
                return
        event.accept() 