# -*- coding: utf-8 -*-
"""
重复文件排查界面

提供两种模式：
- 模式一：重复文件夹排查 — 扫描多路径，按校验码找出重复文件，聚合为文件夹对
- 模式二：指定文件查找 — 给定参考文件，在多路径中查找相同校验码的文件

支持的校验算法复用 photo_video_processor.HASH_ALGORITHM_MAP。
"""

import os
from datetime import datetime

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QFileDialog, QTableWidget, QTableWidgetItem, QHeaderView,
    QProgressBar, QGroupBox, QRadioButton, QButtonGroup, QComboBox,
    QCheckBox, QTreeWidget, QTreeWidgetItem, QAbstractItemView,
    QMenu, QApplication, QLineEdit, QHeaderView,
)
from PyQt6.QtCore import Qt, pyqtSignal, QThread
from PyQt6.QtGui import QFont, QAction, QDragEnterEvent, QDropEvent

from core.duplicate_detector import (
    DuplicateDetector,
    DEFAULT_ALGORITHM,
    HASH_ALGORITHM_MAP,
)
from utils.platform_utils import open_file_location, set_file_clipboard


# ------------------------------------------------------------------ #
# 后台扫描线程
# ------------------------------------------------------------------ #
class ScanThread(QThread):
    """通用后台扫描线程，支持两种模式。"""
    collect_progress = pyqtSignal(int)   # 收集阶段进度 0-100
    hash_progress = pyqtSignal(int)      # 校验码阶段进度 0-100
    message = pyqtSignal(str)
    result_ready = pyqtSignal(dict)

    def __init__(self, mode: str, detector: DuplicateDetector, **kwargs):
        """
        Args:
            mode: 'folder_pair' | 'single_file'
            detector: DuplicateDetector 实例
            **kwargs: 传递给对应扫描方法的参数
        """
        super().__init__()
        self.mode = mode
        self.detector = detector
        self.kwargs = kwargs

    def run(self):
        if self.mode == 'folder_pair':
            result = self.detector.scan_duplicate_files(
                collect_progress_callback=self.collect_progress.emit,
                hash_progress_callback=self.hash_progress.emit,
                message_callback=self.message.emit,
                **self.kwargs,
            )
            # 执行文件夹对聚合
            if result.get('groups'):
                result['folder_pairs'] = DuplicateDetector.aggregate_folder_pairs(
                    result['groups']
                )
            else:
                result['folder_pairs'] = []
        else:
            result = self.detector.scan_single_file(
                collect_progress_callback=self.collect_progress.emit,
                hash_progress_callback=self.hash_progress.emit,
                message_callback=self.message.emit,
                **self.kwargs,
            )
        self.result_ready.emit(result)


# ------------------------------------------------------------------ #
# 多路径选择器组件
# ------------------------------------------------------------------ #
class MultiPathSelector(QWidget):
    """多路径选择器：支持添加/删除目录，每个目录可独立设置是否递归。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()

    def _init_ui(self):
        self.setAcceptDrops(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # 顶栏：标题 + 全局递归快捷操作
        header = QHBoxLayout()
        lbl = QLabel("搜索路径：")
        lbl.setStyleSheet("font-weight: bold;")
        header.addWidget(lbl)
        header.addStretch()
        self.all_recursive_btn = QPushButton("全部包含子目录")
        self.all_recursive_btn.setFixedHeight(26)
        self.all_recursive_btn.clicked.connect(self._toggle_all_recursive)
        header.addWidget(self.all_recursive_btn)
        layout.addLayout(header)

        # 路径表格：路径 | 包含子目录 | 删除
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["路径", "包含子目录", ""])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table)

        # 添加按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        add_btn = QPushButton("添加路径...")
        add_btn.setFixedHeight(28)
        add_btn.clicked.connect(self._add_path)
        btn_layout.addWidget(add_btn)
        layout.addLayout(btn_layout)

    def dragEnterEvent(self, event: QDragEnterEvent):
        """接受拖拽事件，如果包含文件/文件夹路径。"""
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        """处理拖拽放下事件，添加文件夹路径。"""
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if os.path.isdir(path):
                # 检查是否已存在
                exists = False
                for row in range(self.table.rowCount()):
                    if self.table.item(row, 0) and self.table.item(row, 0).text() == path:
                        exists = True
                        break
                if not exists:
                    self._insert_row(path, True)
        event.acceptProposedAction()

    def _add_path(self):
        folder = QFileDialog.getExistingDirectory(self, "选择搜索目录")
        if not folder:
            return
        # 检查是否已存在
        for row in range(self.table.rowCount()):
            if self.table.item(row, 0) and self.table.item(row, 0).text() == folder:
                return
        self._insert_row(folder, True)

    def _add_folder_path(self, folder: str):
        """添加文件夹路径到列表（公共方法，供拖拽调用）。"""
        if not folder or not os.path.isdir(folder):
            return
        # 检查是否已存在
        for row in range(self.table.rowCount()):
            if self.table.item(row, 0) and self.table.item(row, 0).text() == folder:
                return
        self._insert_row(folder, True)

    def _insert_row(self, path: str, recursive: bool):
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, 0, QTableWidgetItem(path))

        cb = QCheckBox()
        cb.setChecked(recursive)
        cb_widget = QWidget()
        cb_layout = QHBoxLayout(cb_widget)
        cb_layout.setContentsMargins(0, 0, 0, 0)
        cb_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cb_layout.addWidget(cb)
        self.table.setCellWidget(row, 1, cb_widget)

        del_btn = QPushButton("删除")
        del_btn.setFixedHeight(24)
        del_btn.clicked.connect(lambda _=False, r=row: self._remove_row(r))
        del_widget = QWidget()
        del_layout = QHBoxLayout(del_widget)
        del_layout.setContentsMargins(2, 2, 2, 2)
        del_layout.addWidget(del_btn)
        self.table.setCellWidget(row, 2, del_widget)

    def _remove_row(self, row: int):
        self.table.removeRow(row)

    def _toggle_all_recursive(self):
        # 检测当前多数状态，取反
        all_checked = True
        for row in range(self.table.rowCount()):
            cb = self._get_checkbox(row)
            if cb and not cb.isChecked():
                all_checked = False
                break
        new_state = not all_checked
        for row in range(self.table.rowCount()):
            cb = self._get_checkbox(row)
            if cb:
                cb.setChecked(new_state)
        self.all_recursive_btn.setText(
            "全部取消子目录" if new_state else "全部包含子目录"
        )

    def _get_checkbox(self, row: int):
        cell = self.table.cellWidget(row, 1)
        if cell:
            return cell.findChild(QCheckBox)
        return None

    def get_paths_and_flags(self) -> tuple[list[str], list[bool]]:
        """返回 (路径列表, 递归标志列表)。"""
        paths, flags = [], []
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if not item:
                continue
            paths.append(item.text())
            cb = self._get_checkbox(row)
            flags.append(cb.isChecked() if cb else True)
        return paths, flags


# ------------------------------------------------------------------ #
# 主窗口
# ------------------------------------------------------------------ #
class DuplicateFinderUI(QMainWindow):
    """重复文件排查工具主窗口。"""

    finished = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.detector = DuplicateDetector()
        self.scan_thread = None
        self._init_ui()

    def _init_ui(self):
        self.setWindowTitle("重复文件排查")
        self.setGeometry(120, 120, 1000, 700)
        self.setAcceptDrops(True)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setSpacing(10)
        root.setContentsMargins(15, 15, 15, 15)

        # ---- 模式切换 ----
        mode_group = QGroupBox("扫描模式")
        mode_layout = QHBoxLayout(mode_group)
        self.mode_btn_group = QButtonGroup(self)
        self.radio_folder_pair = QRadioButton("重复文件夹排查")
        self.radio_single_file = QRadioButton("指定文件查找")
        self.radio_folder_pair.setChecked(True)
        self.mode_btn_group.addButton(self.radio_folder_pair, 0)
        self.mode_btn_group.addButton(self.radio_single_file, 1)
        mode_layout.addWidget(self.radio_folder_pair)
        mode_layout.addWidget(self.radio_single_file)
        mode_layout.addStretch()

        # 校验算法选择
        algo_lbl = QLabel("校验方式：")
        mode_layout.addWidget(algo_lbl)
        self.algo_combo = QComboBox()
        for name in HASH_ALGORITHM_MAP:
            self.algo_combo.addItem(name)
        # 默认选中 MD5
        default_idx = self.algo_combo.findText(DEFAULT_ALGORITHM)
        if default_idx >= 0:
            self.algo_combo.setCurrentIndex(default_idx)
        mode_layout.addWidget(self.algo_combo)

        # 扩展名匹配选项
        self.match_ext_cb = QCheckBox("扩展名不同则跳过")
        self.match_ext_cb.setToolTip("勾选后，扩展名不同的文件即使大小相同也不会比较校验码")
        mode_layout.addWidget(self.match_ext_cb)

        root.addWidget(mode_group)

        # ---- 路径选择 ----
        self.path_selector = MultiPathSelector()
        root.addWidget(self.path_selector)

        # ---- 模式二专属：参考文件 ----
        self.ref_group = QGroupBox("参考文件")
        ref_layout = QHBoxLayout(self.ref_group)
        self.ref_path_edit = QLineEdit()
        self.ref_path_edit.setPlaceholderText("选择一个参考文件...")
        self.ref_path_edit.setReadOnly(True)
        ref_layout.addWidget(self.ref_path_edit)
        ref_browse_btn = QPushButton("浏览...")
        ref_browse_btn.setFixedHeight(28)
        ref_browse_btn.clicked.connect(self._browse_ref_file)
        ref_layout.addWidget(ref_browse_btn)
        self.ref_group.setVisible(False)
        root.addWidget(self.ref_group)

        # ---- 扫描控制 ----
        ctrl_layout = QHBoxLayout()
        self.scan_btn = QPushButton("开始扫描")
        self.scan_btn.setFixedSize(120, 36)
        self.scan_btn.setStyleSheet("""
            QPushButton {
                background-color: #3498db; color: white; border: none;
                border-radius: 5px; font-size: 14px; font-weight: bold;
            }
            QPushButton:hover { background-color: #2980b9; }
            QPushButton:disabled { background-color: #bdc3c7; }
        """)
        self.scan_btn.clicked.connect(self._start_scan)
        ctrl_layout.addWidget(self.scan_btn)

        self.stop_btn = QPushButton("停止")
        self.stop_btn.setFixedSize(80, 36)
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._stop_scan)
        ctrl_layout.addWidget(self.stop_btn)

        # 排序下拉
        sort_lbl = QLabel("排序：")
        ctrl_layout.addWidget(sort_lbl)
        self.sort_combo = QComboBox()
        self._update_sort_options()
        ctrl_layout.addWidget(self.sort_combo)

        ctrl_layout.addStretch()
        root.addLayout(ctrl_layout)

        # ---- 进度条 + 状态 ----
        # 收集阶段进度条
        collect_layout = QHBoxLayout()
        self.collect_label = QLabel("收集文件：")
        self.collect_label.setFixedWidth(70)
        collect_layout.addWidget(self.collect_label)
        self.collect_bar = QProgressBar()
        self.collect_bar.setFixedHeight(18)
        self.collect_bar.setValue(0)
        collect_layout.addWidget(self.collect_bar)
        root.addLayout(collect_layout)

        # 校验码阶段进度条
        hash_layout = QHBoxLayout()
        self.hash_label = QLabel("计算校验：")
        self.hash_label.setFixedWidth(70)
        hash_layout.addWidget(self.hash_label)
        self.hash_bar = QProgressBar()
        self.hash_bar.setFixedHeight(18)
        self.hash_bar.setValue(0)
        hash_layout.addWidget(self.hash_bar)
        root.addLayout(hash_layout)

        self.status_label = QLabel("就绪")
        self.status_label.setStyleSheet("color: palette(window-text); font-size: 12px;")
        root.addWidget(self.status_label)

        # ---- 结果区 ----
        self.result_tree = QTreeWidget()
        self.result_tree.setHeaderLabels([
            "名称", "文件夹B / 文件", "共享文件数", "大小", "校验码"
        ])
        self.result_tree.setAlternatingRowColors(True)
        self.result_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.result_tree.customContextMenuRequested.connect(self._show_context_menu)
        self.result_tree.itemDoubleClicked.connect(self._on_item_double_clicked)
        self.result_tree.header().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        self.result_tree.header().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        root.addWidget(self.result_tree, stretch=1)

        # 模式切换信号
        self.radio_folder_pair.toggled.connect(self._on_mode_changed)
        self.sort_combo.currentIndexChanged.connect(self._apply_sort)

    # ------------------------------------------------------------------
    # 拖拽支持
    # ------------------------------------------------------------------
    def dragEnterEvent(self, event: QDragEnterEvent):
        """接受拖拽事件，如果包含文件/文件夹路径。"""
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        """处理拖拽放下事件，根据当前模式处理。"""
        urls = event.mimeData().urls()
        if not urls:
            return

        is_folder_pair = self.radio_folder_pair.isChecked()

        if is_folder_pair:
            # 模式一：添加文件夹路径到搜索路径列表
            for url in urls:
                path = url.toLocalFile()
                if os.path.isdir(path):
                    self.path_selector._add_folder_path(path)
        else:
            # 模式二：设置第一个文件为参考文件
            for url in urls:
                path = url.toLocalFile()
                if os.path.isfile(path):
                    self.ref_path_edit.setText(path)
                    break

        event.acceptProposedAction()

    # ------------------------------------------------------------------
    # 模式切换
    # ------------------------------------------------------------------
    def _on_mode_changed(self, checked: bool):
        is_folder_pair = self.radio_folder_pair.isChecked()
        self.ref_group.setVisible(not is_folder_pair)
        self._update_sort_options()
        self._update_tree_headers(is_folder_pair)
        # 清空结果
        self.result_tree.clear()

    def _update_tree_headers(self, is_folder_pair: bool):
        if is_folder_pair:
            self.result_tree.setHeaderLabels([
                "文件夹A", "文件夹B / 文件", "共享文件数", "大小", "校验码"
            ])
        else:
            self.result_tree.setHeaderLabels([
                "文件路径", "文件名", "", "大小", "修改时间"
            ])

    def _update_sort_options(self):
        self.sort_combo.clear()
        if self.radio_folder_pair.isChecked():
            self.sort_combo.addItems([
                "按共享文件数降序",
                "按共享总大小降序",
                "按文件夹A名称",
                "按文件夹B名称",
            ])
        else:
            self.sort_combo.addItems([
                "按文件路径",
                "按文件大小降序",
                "按修改时间降序",
            ])

    # ------------------------------------------------------------------
    # 参考文件选择
    # ------------------------------------------------------------------
    def _browse_ref_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择参考文件")
        if path:
            self.ref_path_edit.setText(path)

    # ------------------------------------------------------------------
    # 扫描控制
    # ------------------------------------------------------------------
    def _start_scan(self):
        paths, flags = self.path_selector.get_paths_and_flags()
        if not paths:
            self.status_label.setText("请先添加至少一个搜索路径")
            return

        algorithm = self.algo_combo.currentText()
        is_folder_pair = self.radio_folder_pair.isChecked()

        if not is_folder_pair:
            ref_file = self.ref_path_edit.text().strip()
            if not ref_file or not os.path.isfile(ref_file):
                self.status_label.setText("请选择有效的参考文件")
                return

        # UI 状态
        self.scan_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.collect_bar.setValue(0)
        self.hash_bar.setValue(0)
        self.collect_label.setText("收集文件：")
        self.hash_label.setText("计算校验：")
        self.result_tree.clear()
        self.status_label.setText("准备扫描...")

        match_ext = self.match_ext_cb.isChecked()

        # 启动线程
        if is_folder_pair:
            self.scan_thread = ScanThread(
                'folder_pair', self.detector,
                paths=paths, recursive_flags=flags, algorithm_name=algorithm,
                match_extension=match_ext,
            )
        else:
            self.scan_thread = ScanThread(
                'single_file', self.detector,
                target_file=self.ref_path_edit.text().strip(),
                paths=paths, recursive_flags=flags, algorithm_name=algorithm,
                match_extension=match_ext,
            )

        self.scan_thread.collect_progress.connect(self._on_collect_progress)
        self.scan_thread.hash_progress.connect(self._on_hash_progress)
        self.scan_thread.message.connect(self.status_label.setText)
        self.scan_thread.result_ready.connect(self._on_scan_finished)
        self.scan_thread.finished.connect(self.scan_thread.deleteLater)
        self.scan_thread.start()

    def _stop_scan(self):
        self.detector.stop()
        self.stop_btn.setEnabled(False)
        self.status_label.setText("正在停止...")

    def _on_collect_progress(self, value: int):
        self.collect_bar.setValue(value)
        if value >= 100:
            self.collect_label.setText("收集文件：完成")

    def _on_hash_progress(self, value: int):
        self.hash_bar.setValue(value)
        self.hash_label.setText(f"计算校验：{value}%")

    def _on_scan_finished(self, result: dict):
        self.scan_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.collect_bar.setValue(100)
        self.hash_bar.setValue(100)

        if self.radio_folder_pair.isChecked():
            self._display_folder_pair_results(result)
        else:
            self._display_single_file_results(result)

    # ------------------------------------------------------------------
    # 结果展示 — 模式一：文件夹对
    # ------------------------------------------------------------------
    def _display_folder_pair_results(self, result: dict):
        self.result_tree.clear()
        pairs = result.get('folder_pairs', [])

        if not pairs:
            self.status_label.setText(
                f"扫描完成：共 {result.get('total_files', 0)} 个文件，"
                f"未发现重复文件"
            )
            return

        self.status_label.setText(
            f"扫描完成：共 {result.get('total_files', 0)} 个文件，"
            f"{result.get('total_groups', 0)} 组重复，"
            f"{len(pairs)} 个文件夹对，"
            f"可节省约 {self._format_size(result.get('duplicate_size', 0))}"
        )

        for pair in pairs:
            parent = QTreeWidgetItem(self.result_tree)
            parent.setText(0, pair['folder_a'])
            parent.setText(1, pair['folder_b'])
            parent.setText(2, str(pair['shared_count']))
            parent.setText(3, self._format_size(pair['shared_size']))
            parent.setToolTip(0, pair['folder_a'])
            parent.setToolTip(1, pair['folder_b'])
            # 存储数据用于排序
            parent.setData(0, Qt.ItemDataRole.UserRole, pair)

            for file_group in pair.get('files', []):
                for finfo in file_group.get('group', []):
                    child = QTreeWidgetItem(parent)
                    child.setText(0, os.path.dirname(finfo['path']))
                    child.setText(1, finfo['name'])
                    child.setText(3, self._format_size(finfo['size']))
                    child.setText(4, file_group.get('hash', '')[:16] + '...')
                    child.setToolTip(0, finfo['path'])
                    child.setToolTip(1, finfo['path'])
                    # 存储完整路径用于双击/右键
                    child.setData(0, Qt.ItemDataRole.UserRole + 1, finfo['path'])

        self.result_tree.expandToDepth(0)
        self._apply_sort()

    # ------------------------------------------------------------------
    # 结果展示 — 模式二：指定文件查找
    # ------------------------------------------------------------------
    def _display_single_file_results(self, result: dict):
        self.result_tree.clear()
        matches = result.get('matches', [])

        self.status_label.setText(
            f"参考文件校验码: {result.get('target_hash', '')[:16]}... | "
            f"扫描 {result.get('total_scanned', 0)} 个文件，"
            f"找到 {len(matches)} 个相同文件"
        )

        for finfo in matches:
            item = QTreeWidgetItem(self.result_tree)
            item.setText(0, finfo['path'])
            item.setText(1, finfo['name'])
            item.setText(3, self._format_size(finfo['size']))
            item.setText(4, finfo['modified'].strftime('%Y-%m-%d %H:%M:%S'))
            item.setToolTip(0, finfo['path'])
            item.setData(0, Qt.ItemDataRole.UserRole + 1, finfo['path'])

        self._apply_sort()

    # ------------------------------------------------------------------
    # 排序
    # ------------------------------------------------------------------
    def _apply_sort(self):
        idx = self.sort_combo.currentIndex()
        if self.radio_folder_pair.isChecked():
            self._sort_folder_pairs(idx)
        else:
            self._sort_single_file(idx)

    def _sort_folder_pairs(self, sort_idx: int):
        # sort_idx: 0=共享文件数, 1=共享总大小, 2=文件夹A, 3=文件夹B
        reverse = sort_idx in (0, 1)

        items = []
        while self.result_tree.topLevelItemCount() > 0:
            items.append(self.result_tree.takeTopLevelItem(0))

        if sort_idx == 0:
            items.sort(key=lambda it: int(it.text(2) or '0'), reverse=True)
        elif sort_idx == 1:
            items.sort(key=lambda it: self._parse_size_sort(it.text(3)), reverse=True)
        elif sort_idx == 2:
            items.sort(key=lambda it: it.text(0).lower())
        elif sort_idx == 3:
            items.sort(key=lambda it: it.text(1).lower())

        for it in items:
            self.result_tree.addTopLevelItem(it)

    def _sort_single_file(self, sort_idx: int):
        items = []
        while self.result_tree.topLevelItemCount() > 0:
            items.append(self.result_tree.takeTopLevelItem(0))

        if sort_idx == 0:
            items.sort(key=lambda it: it.text(0).lower())
        elif sort_idx == 1:
            items.sort(key=lambda it: self._parse_size_sort(it.text(3)), reverse=True)
        elif sort_idx == 2:
            items.sort(key=lambda it: it.text(4), reverse=True)

        for it in items:
            self.result_tree.addTopLevelItem(it)

    def _parse_size_sort(self, text: str) -> int:
        """解析 '1.5 MB' 之类的文本用于排序。"""
        if not text:
            return 0
        parts = text.strip().split()
        if len(parts) < 2:
            return 0
        try:
            val = float(parts[0])
        except ValueError:
            return 0
        unit = parts[1].upper()
        multipliers = {
            'B': 1, 'KB': 1024, 'MB': 1024**2,
            'GB': 1024**3, 'TB': 1024**4,
        }
        return int(val * multipliers.get(unit, 1))

    # ------------------------------------------------------------------
    # 右键菜单
    # ------------------------------------------------------------------
    def _show_context_menu(self, pos):
        item = self.result_tree.itemAt(pos)
        if not item:
            return

        file_path = item.data(0, Qt.ItemDataRole.UserRole + 1)

        menu = QMenu(self)
        if file_path:
            copy_action = QAction("复制路径", self)
            copy_action.triggered.connect(lambda: self._copy_path(file_path))
            menu.addAction(copy_action)

            open_action = QAction("在文件管理器中打开", self)
            open_action.triggered.connect(lambda: open_file_location(file_path))
            menu.addAction(open_action)

        menu.exec(self.result_tree.viewport().mapToGlobal(pos))

    def _copy_path(self, path: str):
        ok, msg = set_file_clipboard([path])
        if ok:
            self.status_label.setText(f"已复制: {path}")

    # ------------------------------------------------------------------
    # 双击
    # ------------------------------------------------------------------
    def _on_item_double_clicked(self, item: QTreeWidgetItem, column: int):
        file_path = item.data(0, Qt.ItemDataRole.UserRole + 1)
        if file_path:
            open_file_location(file_path)

    # ------------------------------------------------------------------
    # 工具方法
    # ------------------------------------------------------------------
    @staticmethod
    def _format_size(size_bytes: int) -> str:
        """将字节数格式化为可读字符串。"""
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        elif size_bytes < 1024 * 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.1f} MB"
        else:
            return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"

    def closeEvent(self, event):
        """关闭窗口时停止扫描。"""
        if self.scan_thread and self.scan_thread.isRunning():
            self.detector.stop()
            self.scan_thread.wait(3000)
        self.finished.emit()
        event.accept()
