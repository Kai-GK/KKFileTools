# -*- coding: utf-8 -*-
"""
文件统计界面
"""
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QFileDialog, QTableWidget, QTableWidgetItem, QTreeWidget,
    QTreeWidgetItem, QStackedWidget, QHeaderView, QProgressBar,
    QSplitter, QGroupBox, QAbstractItemView, QMenu, QApplication,
    QMessageBox, QInputDialog, QLineEdit, QComboBox
)
from PyQt6.QtCore import Qt, pyqtSignal, QThread, QTimer
from PyQt6.QtGui import QFont, QIcon, QAction
from core.file_statistics_processor import FileStatisticsProcessor
import os
import shutil
from datetime import datetime
from pathlib import Path
import subprocess
import platform
from utils.platform_utils import (
    get_cluster_size,
    get_creation_time_display_label,
    get_file_creation_time,
    get_file_clipboard_paths,
    open_file as system_open_file,
    open_file_location as system_open_file_location,
    set_file_clipboard,
    show_file_properties as system_show_file_properties,
)
from utils.file_operations import TRASH_SUPPORT_AVAILABLE, make_unique_path, send_path_to_trash

class NumericTableWidgetItem(QTableWidgetItem):
    """支持数值排序的表格项"""
    def __lt__(self, other):
        if isinstance(other, NumericTableWidgetItem):
            # 使用存储的数值进行比较
            return self.data(Qt.ItemDataRole.UserRole) < other.data(Qt.ItemDataRole.UserRole)
        return super().__lt__(other)

class ScanThread(QThread):
    """扫描线程"""
    progress = pyqtSignal(int)
    message = pyqtSignal(str)
    result_ready = pyqtSignal(dict)
    
    def __init__(self, processor, path):
        super().__init__()
        self.processor = processor
        self.path = path
        
    def run(self):
        """运行扫描"""
        result = self.processor.scan_directory(
            self.path,
            progress_callback=self.progress.emit,
            message_callback=self.message.emit
        )
        self.result_ready.emit(result)

class FolderSizeThread(QThread):
    """文件夹大小计算线程"""
    size_calculated = pyqtSignal(str, dict)  # 路径, {size, disk_usage, files, folders}
    
    def __init__(self, path):
        super().__init__()
        self.path = path
        self.should_stop = False
        
    def run(self):
        """计算文件夹大小"""
        try:
            total_size = 0
            disk_usage = 0
            file_count = 0
            folder_count = 0
            cluster_size = get_cluster_size(self.path)
            
            for root, dirs, files in os.walk(self.path):
                if self.should_stop:
                    break
                    
                folder_count += len(dirs)
                for file in files:
                    if self.should_stop:
                        break
                    try:
                        file_path = os.path.join(root, file)
                        size = os.path.getsize(file_path)
                        total_size += size
                        
                        # 计算实际占用空间
                        clusters = (size + cluster_size - 1) // cluster_size
                        disk_usage += clusters * cluster_size
                        
                        file_count += 1
                    except:
                        pass
                        
            result = {
                'size': total_size,
                'disk_usage': disk_usage,
                'files': file_count,
                'folders': folder_count
            }
            self.size_calculated.emit(self.path, result)
        except:
            pass
            
    def stop(self):
        self.should_stop = True

class FileStatistics(QMainWindow):
    finished = pyqtSignal()
    
    def __init__(self):
        super().__init__()
        self.processor = FileStatisticsProcessor()
        self.current_path = ""
        self.file_data = {}
        self.current_file_list_ext = None
        self.current_sort_column = 0
        self.current_sort_order = Qt.SortOrder.AscendingOrder
        self.current_folder_sort_column = 2
        self.current_folder_sort_order = Qt.SortOrder.DescendingOrder
        self.size_threads = {}  # 存储计算线程
        self.clipboard_files = []  # 剪贴板文件列表
        self.clipboard_operation = None  # 剪贴板操作类型 ('copy' 或 'cut')
        self.current_folder_path = ""
        self.folder_size_cache = {}  # 文件夹大小缓存 {path: {size, disk_usage, files, folders, timestamp}}
        self.cache_max_age = 300  # 缓存有效期（秒），5分钟
        self.folder_table_generation = 0
        self.init_ui()
        QApplication.clipboard().dataChanged.connect(self.update_paste_availability)
        
        # 启动缓存清理定时器（每分钟清理一次过期缓存）
        self.cache_cleanup_timer = QTimer(self)
        self.cache_cleanup_timer.timeout.connect(self._cleanup_expired_cache)
        self.cache_cleanup_timer.start(60000)  # 60秒
        
    def init_ui(self):
        """初始化界面"""
        self.setWindowTitle("文件统计")
        self.setGeometry(100, 100, 1200, 800)
        
        # 创建中心部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 主布局
        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(15)
        main_layout.setContentsMargins(20, 20, 20, 20)
        
        # 顶部工具栏
        toolbar_layout = QHBoxLayout()
        
        # 标题
        title_label = QLabel("📊 文件统计")
        title_font = QFont()
        title_font.setPointSize(18)
        title_font.setBold(True)
        title_label.setFont(title_font)
        toolbar_layout.addWidget(title_label)
        
        toolbar_layout.addStretch()
        
        # 模式切换按钮
        self.mode_btn = QPushButton("切换到文件夹视图")
        self.mode_btn.clicked.connect(self.toggle_mode)
        toolbar_layout.addWidget(self.mode_btn)
        
        # 目录选择
        path_display_style = """
            padding: 5px 10px;
            background-color: palette(base);
            color: palette(text);
            border: 1px solid palette(mid);
            border-radius: 3px;
        """
        self.path_label = QLabel("未选择目录")
        self.path_label.setStyleSheet(path_display_style)
        toolbar_layout.addWidget(self.path_label)
        
        self.select_btn = QPushButton("选择目录")
        self.select_btn.clicked.connect(self.select_directory)
        toolbar_layout.addWidget(self.select_btn)
        
        self.scan_btn = QPushButton("开始扫描")
        self.scan_btn.setEnabled(False)
        self.scan_btn.setStyleSheet("""
            QPushButton:enabled {
                background-color: #3498db;
                color: white;
                font-weight: bold;
                padding: 5px 15px;
                border-radius: 3px;
            }
            QPushButton:disabled {
                background-color: #95a5a6;
                color: white;
                padding: 5px 15px;
                border-radius: 3px;
            }
        """)
        self.scan_btn.clicked.connect(self.start_scan)
        toolbar_layout.addWidget(self.scan_btn)
        
        main_layout.addLayout(toolbar_layout)
        
        # 进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        main_layout.addWidget(self.progress_bar)
        
        # 状态标签
        self.status_label = QLabel("请选择目录")
        main_layout.addWidget(self.status_label)
        
        # 创建堆叠窗口（用于切换不同视图）
        self.stacked_widget = QStackedWidget()
        main_layout.addWidget(self.stacked_widget)
        
        # 文件类型统计视图（原有功能）
        self.type_view_widget = self.create_type_view_widget()
        self.stacked_widget.addWidget(self.type_view_widget)
        
        # 文件夹浏览视图（新功能）
        self.folder_view_widget = self.create_folder_view_widget()
        self.stacked_widget.addWidget(self.folder_view_widget)
        
        # 文件列表视图
        self.file_list_widget = self.create_file_list_widget()
        self.stacked_widget.addWidget(self.file_list_widget)
        
        # 底部按钮
        bottom_layout = QHBoxLayout()
        
        self.back_menu_btn = QPushButton("返回主菜单")
        self.back_menu_btn.clicked.connect(self.close)
        bottom_layout.addWidget(self.back_menu_btn)
        
        bottom_layout.addStretch()
        
        self.back_btn = QPushButton("返回")
        self.back_btn.setVisible(False)
        self.back_btn.clicked.connect(self.go_back)
        bottom_layout.addWidget(self.back_btn)
        
        main_layout.addLayout(bottom_layout)
        
    def create_type_view_widget(self):
        """创建文件类型视图（包含原有的统计和文件列表）"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        # 创建堆叠窗口
        self.type_stacked = QStackedWidget()
        layout.addWidget(self.type_stacked)
        
        # 统计视图
        self.statistics_widget = self.create_statistics_widget()
        self.type_stacked.addWidget(self.statistics_widget)
        
        # 这里不再需要文件列表视图，因为它在主stacked_widget中
        
        return widget
        
    def create_folder_view_widget(self):
        """创建文件夹浏览视图"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        # 路径导航栏（横向布局）
        nav_layout = QHBoxLayout()
        
        # 返回上层按钮
        self.back_folder_btn = QPushButton("⬆️ 返回上层")
        self.back_folder_btn.setMaximumWidth(120)
        self.back_folder_btn.setStyleSheet("""
            QPushButton {
                padding: 5px 10px;
                border-radius: 3px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: rgba(100, 100, 100, 0.2);
            }
        """)
        self.back_folder_btn.clicked.connect(self.go_to_parent_folder)
        nav_layout.addWidget(self.back_folder_btn)
        
        # 当前路径标签（去掉白色背景，使用透明背景）
        self.current_path_label = QLabel()
        self.current_path_label.setStyleSheet("font-size: 14px; padding: 5px; font-weight: bold;")
        nav_layout.addWidget(self.current_path_label, 1)  # 占据剩余空间
        
        # 刷新按钮
        self.refresh_folder_btn = QPushButton("🔄 刷新")
        self.refresh_folder_btn.setMaximumWidth(80)
        self.refresh_folder_btn.setStyleSheet("""
            QPushButton {
                padding: 5px 10px;
                border-radius: 3px;
            }
            QPushButton:hover {
                background-color: rgba(100, 100, 100, 0.2);
            }
        """)
        self.refresh_folder_btn.clicked.connect(self.refresh_current_folder)
        nav_layout.addWidget(self.refresh_folder_btn)

        self.new_folder_btn = QPushButton("📁 新建文件夹")
        self.new_folder_btn.setMaximumWidth(120)
        self.new_folder_btn.clicked.connect(self.create_new_folder)
        nav_layout.addWidget(self.new_folder_btn)

        self.paste_btn = QPushButton("📋 粘贴")
        self.paste_btn.setMaximumWidth(90)
        self.paste_btn.clicked.connect(self.paste_clipboard_items)
        nav_layout.addWidget(self.paste_btn)

        nav_layout.addWidget(QLabel("冲突处理："))
        self.paste_conflict_combo = QComboBox()
        self.paste_conflict_combo.setMaximumWidth(140)
        self.paste_conflict_combo.addItem("自动重命名", "rename")
        self.paste_conflict_combo.addItem("跳过同名项", "skip")
        self.paste_conflict_combo.setToolTip("粘贴时如果目标已存在：自动重命名更安全，跳过则保留现有项目不变")
        nav_layout.addWidget(self.paste_conflict_combo)
        
        layout.addLayout(nav_layout)

        filter_layout = QHBoxLayout()
        filter_layout.addWidget(QLabel("名称过滤："))
        self.folder_filter_edit = QLineEdit()
        self.folder_filter_edit.setPlaceholderText("输入关键字过滤当前目录中的文件和文件夹")
        self.folder_filter_edit.textChanged.connect(self.apply_folder_filter)
        filter_layout.addWidget(self.folder_filter_edit)

        self.clear_filter_btn = QPushButton("清空过滤")
        self.clear_filter_btn.setMaximumWidth(90)
        self.clear_filter_btn.clicked.connect(self.folder_filter_edit.clear)
        filter_layout.addWidget(self.clear_filter_btn)

        filter_layout.addStretch()
        self.folder_filter_count_label = QLabel("当前目录项目：0 项")
        self.folder_filter_count_label.setStyleSheet("color: #7f8c8d;")
        filter_layout.addWidget(self.folder_filter_count_label)
        layout.addLayout(filter_layout)
        
        # 文件夹表格
        self.folder_table = QTableWidget()
        self.folder_table.setColumnCount(7)
        self.folder_table.setHorizontalHeaderLabels(["名称", "类型", "大小", "占用空间", "包含", "文件数", "修改时间"])
        
        # 设置表格属性
        header = self.folder_table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.Interactive)
        header.setSortIndicatorShown(True)
        header.setSortIndicator(self.current_folder_sort_column, self.current_folder_sort_order)
        header.sortIndicatorChanged.connect(self.on_folder_sort_changed)
        
        # 设置列宽
        self.folder_table.setColumnWidth(1, 80)
        self.folder_table.setColumnWidth(2, 100)
        self.folder_table.setColumnWidth(3, 100)
        self.folder_table.setColumnWidth(4, 120)
        self.folder_table.setColumnWidth(5, 80)
        self.folder_table.setColumnWidth(6, 130)
        
        # 先禁用排序，等所有数据加载完再启用
        self.folder_table.setSortingEnabled(False)
        
        # 双击事件
        self.folder_table.itemDoubleClicked.connect(self.on_folder_item_double_clicked)
        
        # 设置选择模式
        self.folder_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.folder_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        
        # 右键菜单
        self.folder_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.folder_table.customContextMenuRequested.connect(self.show_folder_context_menu)
        
        layout.addWidget(self.folder_table)
        
        return widget
        
    def create_statistics_widget(self):
        """创建统计视图"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        # 统计信息组
        info_group = QGroupBox("扫描结果")
        info_layout = QHBoxLayout()
        
        self.total_files_label = QLabel("总文件数: 0")
        info_layout.addWidget(self.total_files_label)
        
        self.total_size_label = QLabel("总大小: 0 B")
        info_layout.addWidget(self.total_size_label)
        
        self.file_types_label = QLabel("文件类型数: 0")
        info_layout.addWidget(self.file_types_label)
        
        info_group.setLayout(info_layout)
        layout.addWidget(info_group)
        
        # 文件类型表格
        self.type_table = QTableWidget()
        self.type_table.setColumnCount(4)
        self.type_table.setHorizontalHeaderLabels(["文件类型", "扩展名", "文件数量", "总大小"])
        
        # 设置表格属性
        header = self.type_table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        
        # 设置列宽
        self.type_table.setColumnWidth(0, 200)
        self.type_table.setColumnWidth(1, 100)
        self.type_table.setColumnWidth(2, 100)
        
        # 双击事件
        self.type_table.itemDoubleClicked.connect(self.on_type_double_clicked)
        
        layout.addWidget(self.type_table)
        
        return widget
        
    def create_file_list_widget(self):
        """创建文件列表视图"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        # 当前类型标签
        self.current_type_label = QLabel()
        font = QFont()
        font.setPointSize(14)
        font.setBold(True)
        self.current_type_label.setFont(font)
        layout.addWidget(self.current_type_label)
        
        # 文件列表表格
        self.file_table = QTableWidget()
        self.file_table.setColumnCount(5)
        self.file_table.setHorizontalHeaderLabels(["文件名", "路径", "大小", "修改时间", "拍摄时间"])
        
        # 设置表格属性
        header = self.file_table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Interactive)
        
        # 设置列宽
        self.file_table.setColumnWidth(0, 250)
        self.file_table.setColumnWidth(2, 100)
        self.file_table.setColumnWidth(3, 150)
        self.file_table.setColumnWidth(4, 150)
        
        # 启用排序
        self.file_table.setSortingEnabled(True)
        
        # 启用多选
        self.file_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.file_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        
        # 点击表头排序
        header.sectionClicked.connect(self.on_header_clicked)
        
        # 双击打开文件
        self.file_table.itemDoubleClicked.connect(self.on_file_double_clicked)
        
        # 右键菜单
        self.file_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.file_table.customContextMenuRequested.connect(self.show_file_context_menu)
        
        layout.addWidget(self.file_table)
        
        return widget
        
    def toggle_mode(self):
        """切换视图模式"""
        if self.stacked_widget.currentIndex() == 0:
            # 切换到文件夹视图
            self.stacked_widget.setCurrentIndex(1)
            self.mode_btn.setText("切换到类型视图")
            self.scan_btn.setVisible(False)
            if self.current_path:
                self.show_folder_view(self.current_path)
        else:
            # 切换到类型视图
            self.stacked_widget.setCurrentIndex(0)
            self.mode_btn.setText("切换到文件夹视图")
            self.scan_btn.setVisible(True)
            
    def show_folder_view(self, path):
        """显示文件夹视图"""
        self.current_folder_path = path
        self.current_path_label.setText(f"📁 {path}")
        # 更新返回按钮状态
        parent_path = os.path.dirname(path)
        self.back_folder_btn.setEnabled(path != parent_path)  # 不是根目录时启用
        self.update_paste_availability()
        self.populate_folder_table(path)
    
    def go_to_parent_folder(self):
        """返回上层文件夹"""
        current_path = self.current_folder_path
        parent_path = os.path.dirname(current_path)
        if parent_path != current_path:  # 不是根目录
            self.show_folder_view(parent_path)
    
    def refresh_current_folder(self):
        """刷新当前文件夹"""
        current_path = self.current_folder_path
        # 清除当前路径及其子文件夹的缓存
        self._clear_cache_for_path(current_path)
        # 重新加载
        self.show_folder_view(current_path)

    def update_paste_availability(self):
        """更新粘贴按钮可用状态。"""
        clipboard_paths, _ = self.get_effective_clipboard_state()
        can_paste = (
            bool(clipboard_paths)
            and bool(self.current_folder_path)
            and os.path.isdir(self.current_folder_path)
        )
        if hasattr(self, 'paste_btn'):
            self.paste_btn.setEnabled(can_paste)

    def get_effective_clipboard_state(self):
        """优先读取系统剪贴板中的文件列表，必要时回退到窗口内状态。"""
        clipboard_paths, clipboard_operation = get_file_clipboard_paths()
        if clipboard_paths:
            return clipboard_paths, clipboard_operation or "copy"

        if self.clipboard_files:
            return list(self.clipboard_files), self.clipboard_operation or "copy"

        return [], None

    def _is_path_within(self, path, parent_path):
        """判断路径是否位于某个父路径内。"""
        try:
            normalized_path = os.path.normcase(os.path.abspath(path))
            normalized_parent = os.path.normcase(os.path.abspath(parent_path))
            return (
                normalized_path != normalized_parent
                and os.path.commonpath([normalized_path, normalized_parent]) == normalized_parent
            )
        except ValueError:
            return False

    def _filter_redundant_paths(self, paths):
        """过滤掉已被上层目录覆盖的重复删除目标。"""
        unique_paths = []
        seen = set()
        for path in paths:
            normalized_path = os.path.normcase(os.path.abspath(path))
            if normalized_path in seen:
                continue
            seen.add(normalized_path)
            unique_paths.append(path)

        filtered_paths = []
        for path in sorted(unique_paths, key=lambda item: len(os.path.abspath(item))):
            if any(self._is_path_within(path, kept_path) for kept_path in filtered_paths):
                continue
            filtered_paths.append(path)
        return filtered_paths

    def _delete_paths(self, paths, use_trash):
        """删除或移到回收站。"""
        deleted_count = 0
        deleted_paths = []
        failed_items = []

        for path in self._filter_redundant_paths(paths):
            try:
                if not os.path.exists(path):
                    continue
                if use_trash:
                    send_path_to_trash(path)
                else:
                    if os.path.isdir(path):
                        self._clear_cache_for_path(path)
                        shutil.rmtree(path)
                    else:
                        os.remove(path)
                deleted_count += 1
                deleted_paths.append(path)
            except Exception as error:
                failed_items.append((path, str(error)))

        return deleted_count, failed_items, deleted_paths

    def _show_delete_result(self, deleted_count, failed_items, use_trash):
        """显示删除结果。"""
        action_text = "已移到系统回收站" if use_trash else "已永久删除"
        if deleted_count > 0:
            self.status_label.setText(f"{action_text} {deleted_count} 个项目")

        if failed_items:
            error_msg = "以下项目处理失败：\n\n"
            for path, error in failed_items[:5]:
                error_msg += f"{os.path.basename(path)}: {error}\n"
            if len(failed_items) > 5:
                error_msg += f"\n...还有 {len(failed_items) - 5} 个项目处理失败"

            QMessageBox.warning(self, "处理失败", error_msg)

    def _confirm_delete_operation(self, item_count, folder_count=0):
        """确认删除模式。"""
        item_text = f"{item_count} 个项目"
        if folder_count:
            item_text = f"{item_count} 个项目（含 {folder_count} 个文件夹）"

        if TRASH_SUPPORT_AVAILABLE:
            reply = QMessageBox.question(
                self,
                "确认移到回收站",
                f"确定要将选中的 {item_text} 移到系统回收站吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            return reply == QMessageBox.StandardButton.Yes, True

        reply = QMessageBox.question(
            self,
            "确认永久删除",
            "当前环境未安装 send2trash，无法使用系统回收站。\n\n"
            f"是否改为永久删除选中的 {item_text}？\n此操作不可撤销！",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return reply == QMessageBox.StandardButton.Yes, False

    def _get_paste_destination(self):
        """获取当前粘贴目标目录。"""
        if self.stacked_widget.currentIndex() == 1 and self.current_folder_path:
            return self.current_folder_path
        return None

    def _get_paste_conflict_mode(self):
        """获取当前粘贴冲突处理策略。"""
        if hasattr(self, 'paste_conflict_combo'):
            return self.paste_conflict_combo.currentData() or "rename"
        return "rename"

    def _build_paste_target_path(self, source_path, destination_dir, move_mode, conflict_mode):
        """构建粘贴目标路径。"""
        source_abs = os.path.abspath(source_path)
        target_path = os.path.join(destination_dir, os.path.basename(source_abs))
        target_abs = os.path.abspath(target_path)

        if move_mode and os.path.normcase(source_abs) == os.path.normcase(target_abs):
            return None

        if not move_mode and os.path.normcase(source_abs) == os.path.normcase(target_abs):
            if conflict_mode == "skip":
                return None
            return make_unique_path(target_abs)

        if os.path.exists(target_abs):
            if conflict_mode == "skip":
                return None
            return make_unique_path(target_abs)

        return target_abs

    def paste_clipboard_items(self):
        """将剪贴板中的项目粘贴到当前文件夹。"""
        destination_dir = self._get_paste_destination()
        if not destination_dir:
            QMessageBox.information(self, "提示", "请先切换到文件夹视图并选择目标目录")
            return

        clipboard_paths, clipboard_operation = self.get_effective_clipboard_state()
        if not clipboard_paths:
            QMessageBox.information(self, "提示", "当前没有可粘贴的文件或文件夹")
            return

        move_mode = clipboard_operation == 'cut'
        conflict_mode = self._get_paste_conflict_mode()
        processed_count = 0
        skipped_count = 0
        failed_items = []
        added_paths = []
        removed_paths = []
        remaining_clipboard_paths = []

        for source_path in list(clipboard_paths):
            try:
                if not os.path.exists(source_path):
                    failed_items.append((source_path, "源路径不存在"))
                    remaining_clipboard_paths.append(source_path)
                    continue

                if os.path.isdir(source_path):
                    destination_abs = os.path.abspath(destination_dir)
                    source_abs = os.path.abspath(source_path)
                    if destination_abs == source_abs or self._is_path_within(destination_abs, source_abs):
                        failed_items.append((source_path, "不能将文件夹粘贴到其自身或子目录中"))
                        remaining_clipboard_paths.append(source_path)
                        continue

                target_path = self._build_paste_target_path(source_path, destination_dir, move_mode, conflict_mode)
                if target_path is None:
                    skipped_count += 1
                    remaining_clipboard_paths.append(source_path)
                    continue

                if os.path.isdir(source_path):
                    if move_mode:
                        shutil.move(source_path, target_path)
                        removed_paths.append(source_path)
                    else:
                        shutil.copytree(source_path, target_path)
                else:
                    if move_mode:
                        shutil.move(source_path, target_path)
                        removed_paths.append(source_path)
                    else:
                        shutil.copy2(source_path, target_path)
                added_paths.append(target_path)
                processed_count += 1
            except Exception as error:
                failed_items.append((source_path, str(error)))
                remaining_clipboard_paths.append(source_path)

        if move_mode and clipboard_paths == self.clipboard_files:
            self.clipboard_files = remaining_clipboard_paths
            self.clipboard_operation = 'cut' if remaining_clipboard_paths else None

        self.update_paste_availability()
        self.apply_incremental_file_data_changes(
            removed_paths=removed_paths,
            added_paths=added_paths,
        )
        self.refresh_current_folder()

        status_parts = []
        if processed_count:
            action_text = "移动" if move_mode else "复制"
            status_parts.append(f"成功{action_text} {processed_count} 个项目")
        if skipped_count:
            status_parts.append(f"跳过 {skipped_count} 个项目")
        if not status_parts:
            status_parts.append("没有完成任何粘贴操作")
        self.status_label.setText("，".join(status_parts))

        if failed_items:
            error_msg = "以下项目粘贴失败：\n\n"
            for path, error in failed_items[:5]:
                error_msg += f"{os.path.basename(path)}: {error}\n"
            if len(failed_items) > 5:
                error_msg += f"\n...还有 {len(failed_items) - 5} 个项目粘贴失败"
            QMessageBox.warning(self, "粘贴失败", error_msg)

    def create_new_folder(self):
        """在当前目录下创建新文件夹。"""
        destination_dir = self._get_paste_destination()
        if not destination_dir:
            QMessageBox.information(self, "提示", "请先切换到文件夹视图并选择目标目录")
            return

        folder_name, accepted = QInputDialog.getText(self, "新建文件夹", "请输入新文件夹名称：")
        if not accepted:
            return

        folder_name = folder_name.strip()
        if not folder_name:
            QMessageBox.information(self, "提示", "文件夹名称不能为空")
            return

        invalid_chars = set('\\/:*?"<>|')
        if any(char in invalid_chars for char in folder_name):
            QMessageBox.warning(self, "名称无效", "文件夹名称包含系统不允许的字符")
            return

        target_path = os.path.join(destination_dir, folder_name)
        if os.path.exists(target_path):
            QMessageBox.warning(self, "创建失败", "同名文件或文件夹已存在")
            return

        try:
            os.makedirs(target_path, exist_ok=False)
            self.refresh_current_folder()
            self.status_label.setText(f"已创建文件夹: {folder_name}")
        except Exception as error:
            QMessageBox.warning(self, "创建失败", f"无法创建文件夹: {str(error)}")

    def rename_path(self, source_path):
        """重命名单个路径。"""
        if not os.path.exists(source_path):
            QMessageBox.warning(self, "路径不存在", "所选项目已不存在")
            return None

        current_name = os.path.basename(source_path)
        new_name, accepted = QInputDialog.getText(self, "重命名", "请输入新的名称：", text=current_name)
        if not accepted:
            return None

        new_name = new_name.strip()
        if not new_name:
            QMessageBox.information(self, "提示", "名称不能为空")
            return None

        invalid_chars = set('\\/:*?"<>|')
        if any(char in invalid_chars for char in new_name):
            QMessageBox.warning(self, "名称无效", "名称包含系统不允许的字符")
            return None

        target_path = os.path.join(os.path.dirname(source_path), new_name)
        if os.path.normcase(os.path.abspath(source_path)) == os.path.normcase(os.path.abspath(target_path)):
            return None

        if os.path.exists(target_path):
            QMessageBox.warning(self, "重命名失败", "同名文件或文件夹已存在")
            return None

        try:
            os.rename(source_path, target_path)
            self.status_label.setText(f"已重命名为: {new_name}")
            return target_path
        except Exception as error:
            QMessageBox.warning(self, "重命名失败", f"无法重命名: {str(error)}")
            return None
    
    def _clear_cache_for_path(self, path):
        """清除指定路径及其子路径的缓存"""
        keys_to_remove = []
        for cached_path in self.folder_size_cache.keys():
            # 如果是当前路径或其子路径，则清除
            if self._is_path_in_scope(cached_path, path):
                keys_to_remove.append(cached_path)
        for key in keys_to_remove:
            del self.folder_size_cache[key]
    
    def _is_cache_valid(self, path):
        """检查缓存是否有效"""
        if path not in self.folder_size_cache:
            return False
        
        cache_entry = self.folder_size_cache[path]
        # 检查缓存时间
        import time
        if time.time() - cache_entry['timestamp'] > self.cache_max_age:
            return False
        
        # 检查文件夹修改时间
        try:
            current_mtime = os.path.getmtime(path)
            if current_mtime > cache_entry.get('mtime', 0):
                return False
        except:
            return False
        
        return True
    
    def _cleanup_expired_cache(self):
        """清理过期的缓存"""
        import time
        current_time = time.time()
        keys_to_remove = []
        
        for path, cache_entry in self.folder_size_cache.items():
            # 删除过期的缓存
            if current_time - cache_entry['timestamp'] > self.cache_max_age:
                keys_to_remove.append(path)
            # 删除文件夹已不存在的缓存
            elif not os.path.exists(path):
                keys_to_remove.append(path)
        
        for key in keys_to_remove:
            del self.folder_size_cache[key]
        
        # 如果清理了缓存，在状态栏显示（仅在开发时调试用）
        if keys_to_remove:
            # 可以选择不显示，避免干扰用户
            pass

    def apply_folder_filter(self):
        """按名称过滤当前目录中的文件和文件夹。"""
        filter_text = self.folder_filter_edit.text().strip().lower() if hasattr(self, 'folder_filter_edit') else ""
        total_count = 0
        visible_count = 0
        for row in range(self.folder_table.rowCount()):
            name_item = self.folder_table.item(row, 0)
            type_item = self.folder_table.item(row, 1)
            if not name_item or not type_item:
                continue

            if type_item.text() == "上级目录":
                self.folder_table.setRowHidden(row, False)
                continue

            total_count += 1
            raw_name = name_item.data(Qt.ItemDataRole.UserRole + 1) or name_item.text()
            is_hidden = bool(filter_text) and filter_text not in str(raw_name).lower()
            self.folder_table.setRowHidden(row, is_hidden)
            if not is_hidden:
                visible_count += 1

        if hasattr(self, 'folder_filter_count_label'):
            if filter_text:
                self.folder_filter_count_label.setText(f"过滤结果：{visible_count} / {total_count} 项")
            else:
                self.folder_filter_count_label.setText(f"当前目录项目：{total_count} 项")

    def _is_path_in_scope(self, path, root_path):
        """判断路径是否位于指定根目录范围内（包含根目录本身）。"""
        if not path or not root_path:
            return False
        try:
            normalized_path = os.path.normcase(os.path.abspath(path))
            normalized_root = os.path.normcase(os.path.abspath(root_path))
            return os.path.commonpath([normalized_path, normalized_root]) == normalized_root
        except ValueError:
            return False

    def _deduplicate_paths(self, paths):
        """按绝对路径去重并保留顺序。"""
        unique_paths = []
        seen = set()
        for path in paths:
            normalized_path = os.path.normcase(os.path.abspath(path))
            if normalized_path in seen:
                continue
            seen.add(normalized_path)
            unique_paths.append(path)
        return unique_paths

    def _rebase_path_if_affected(self, path, source_path, target_path):
        """如果路径位于重命名源路径下，则同步改写为新路径。"""
        if not path:
            return path

        path_abs = os.path.abspath(path)
        source_abs = os.path.abspath(source_path)
        target_abs = os.path.abspath(target_path)

        if os.path.normcase(path_abs) == os.path.normcase(source_abs):
            return target_abs

        if self._is_path_within(path_abs, source_abs):
            relative_path = os.path.relpath(path_abs, source_abs)
            return os.path.join(target_abs, relative_path)

        return path

    def _sync_view_paths_after_rename(self, source_path, target_path):
        """同步当前扫描根目录和当前浏览目录的路径。"""
        new_scan_root = self._rebase_path_if_affected(self.current_path, source_path, target_path)
        if new_scan_root != self.current_path:
            self.current_path = new_scan_root
            self.path_label.setText(os.path.basename(new_scan_root) or new_scan_root)

        new_folder_path = self._rebase_path_if_affected(self.current_folder_path, source_path, target_path)
        if new_folder_path != self.current_folder_path:
            self.current_folder_path = new_folder_path
            self.current_path_label.setText(f"📁 {new_folder_path}")

    def _normalize_file_data(self):
        """清理空扩展分组。"""
        self.file_data = {
            ext: files
            for ext, files in self.file_data.items()
            if files
        }

    def _refresh_statistics_summary(self):
        """根据内存中的 file_data 刷新统计摘要。"""
        total_files = sum(len(files) for files in self.file_data.values())
        total_size = sum(file_info['size'] for files in self.file_data.values() for file_info in files)
        file_types = len(self.file_data)

        self.total_files_label.setText(f"总文件数: {total_files:,}")
        self.total_size_label.setText(f"总大小: {self.format_size(total_size)}")
        self.file_types_label.setText(f"文件类型数: {file_types}")

    def refresh_statistics_view_from_memory(self):
        """不重扫磁盘，直接用内存数据刷新统计视图。"""
        if not self.file_data:
            self.type_table.setRowCount(0)
            self.total_files_label.setText("总文件数: 0")
            self.total_size_label.setText("总大小: 0 B")
            self.file_types_label.setText("文件类型数: 0")
            if self.current_file_list_ext:
                self.current_type_label.setText(f"{self.current_file_list_ext} - 0 个文件")
                self.file_table.setRowCount(0)
            return

        self._normalize_file_data()
        self._refresh_statistics_summary()
        self.populate_type_table()

        if self.current_file_list_ext is not None:
            files = self.file_data.get(self.current_file_list_ext, [])
            type_desc = self.processor.get_file_type_description(self.current_file_list_ext)
            self.current_type_label.setText(
                f"{type_desc} ({self.current_file_list_ext}) - {len(files)} 个文件"
            )
            if files:
                self.populate_file_table(self.current_file_list_ext)
            else:
                self.file_table.setRowCount(0)

    def _remove_paths_from_file_data(self, paths):
        """从统计缓存中移除指定路径及其子路径。"""
        if not self.file_data:
            return

        normalized_paths = [os.path.normcase(os.path.abspath(path)) for path in paths]
        updated_data = {}

        for ext, files in self.file_data.items():
            kept_files = []
            for file_info in files:
                file_path = os.path.normcase(os.path.abspath(file_info['path']))
                if any(
                    file_path == target_path or self._is_path_within(file_path, target_path)
                    for target_path in normalized_paths
                ):
                    continue
                kept_files.append(file_info)
            if kept_files:
                updated_data[ext] = kept_files

        self.file_data = updated_data

    def _add_paths_to_file_data(self, paths):
        """把新增路径增量加入统计缓存。"""
        if not self.current_path:
            return

        for path in paths:
            absolute_path = os.path.abspath(path)
            if os.path.isdir(absolute_path):
                for root, _, files in os.walk(absolute_path):
                    for name in files:
                        self._add_single_file_to_data(os.path.join(root, name))
            elif os.path.isfile(absolute_path):
                self._add_single_file_to_data(absolute_path)

    def _add_single_file_to_data(self, file_path):
        """把单个文件加入统计缓存。"""
        try:
            file_info = self.processor.get_file_info(Path(file_path))
        except Exception:
            return

        ext = file_info['ext'].lower()
        existing_files = self.file_data.setdefault(ext, [])
        normalized_target = os.path.normcase(os.path.abspath(file_info['path']))
        if any(os.path.normcase(os.path.abspath(item['path'])) == normalized_target for item in existing_files):
            return
        existing_files.append(file_info)

    def _rename_path_in_file_data(self, source_path, target_path):
        """把重命名操作同步到统计缓存。"""
        if not self.file_data:
            return

        source_abs = os.path.abspath(source_path)
        target_abs = os.path.abspath(target_path)
        updated_data = {}

        for ext, files in self.file_data.items():
            updated_files = []
            for file_info in files:
                file_abs = os.path.abspath(file_info['path'])

                if file_abs == source_abs and os.path.isfile(target_abs):
                    updated_info = dict(file_info)
                    updated_info['path'] = target_abs
                    updated_info['name'] = os.path.basename(target_abs)
                    updated_info['ext'] = os.path.splitext(target_abs)[1].lower() or '(无扩展名)'
                    updated_data.setdefault(updated_info['ext'], []).append(updated_info)
                    continue

                if self._is_path_within(file_abs, source_abs):
                    relative_path = os.path.relpath(file_abs, source_abs)
                    new_file_path = os.path.join(target_abs, relative_path)
                    updated_info = dict(file_info)
                    updated_info['path'] = new_file_path
                    updated_info['name'] = os.path.basename(new_file_path)
                    updated_info['ext'] = os.path.splitext(new_file_path)[1].lower() or file_info['ext']
                    updated_data.setdefault(updated_info['ext'], []).append(updated_info)
                    continue

                updated_files.append(file_info)

            if updated_files:
                updated_data.setdefault(ext, []).extend(updated_files)

        self.file_data = updated_data

    def apply_incremental_file_data_changes(self, removed_paths=None, added_paths=None, renamed_paths=None):
        """对统计结果做增量刷新。"""
        if not self.file_data:
            return

        scan_root = self.current_path
        effective_removed_paths = []
        effective_added_paths = []
        effective_renamed_paths = []

        if removed_paths:
            effective_removed_paths.extend(
                path for path in removed_paths
                if self._is_path_in_scope(path, scan_root)
            )

        if added_paths:
            effective_added_paths.extend(
                path for path in added_paths
                if self._is_path_in_scope(path, scan_root)
            )

        if renamed_paths:
            for source_path, target_path in renamed_paths:
                rebased_scan_root = self._rebase_path_if_affected(scan_root, source_path, target_path)
                if rebased_scan_root != scan_root:
                    effective_renamed_paths.append((source_path, target_path))
                    scan_root = rebased_scan_root
                    continue

                source_in_scope = self._is_path_in_scope(source_path, scan_root)
                target_in_scope = self._is_path_in_scope(target_path, scan_root)

                if source_in_scope and target_in_scope:
                    effective_renamed_paths.append((source_path, target_path))
                elif source_in_scope:
                    effective_removed_paths.append(source_path)
                elif target_in_scope:
                    effective_added_paths.append(target_path)

        effective_removed_paths = self._deduplicate_paths(effective_removed_paths)
        effective_added_paths = self._deduplicate_paths(effective_added_paths)

        if effective_removed_paths:
            self._remove_paths_from_file_data(effective_removed_paths)
        if effective_renamed_paths:
            for source_path, target_path in effective_renamed_paths:
                self._rename_path_in_file_data(source_path, target_path)
        if effective_added_paths:
            self._add_paths_to_file_data(effective_added_paths)

        if renamed_paths:
            for source_path, target_path in renamed_paths:
                self._sync_view_paths_after_rename(source_path, target_path)

        self.refresh_statistics_view_from_memory()

    def on_folder_sort_changed(self, index, order):
        """记录文件夹视图排序状态。"""
        self.current_folder_sort_column = index
        self.current_folder_sort_order = order
        self.apply_folder_filter()

    def _apply_saved_folder_sort(self):
        """按上次排序状态恢复文件夹表格排序。"""
        header = self.folder_table.horizontalHeader()
        header.blockSignals(True)
        header.setSortIndicator(self.current_folder_sort_column, self.current_folder_sort_order)
        header.blockSignals(False)
        self.folder_table.setSortingEnabled(True)
        self.folder_table.sortItems(self.current_folder_sort_column, self.current_folder_sort_order)
        self.apply_folder_filter()
        
    def populate_folder_table(self, path):
        """填充文件夹表格"""
        self.folder_table.setSortingEnabled(False)
        self.folder_table.setRowCount(0)
        self.folder_table_generation += 1
        current_generation = self.folder_table_generation
        
        # 停止所有计算线程
        for thread in self.size_threads.values():
            thread.stop()
        self.size_threads.clear()
        
        # 记录待计算的文件夹数量
        self.pending_folders = 0
        self.completed_folders = 0
        
        try:
            # 添加上级目录
            if path != os.path.dirname(path):  # 不是根目录
                row = self.folder_table.rowCount()
                self.folder_table.insertRow(row)
                
                item = QTableWidgetItem("📁 ..")
                item.setData(Qt.ItemDataRole.UserRole + 1, "..")
                self.folder_table.setItem(row, 0, item)
                self.folder_table.setItem(row, 1, QTableWidgetItem("上级目录"))
                self.folder_table.setItem(row, 2, QTableWidgetItem(""))
                self.folder_table.setItem(row, 3, QTableWidgetItem(""))
                self.folder_table.setItem(row, 4, QTableWidgetItem(""))
                self.folder_table.setItem(row, 5, QTableWidgetItem(""))
                self.folder_table.setItem(row, 6, QTableWidgetItem(""))
            
            # 列出文件和文件夹
            items = []
            for name in os.listdir(path):
                item_path = os.path.join(path, name)
                try:
                    stat = os.stat(item_path)
                    items.append((name, item_path, stat))
                except:
                    pass
                    
            # 先显示文件夹，后显示文件
            folders = [(n, p, s) for n, p, s in items if os.path.isdir(p)]
            files = [(n, p, s) for n, p, s in items if os.path.isfile(p)]
            
            # 记录文件夹数量
            self.pending_folders = len(folders)
            
            # 添加文件夹
            for name, item_path, stat in sorted(folders):
                row = self.folder_table.rowCount()
                self.folder_table.insertRow(row)
                
                # 名称
                name_item = QTableWidgetItem(f"📁 {name}")
                name_item.setData(Qt.ItemDataRole.UserRole, item_path)
                name_item.setData(Qt.ItemDataRole.UserRole + 1, name)
                self.folder_table.setItem(row, 0, name_item)
                
                # 类型
                self.folder_table.setItem(row, 1, QTableWidgetItem("文件夹"))
                
                # 大小（异步计算）
                size_item = NumericTableWidgetItem("计算中...")
                size_item.setData(Qt.ItemDataRole.UserRole, 0)  # 初始值为0
                size_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.folder_table.setItem(row, 2, size_item)
                
                # 占用空间（异步计算）
                usage_item = NumericTableWidgetItem("计算中...")
                usage_item.setData(Qt.ItemDataRole.UserRole, 0)  # 初始值为0
                usage_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.folder_table.setItem(row, 3, usage_item)
                
                # 包含（异步计算）
                contain_item = QTableWidgetItem("...")
                contain_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.folder_table.setItem(row, 4, contain_item)
                
                # 文件数（异步计算）
                count_item = NumericTableWidgetItem("...")
                count_item.setData(Qt.ItemDataRole.UserRole, 0)  # 初始值为0
                count_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.folder_table.setItem(row, 5, count_item)
                
                # 修改时间
                modified = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")
                self.folder_table.setItem(row, 6, QTableWidgetItem(modified))
                
                # 检查缓存
                if self._is_cache_valid(item_path):
                    # 使用缓存数据
                    cache_data = self.folder_size_cache[item_path]
                    self._apply_folder_size_to_row(row, item_path, cache_data)
                    self.completed_folders += 1
                else:
                    # 启动大小计算线程
                    thread = FolderSizeThread(item_path)
                    thread.size_calculated.connect(
                        lambda folder_path, result, generation=current_generation: self.update_folder_size(
                            folder_path, result, generation
                        )
                    )
                    self.size_threads[item_path] = thread
                    thread.start()
            
            # 添加文件
            for name, item_path, stat in sorted(files):
                row = self.folder_table.rowCount()
                self.folder_table.insertRow(row)
                
                # 名称
                ext = os.path.splitext(name)[1].lower()
                icon = self.get_file_icon(ext)
                name_item = QTableWidgetItem(f"{icon} {name}")
                name_item.setData(Qt.ItemDataRole.UserRole, item_path)
                name_item.setData(Qt.ItemDataRole.UserRole + 1, name)
                self.folder_table.setItem(row, 0, name_item)
                
                # 类型
                type_desc = self.processor.get_file_type_description(ext)
                self.folder_table.setItem(row, 1, QTableWidgetItem(type_desc))
                
                # 大小
                size_item = NumericTableWidgetItem(self.format_size(stat.st_size))
                size_item.setData(Qt.ItemDataRole.UserRole, stat.st_size)
                size_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.folder_table.setItem(row, 2, size_item)
                
                # 占用空间
                cluster_size = get_cluster_size(item_path)
                clusters = (stat.st_size + cluster_size - 1) // cluster_size
                disk_usage = clusters * cluster_size
                usage_item = NumericTableWidgetItem(self.format_size(disk_usage))
                usage_item.setData(Qt.ItemDataRole.UserRole, disk_usage)
                usage_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.folder_table.setItem(row, 3, usage_item)
                
                # 包含（文件为空）
                self.folder_table.setItem(row, 4, QTableWidgetItem(""))
                
                # 文件数（文件为空）
                self.folder_table.setItem(row, 5, QTableWidgetItem(""))
                
                # 修改时间
                modified = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")
                self.folder_table.setItem(row, 6, QTableWidgetItem(modified))
            
            # 没有待计算文件夹，或缓存已全部命中时，立即恢复排序
            if self.completed_folders >= self.pending_folders:
                self._apply_saved_folder_sort()
            self.apply_folder_filter()
                
        except Exception as e:
            self.status_label.setText(f"无法访问目录: {str(e)}")
            
    def update_folder_size(self, path, result, generation=None):
        """更新文件夹大小信息"""
        if generation is not None and generation != self.folder_table_generation:
            return

        # 保存到缓存
        import time
        try:
            mtime = os.path.getmtime(path)
        except:
            mtime = time.time()
        
        self.folder_size_cache[path] = {
            'size': result['size'],
            'disk_usage': result['disk_usage'],
            'files': result['files'],
            'folders': result['folders'],
            'timestamp': time.time(),
            'mtime': mtime
        }
        
        # 查找对应的行并更新
        matched_row = None
        for row in range(self.folder_table.rowCount()):
            item = self.folder_table.item(row, 0)
            if item and item.data(Qt.ItemDataRole.UserRole) == path:
                matched_row = row
                break

        if matched_row is None:
            return

        self._apply_folder_size_to_row(matched_row, path, result)
        
        # 更新完成计数
        self.completed_folders += 1
        
        # 如果所有文件夹都计算完成，按用户当前选择恢复排序
        if self.completed_folders >= self.pending_folders:
            self._apply_saved_folder_sort()
        else:
            self.apply_folder_filter()
    
    def _apply_folder_size_to_row(self, row, path, result):
        """将文件夹大小信息应用到表格行"""
        # 更新大小
        size_item = NumericTableWidgetItem(self.format_size(result['size']))
        size_item.setData(Qt.ItemDataRole.UserRole, result['size'])
        size_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.folder_table.setItem(row, 2, size_item)
        
        # 更新占用空间
        usage_item = NumericTableWidgetItem(self.format_size(result['disk_usage']))
        usage_item.setData(Qt.ItemDataRole.UserRole, result['disk_usage'])
        usage_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.folder_table.setItem(row, 3, usage_item)
        
        # 更新包含信息
        contain_text = f"{result['folders']:,} 个文件夹"
        contain_item = QTableWidgetItem(contain_text)
        contain_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.folder_table.setItem(row, 4, contain_item)
        
        # 更新文件数
        count_item = NumericTableWidgetItem(f"{result['files']:,}")
        count_item.setData(Qt.ItemDataRole.UserRole, result['files'])
        count_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.folder_table.setItem(row, 5, count_item)
        
    def get_file_icon(self, ext):
        """获取文件图标"""
        if ext in ['.jpg', '.jpeg', '.png', '.gif', '.bmp']:
            return "🖼️"
        elif ext in ['.mp4', '.avi', '.mov', '.mkv']:
            return "🎬"
        elif ext in ['.mp3', '.wav', '.flac']:
            return "🎵"
        elif ext in ['.doc', '.docx']:
            return "📄"
        elif ext in ['.xls', '.xlsx']:
            return "📊"
        elif ext in ['.ppt', '.pptx']:
            return "📑"
        elif ext in ['.pdf']:
            return "📕"
        elif ext in ['.zip', '.rar', '.7z']:
            return "🗜️"
        elif ext in ['.exe', '.msi']:
            return "⚙️"
        elif ext in ['.py', '.js', '.java', '.cpp']:
            return "💻"
        else:
            return "📄"
            
    def on_folder_item_double_clicked(self, item):
        """文件夹项双击事件"""
        row = item.row()
        name_item = self.folder_table.item(row, 0)
        type_item = self.folder_table.item(row, 1)
        
        if type_item.text() == "上级目录":
            # 返回上级目录
            parent_path = os.path.dirname(self.current_folder_path)
            self.show_folder_view(parent_path)
        elif type_item.text() == "文件夹":
            # 进入子文件夹
            folder_path = name_item.data(Qt.ItemDataRole.UserRole)
            self.show_folder_view(folder_path)
        else:
            # 打开文件
            file_path = name_item.data(Qt.ItemDataRole.UserRole)
            self.open_file(file_path)
            
    def open_file(self, file_path):
        """使用系统默认程序打开文件"""
        if not system_open_file(file_path):
            self.status_label.setText("无法打开文件")
        
    def select_directory(self):
        """选择目录"""
        path = QFileDialog.getExistingDirectory(self, "选择要统计的目录")
        if path:
            self.current_path = path
            self.path_label.setText(os.path.basename(path) or path)
            self.path_label.setStyleSheet("""
                padding: 5px 10px;
                background-color: palette(base);
                color: palette(text);
                border: 1px solid palette(mid);
                border-radius: 3px;
            """)
            
            if self.stacked_widget.currentIndex() == 0:
                # 类型视图模式
                self.scan_btn.setEnabled(True)
            else:
                # 文件夹视图模式
                self.show_folder_view(path)
            
    def start_scan(self):
        """开始扫描"""
        self.scan_btn.setEnabled(False)
        self.select_btn.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.status_label.setText("正在扫描...")
        
        # 清空表格
        self.type_table.setRowCount(0)
        
        # 创建并启动扫描线程
        self.scan_thread = ScanThread(self.processor, self.current_path)
        self.scan_thread.progress.connect(self.update_progress)
        self.scan_thread.message.connect(self.update_status)
        self.scan_thread.result_ready.connect(self.scan_finished)
        self.scan_thread.finished.connect(self.scan_thread.deleteLater)
        self.scan_thread.start()
        
    def update_progress(self, value):
        """更新进度"""
        self.progress_bar.setValue(value)
        
    def update_status(self, message):
        """更新状态"""
        self.status_label.setText(message)
        
    def scan_finished(self, result):
        """扫描完成"""
        self.file_data = result
        self.progress_bar.setVisible(False)
        self.scan_btn.setEnabled(True)
        self.select_btn.setEnabled(True)
        
        # 更新统计信息
        total_files = sum(len(files) for files in result.values())
        total_size = sum(file_info['size'] for files in result.values() for file_info in files)
        file_types = len(result)
        
        self.total_files_label.setText(f"总文件数: {total_files:,}")
        self.total_size_label.setText(f"总大小: {self.format_size(total_size)}")
        self.file_types_label.setText(f"文件类型数: {file_types}")
        
        self.status_label.setText("扫描完成")
        
        # 填充类型表格
        self.populate_type_table()
        
    def populate_type_table(self):
        """填充类型表格"""
        self.type_table.setRowCount(0)
        
        # 按文件数量排序
        sorted_types = sorted(self.file_data.items(), key=lambda x: len(x[1]), reverse=True)
        
        for ext, files in sorted_types:
            row = self.type_table.rowCount()
            self.type_table.insertRow(row)
            
            # 获取类型描述
            type_desc = self.processor.get_file_type_description(ext)
            
            # 文件类型
            self.type_table.setItem(row, 0, QTableWidgetItem(type_desc))
            
            # 扩展名
            self.type_table.setItem(row, 1, QTableWidgetItem(ext))
            
            # 文件数量
            count_item = QTableWidgetItem(str(len(files)))
            count_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.type_table.setItem(row, 2, count_item)
            
            # 总大小
            total_size = sum(f['size'] for f in files)
            size_item = QTableWidgetItem(self.format_size(total_size))
            size_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.type_table.setItem(row, 3, size_item)
            
    def on_type_double_clicked(self, item):
        """双击类型行"""
        row = item.row()
        ext = self.type_table.item(row, 1).text()
        type_desc = self.type_table.item(row, 0).text()
        
        # 显示该类型的文件列表
        self.show_file_list(ext, type_desc)
        
    def show_file_list(self, ext, type_desc):
        """显示文件列表"""
        self.current_file_list_ext = ext
        self.current_type_label.setText(f"{type_desc} ({ext}) - {len(self.file_data[ext])} 个文件")
        
        # 切换到文件列表视图
        self.stacked_widget.setCurrentIndex(2)
        self.back_btn.setVisible(True)
        
        # 填充文件列表
        self.populate_file_table(ext)
        
    def populate_file_table(self, ext):
        """填充文件表格"""
        self.file_table.setSortingEnabled(False)
        self.file_table.setRowCount(0)
        
        files = self.file_data[ext]
        
        for file_info in files:
            row = self.file_table.rowCount()
            self.file_table.insertRow(row)
            
            # 文件名
            self.file_table.setItem(row, 0, QTableWidgetItem(file_info['name']))
            
            # 路径
            self.file_table.setItem(row, 1, QTableWidgetItem(file_info['path']))
            
            # 大小
            size_item = NumericTableWidgetItem(self.format_size(file_info['size']))
            size_item.setData(Qt.ItemDataRole.UserRole, file_info['size'])  # 存储原始值用于排序
            size_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.file_table.setItem(row, 2, size_item)
            
            # 修改时间
            modified_item = QTableWidgetItem(file_info['modified_time'].strftime("%Y-%m-%d %H:%M:%S"))
            modified_item.setData(Qt.ItemDataRole.UserRole, file_info['modified_time'])
            self.file_table.setItem(row, 3, modified_item)
            
            # 拍摄时间
            if file_info.get('taken_time'):
                taken_item = QTableWidgetItem(file_info['taken_time'].strftime("%Y-%m-%d %H:%M:%S"))
                taken_item.setData(Qt.ItemDataRole.UserRole, file_info['taken_time'])
            else:
                taken_item = QTableWidgetItem("-")
                taken_item.setData(Qt.ItemDataRole.UserRole, datetime.min)
            self.file_table.setItem(row, 4, taken_item)
            
        self.file_table.setSortingEnabled(True)
        
        # 启用多选
        self.file_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.file_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        
        # 表格信号在创建时已连接，这里只刷新数据，不重复连接。
        
    def on_header_clicked(self, index):
        """表头点击事件"""
        # 切换排序顺序
        if self.current_sort_column == index:
            if self.current_sort_order == Qt.SortOrder.AscendingOrder:
                self.current_sort_order = Qt.SortOrder.DescendingOrder
            else:
                self.current_sort_order = Qt.SortOrder.AscendingOrder
        else:
            self.current_sort_column = index
            self.current_sort_order = Qt.SortOrder.AscendingOrder
        
    def on_file_double_clicked(self, item):
        """文件双击事件"""
        row = item.row()
        path_item = self.file_table.item(row, 1)
        if path_item:
            file_path = path_item.text()
            self.open_file(file_path)
        
    def go_back(self):
        """返回上一级视图"""
        if self.stacked_widget.currentIndex() == 2:
            # 从文件列表返回到统计视图
            self.stacked_widget.setCurrentIndex(0)
            self.type_stacked.setCurrentIndex(0)
            self.back_btn.setVisible(False)
            self.current_file_list_ext = None
        
    def show_file_context_menu(self, position):
        """显示文件右键菜单"""
        # 获取选中的项目
        selected_rows = set()
        for item in self.file_table.selectedItems():
            selected_rows.add(item.row())
        
        if not selected_rows:
            return
        
        # 创建菜单
        menu = QMenu(self)
        
        # 打开文件（只有选中单个文件时显示）
        if len(selected_rows) == 1:
            open_action = QAction("打开", self)
            open_action.triggered.connect(self.open_selected_files)
            menu.addAction(open_action)
            
            # 打开文件所在位置
            open_location_action = QAction("打开文件所在位置", self)
            open_location_action.triggered.connect(self.open_file_location)
            menu.addAction(open_location_action)
            
            menu.addSeparator()
        
        # 复制
        copy_action = QAction("复制", self)
        copy_action.triggered.connect(self.copy_selected_files)
        menu.addAction(copy_action)
        
        # 剪切
        cut_action = QAction("剪切", self)
        cut_action.triggered.connect(self.cut_selected_files)
        menu.addAction(cut_action)
        
        menu.addSeparator()
        
        # 删除
        delete_action = QAction("删除", self)
        delete_action.triggered.connect(self.delete_selected_files)
        menu.addAction(delete_action)
        
        if len(selected_rows) == 1:
            rename_action = QAction("重命名", self)
            rename_action.triggered.connect(self.rename_selected_file)
            menu.addAction(rename_action)
            menu.addSeparator()

        # 复制路径
        copy_path_action = QAction("复制路径", self)
        copy_path_action.triggered.connect(self.copy_file_paths)
        menu.addAction(copy_path_action)
        
        # 属性（只有选中单个文件时显示）
        if len(selected_rows) == 1:
            menu.addSeparator()
            properties_action = QAction("属性", self)
            properties_action.triggered.connect(self.show_file_properties)
            menu.addAction(properties_action)
        
        # 显示菜单
        menu.exec(self.file_table.mapToGlobal(position))
        
    def get_selected_file_paths(self):
        """获取选中的文件路径列表"""
        selected_rows = set()
        for item in self.file_table.selectedItems():
            selected_rows.add(item.row())
        
        file_paths = []
        for row in selected_rows:
            path_item = self.file_table.item(row, 1)
            if path_item:
                file_paths.append(path_item.text())
        
        return file_paths
        
    def open_selected_files(self):
        """打开选中的文件"""
        file_paths = self.get_selected_file_paths()
        if file_paths:
            self.open_file(file_paths[0])
            
    def open_file_location(self):
        """打开文件所在位置"""
        file_paths = self.get_selected_file_paths()
        if file_paths:
            if not system_open_file_location(file_paths[0]):
                self.status_label.setText("无法打开文件所在位置")
                
    def copy_selected_files(self):
        """复制选中的文件到剪贴板"""
        file_paths = self.get_selected_file_paths()
        if file_paths:
            success, message = set_file_clipboard(file_paths, "copy")
            self.clipboard_files = file_paths
            self.clipboard_operation = 'copy'
            self.update_paste_availability()
            self.status_label.setText(message if success else f"复制失败: {message}")
            
    def cut_selected_files(self):
        """剪切选中的文件到剪贴板"""
        file_paths = self.get_selected_file_paths()
        if file_paths:
            success, message = set_file_clipboard(file_paths, "cut")
            self.clipboard_files = file_paths
            self.clipboard_operation = 'cut'
            self.update_paste_availability()
            self.status_label.setText(message if success else f"剪切失败: {message}")
            
    def delete_selected_files(self):
        """删除选中的文件"""
        file_paths = self.get_selected_file_paths()
        if not file_paths:
            return

        confirmed, use_trash = self._confirm_delete_operation(len(file_paths))
        if not confirmed:
            return

        deleted_count, failed_files, deleted_paths = self._delete_paths(file_paths, use_trash)
        self.apply_incremental_file_data_changes(removed_paths=deleted_paths)
        self._show_delete_result(deleted_count, failed_files, use_trash)
            
    def copy_file_paths(self):
        """复制文件路径到剪贴板"""
        file_paths = self.get_selected_file_paths()
        if file_paths:
            # 将路径列表转换为文本
            path_text = '\n'.join(file_paths)
            
            # 复制到剪贴板
            clipboard = QApplication.clipboard()
            clipboard.setText(path_text)
            
            # 更新状态
            count = len(file_paths)
            self.status_label.setText(f"已复制 {count} 个文件路径")
            
    def show_file_properties(self):
        """显示文件属性"""
        file_paths = self.get_selected_file_paths()
        if not file_paths:
            return

        self.show_file_properties_from_path(file_paths[0])

    def rename_selected_file(self):
        """重命名选中的文件。"""
        file_paths = self.get_selected_file_paths()
        if len(file_paths) != 1:
            QMessageBox.information(self, "提示", "请先选择单个文件")
            return

        old_path = file_paths[0]
        new_path = self.rename_path(old_path)
        if not new_path:
            return
        self.apply_incremental_file_data_changes(renamed_paths=[(old_path, new_path)])
            
    def show_file_info_dialog(self, file_path):
        """显示文件信息对话框"""
        if not os.path.exists(file_path):
            QMessageBox.warning(self, "文件不存在", "所选文件不存在")
            return
        
        try:
            stat = os.stat(file_path)
            is_folder = os.path.isdir(file_path)
            
            info = f"名称: {os.path.basename(file_path)}\n"
            info += f"路径: {file_path}\n"
            info += f"类型: {'文件夹' if is_folder else '文件'}\n"
            info += f"大小: {self.format_size(stat.st_size)}\n"
            info += f"{get_creation_time_display_label()}: {get_file_creation_time(file_path, stat).strftime('%Y-%m-%d %H:%M:%S')}\n"
            info += f"修改时间: {datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M:%S')}\n"
            info += f"访问时间: {datetime.fromtimestamp(stat.st_atime).strftime('%Y-%m-%d %H:%M:%S')}\n"
            
            QMessageBox.information(self, "路径属性", info)
        except Exception as e:
            QMessageBox.warning(self, "错误", f"无法获取文件信息: {str(e)}")
        
    def format_size(self, size):
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size < 1024.0:
                return f"{size:.2f} {unit}"
            size /= 1024.0
        return f"{size:.2f} PB"
        
    def closeEvent(self, event):
        """关闭事件"""
        # 停止缓存清理定时器
        if hasattr(self, 'cache_cleanup_timer'):
            self.cache_cleanup_timer.stop()
        
        # 停止所有计算线程
        for thread in self.size_threads.values():
            thread.stop()
            thread.wait()
        
        # 清空缓存
        self.folder_size_cache.clear()
        
        self.finished.emit()
        event.accept()

    def show_folder_context_menu(self, position):
        """显示文件夹视图右键菜单"""
        # 获取选中的项目
        selected_rows = set()
        for item in self.folder_table.selectedItems():
            selected_rows.add(item.row())

        # 获取选中的文件和文件夹
        selected_items = []
        for row in selected_rows:
            name_item = self.folder_table.item(row, 0)
            type_item = self.folder_table.item(row, 1)
            if name_item and type_item and type_item.text() != "上级目录":
                path = name_item.data(Qt.ItemDataRole.UserRole)
                if path:
                    selected_items.append({
                        'path': path,
                        'type': type_item.text(),
                        'is_folder': type_item.text() == "文件夹"
                    })
        
        # 创建菜单
        menu = QMenu(self)

        clipboard_paths, _ = self.get_effective_clipboard_state()
        paste_action = QAction("粘贴", self)
        paste_action.setEnabled(bool(clipboard_paths) and bool(self._get_paste_destination()))
        paste_action.triggered.connect(self.paste_clipboard_items)
        menu.addAction(paste_action)

        new_folder_action = QAction("新建文件夹", self)
        new_folder_action.triggered.connect(self.create_new_folder)
        menu.addAction(new_folder_action)

        if selected_items:
            menu.addSeparator()
        
        # 打开（只有选中单个项目时显示）
        if len(selected_items) == 1:
            open_action = QAction("打开", self)
            open_action.triggered.connect(lambda: self.open_folder_items(selected_items))
            menu.addAction(open_action)
            
            # 打开文件所在位置
            open_location_action = QAction("打开文件所在位置", self)
            open_location_action.triggered.connect(lambda: self.open_folder_item_location(selected_items[0]))
            menu.addAction(open_location_action)
            
            menu.addSeparator()
        
        # 复制
        copy_action = QAction("复制", self)
        copy_action.triggered.connect(lambda: self.copy_folder_items(selected_items))
        menu.addAction(copy_action)
        
        # 剪切
        cut_action = QAction("剪切", self)
        cut_action.triggered.connect(lambda: self.cut_folder_items(selected_items))
        menu.addAction(cut_action)
        
        menu.addSeparator()
        
        # 删除
        delete_action = QAction("删除", self)
        delete_action.triggered.connect(lambda: self.delete_folder_items(selected_items))
        menu.addAction(delete_action)

        if len(selected_items) == 1:
            rename_action = QAction("重命名", self)
            rename_action.triggered.connect(lambda: self.rename_folder_item(selected_items[0]))
            menu.addAction(rename_action)
        
        menu.addSeparator()
        
        # 复制路径
        copy_path_action = QAction("复制路径", self)
        copy_path_action.triggered.connect(lambda: self.copy_folder_item_paths(selected_items))
        menu.addAction(copy_path_action)
        
        # 属性（选中单个项目时显示）
        if len(selected_items) == 1:
            menu.addSeparator()
            properties_action = QAction("属性", self)
            properties_action.triggered.connect(lambda: self.show_file_properties_from_path(selected_items[0]['path']))
            menu.addAction(properties_action)
        
        # 显示菜单
        menu.exec(self.folder_table.mapToGlobal(position))
        
    def open_folder_items(self, items):
        """打开文件夹视图中的项目"""
        if items:
            item = items[0]
            if item['is_folder']:
                self.show_folder_view(item['path'])
            else:
                self.open_file(item['path'])
                
    def open_folder_item_location(self, item):
        """打开文件夹项目所在位置"""
        if not system_open_file_location(item['path']):
            self.status_label.setText("无法打开文件所在位置")
            
    def copy_folder_items(self, items):
        """复制文件夹视图中的项目"""
        paths = [item['path'] for item in items]
        success, message = set_file_clipboard(paths, "copy")
        self.clipboard_files = paths
        self.clipboard_operation = 'copy'
        self.update_paste_availability()
        
        # 统计文件和文件夹数量
        folder_count = sum(1 for item in items if item['is_folder'])
        file_count = len(items) - folder_count
        
        status_parts = []
        if folder_count > 0:
            status_parts.append(f"{folder_count} 个文件夹")
        if file_count > 0:
            status_parts.append(f"{file_count} 个文件")
        
        detail = ' 和 '.join(status_parts)
        self.status_label.setText(message if success else f"复制失败: {detail} - {message}")
        
    def cut_folder_items(self, items):
        """剪切文件夹视图中的项目"""
        paths = [item['path'] for item in items]
        success, message = set_file_clipboard(paths, "cut")
        self.clipboard_files = paths
        self.clipboard_operation = 'cut'
        self.update_paste_availability()
        
        # 统计文件和文件夹数量
        folder_count = sum(1 for item in items if item['is_folder'])
        file_count = len(items) - folder_count
        
        status_parts = []
        if folder_count > 0:
            status_parts.append(f"{folder_count} 个文件夹")
        if file_count > 0:
            status_parts.append(f"{file_count} 个文件")
        
        detail = ' 和 '.join(status_parts)
        self.status_label.setText(message if success else f"剪切失败: {detail} - {message}")
        
    def delete_folder_items(self, items):
        """删除文件夹视图中的项目"""
        if not items:
            return

        # 统计文件和文件夹数量
        folder_count = sum(1 for item in items if item['is_folder'])
        confirmed, use_trash = self._confirm_delete_operation(len(items), folder_count=folder_count)
        if not confirmed:
            return

        deleted_count, failed_items, deleted_paths = self._delete_paths([item['path'] for item in items], use_trash)
        self.apply_incremental_file_data_changes(removed_paths=deleted_paths)
        # 刷新视图
        self.show_folder_view(self.current_folder_path)
        self._show_delete_result(deleted_count, failed_items, use_trash)
            
    def copy_folder_item_paths(self, items):
        """复制文件夹项目路径到剪贴板"""
        paths = [item['path'] for item in items]
        path_text = '\n'.join(paths)
        
        # 复制到剪贴板
        clipboard = QApplication.clipboard()
        clipboard.setText(path_text)
        
        # 更新状态
        self.status_label.setText(f"已复制 {len(paths)} 个路径")
        
    def show_file_properties_from_path(self, file_path):
        """从路径显示文件或文件夹属性"""
        try:
            if not system_show_file_properties(file_path):
                self.show_file_info_dialog(file_path)
        except Exception as e:
            self.status_label.setText(f"无法显示属性: {str(e)}")

    def rename_folder_item(self, item):
        """重命名文件夹视图中的单个项目。"""
        new_path = self.rename_path(item['path'])
        if new_path:
            self.apply_incremental_file_data_changes(renamed_paths=[(item['path'], new_path)])
            self.refresh_current_folder()