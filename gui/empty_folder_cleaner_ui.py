# -*- coding: utf-8 -*-
"""
空文件夹清理界面
"""
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QFileDialog, QCheckBox, QGroupBox, QProgressBar,
    QMessageBox, QSpinBox, QAbstractItemView, QTreeWidget,
    QTreeWidgetItem, QComboBox, QGridLayout, QScrollArea, QFrame
)
from PyQt6.QtCore import Qt, pyqtSignal, QThread
from PyQt6.QtGui import QFont
from core.empty_folder_cleaner import EmptyFolderCleaner


class ScanThread(QThread):
    """扫描线程"""
    progress = pyqtSignal(int)
    message = pyqtSignal(str)
    result_ready = pyqtSignal(dict)

    def __init__(self, cleaner, path, options):
        super().__init__()
        self.cleaner = cleaner
        self.path = path
        self.options = options

    def run(self):
        """运行扫描"""
        result = self.cleaner.scan_empty_folders(
            self.path,
            self.options,
            progress_callback=self.progress.emit,
            message_callback=self.message.emit
        )
        self.result_ready.emit(result)


class CleanThread(QThread):
    """清理线程"""
    progress = pyqtSignal(int)
    message = pyqtSignal(str)
    result_ready = pyqtSignal(dict)

    def __init__(self, cleaner, empty_folders, small_folders, partial_folders, options):
        super().__init__()
        self.cleaner = cleaner
        self.empty_folders = empty_folders
        self.small_folders = small_folders
        self.partial_folders = partial_folders
        self.options = options

    def run(self):
        """运行清理"""
        result = self.cleaner.clean_until_stable(
            self.empty_folders,
            self.small_folders,
            self.options,
            progress_callback=self.progress.emit,
            message_callback=self.message.emit,
            partial_folders=self.partial_folders,
        )
        self.result_ready.emit(result)


class EmptyFolderCleanerUI(QMainWindow):
    finished = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.cleaner = EmptyFolderCleaner()
        self.current_path = ""
        self.scan_results = None
        self.selected_system_files = set()
        self.system_file_checks = {}
        self._applying_strategy_preset = False
        self._updating_strategy_combo = False
        self.init_ui()

    def init_ui(self):
        """初始化界面"""
        self.setWindowTitle("空文件夹清理")
        self.resize(900, 520)
        self.setMinimumSize(780, 500)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(6)
        main_layout.setContentsMargins(10, 10, 10, 6)

        title_label = QLabel("🗑️ 空文件夹清理")
        title_font = QFont()
        title_font.setPointSize(16)
        title_font.setBold(True)
        title_label.setFont(title_font)
        main_layout.addWidget(title_label)

        content_scroll = QScrollArea()
        content_scroll.setWidgetResizable(True)
        content_scroll.setFrameShape(QFrame.Shape.NoFrame)
        main_layout.addWidget(content_scroll, 1)

        content_widget = QWidget()
        content_scroll.setWidget(content_widget)

        content_layout = QVBoxLayout(content_widget)
        content_layout.setSpacing(8)
        content_layout.setContentsMargins(0, 0, 0, 0)

        path_layout = QHBoxLayout()
        path_layout.setContentsMargins(0, 0, 0, 0)
        path_layout.addWidget(QLabel("选择目录:"))

        path_display_style = """
            padding: 5px;
            background-color: palette(base);
            color: palette(text);
            border: 1px solid palette(mid);
            border-radius: 3px;
        """

        self.path_label = QLabel("未选择")
        self.path_label.setStyleSheet(path_display_style)
        path_layout.addWidget(self.path_label, 1)

        self.select_btn = QPushButton("选择目录")
        self.select_btn.clicked.connect(self.select_directory)
        path_layout.addWidget(self.select_btn)

        content_layout.addLayout(path_layout)

        options_group = QGroupBox("清理选项")
        options_layout = QVBoxLayout()
        options_layout.setSpacing(6)
        options_layout.setContentsMargins(6, 6, 6, 6)

        self.ignore_system_files_check = QCheckBox("忽略可安全删除的系统/缓存/侧车文件（仅含这些文件的文件夹也视为空）")
        self.ignore_system_files_check.setChecked(True)
        self.ignore_system_files_check.stateChanged.connect(self.toggle_system_files)
        options_layout.addWidget(self.ignore_system_files_check)

        self.ignore_extension_case_check = QCheckBox("扩展名匹配不区分大小写")
        self.ignore_extension_case_check.setChecked(True)
        self.ignore_extension_case_check.setToolTip("开启后，`.LOG`、`.log`、`.Log` 会按同一种扩展名处理。")
        options_layout.addWidget(self.ignore_extension_case_check)

        self.strategy_widget = QWidget()
        strategy_layout = QHBoxLayout(self.strategy_widget)
        strategy_layout.setContentsMargins(0, 0, 0, 0)
        strategy_layout.addWidget(QLabel("默认策略:"))

        self.strategy_combo = QComboBox()
        self.strategy_combo.addItem("保守（仅高安全）", "conservative")
        self.strategy_combo.addItem("中等（推荐）", "balanced")
        self.strategy_combo.addItem("激进（含谨慎项）", "aggressive")
        self.strategy_combo.addItem("自定义", "custom")
        self.strategy_combo.currentIndexChanged.connect(self.on_strategy_changed)
        strategy_layout.addWidget(self.strategy_combo)

        strategy_hint = QLabel("可先套用策略，再逐项勾选或取消。")
        strategy_hint.setStyleSheet("color: #7f8c8d; font-size: 11px;")
        strategy_layout.addWidget(strategy_hint, 1)
        options_layout.addWidget(self.strategy_widget)

        self.system_files_widget = QWidget()
        system_files_layout = QVBoxLayout(self.system_files_widget)
        system_files_layout.setContentsMargins(0, 0, 0, 0)

        system_files_label = QLabel("选择要忽略的文件类型:")
        system_files_layout.addWidget(system_files_label)

        for safety_level in ("high", "medium", "caution", "unknown"):
            rules = [
                rule for rule in self.cleaner.get_cleanup_rules()
                if rule["safety"] == safety_level
            ]
            if not rules:
                continue

            safety_meta = self.cleaner.SAFETY_LEVELS[safety_level]
            safety_label = QLabel(f"<b>{safety_meta['label']}</b>：{safety_meta['summary']}")
            safety_label.setWordWrap(True)
            system_files_layout.addWidget(safety_label)

            categories = {}
            for rule in rules:
                categories.setdefault(rule["category"], []).append(rule)

            for category, category_rules in sorted(categories.items()):
                category_label = QLabel(f"{category}:")
                system_files_layout.addWidget(category_label)

                category_grid = QGridLayout()
                category_grid.setHorizontalSpacing(12)
                category_grid.setVerticalSpacing(6)

                for index, rule in enumerate(category_rules):
                    checkbox = QCheckBox(rule["label"])
                    checkbox.setToolTip(self.cleaner.build_rule_tooltip(rule["id"]))
                    checkbox.stateChanged.connect(
                        lambda state, rule_id=rule["id"]: self.update_system_files(rule_id, state)
                    )
                    self.system_file_checks[rule["id"]] = checkbox
                    category_grid.addWidget(checkbox, index // 3, index % 3)

                system_files_layout.addLayout(category_grid)

        options_layout.addWidget(self.system_files_widget)

        small_folder_layout = QHBoxLayout()
        self.move_small_folders_check = QCheckBox("移动小于")
        self.move_small_folders_check.stateChanged.connect(self.toggle_small_folder_options)
        self.move_small_folders_check.setToolTip("把小于指定体积的文件夹移动到待定目录，便于人工复核。")
        small_folder_layout.addWidget(self.move_small_folders_check)

        self.size_threshold_spin = QSpinBox()
        self.size_threshold_spin.setMinimum(1)
        self.size_threshold_spin.setMaximum(1024 * 1024)
        self.size_threshold_spin.setValue(5)
        self.size_threshold_spin.setSuffix(" kB")
        self.size_threshold_spin.setEnabled(False)
        self.size_threshold_spin.setToolTip("按 kB 输入阈值，默认 5 kB。")
        small_folder_layout.addWidget(self.size_threshold_spin)

        small_folder_layout.addWidget(QLabel("的文件夹到待定目录"))

        small_folder_layout.addStretch()
        options_layout.addLayout(small_folder_layout)

        self.pending_folder_widget = QWidget()
        pending_layout = QHBoxLayout(self.pending_folder_widget)
        pending_layout.setContentsMargins(0, 0, 0, 0)
        pending_layout.addWidget(QLabel("待定文件夹:"))

        self.pending_folder_label = QLabel("未设置")
        self.pending_folder_label.setStyleSheet(path_display_style)
        pending_layout.addWidget(self.pending_folder_label, 1)

        self.pending_folder_btn = QPushButton("选择")
        self.pending_folder_btn.clicked.connect(self.select_pending_folder)
        pending_layout.addWidget(self.pending_folder_btn)

        self.pending_folder_widget.setVisible(False)
        options_layout.addWidget(self.pending_folder_widget)

        self.auto_repeat_cleanup_check = QCheckBox("自动继续清理新变空的父文件夹")
        self.auto_repeat_cleanup_check.setChecked(True)
        self.auto_repeat_cleanup_check.setToolTip(
            f"删除或移动一轮后，如果父目录因此变空，会自动继续清理，最多 {self.cleaner.DEFAULT_MAX_REPEAT_ROUNDS} 轮。"
        )
        options_layout.addWidget(self.auto_repeat_cleanup_check)

        self.clean_matching_files_in_nonempty_check = QCheckBox("非空文件夹也清理符合条件的文件")
        self.clean_matching_files_in_nonempty_check.setToolTip(
            "启用后，若文件夹里还保留其他内容，也会删除命中当前规则的文件；不会删除命中的子目录。"
        )
        options_layout.addWidget(self.clean_matching_files_in_nonempty_check)

        options_group.setLayout(options_layout)
        content_layout.addWidget(options_group)

        self.scan_btn = QPushButton("开始扫描")
        self.scan_btn.setEnabled(False)
        self.scan_btn.setStyleSheet("""
            QPushButton:enabled {
                background-color: #3498db;
                color: white;
                font-weight: bold;
                padding: 8px 20px;
                border-radius: 4px;
            }
            QPushButton:disabled {
                background-color: #95a5a6;
                color: white;
                padding: 8px 20px;
                border-radius: 4px;
            }
        """)
        self.scan_btn.clicked.connect(self.start_scan)
        content_layout.addWidget(self.scan_btn)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setFixedHeight(18)
        content_layout.addWidget(self.progress_bar)

        self.status_label = QLabel("请选择要扫描的目录")
        content_layout.addWidget(self.status_label)

        self.result_widget = QWidget()
        self.result_widget.setVisible(False)
        result_layout = QVBoxLayout(self.result_widget)
        result_layout.setSpacing(6)
        result_layout.setContentsMargins(0, 0, 0, 0)

        self.result_info_label = QLabel()
        result_layout.addWidget(self.result_info_label)

        self.folder_tree = QTreeWidget()
        self.folder_tree.setHeaderLabels(["文件夹", "类型", "大小", "包含"])
        self.folder_tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.folder_tree.setMinimumHeight(220)
        result_layout.addWidget(self.folder_tree)

        action_layout = QHBoxLayout()

        self.select_all_btn = QPushButton("全选")
        self.select_all_btn.clicked.connect(self.select_all_folders)
        action_layout.addWidget(self.select_all_btn)

        self.select_none_btn = QPushButton("取消全选")
        self.select_none_btn.clicked.connect(self.select_no_folders)
        action_layout.addWidget(self.select_none_btn)

        action_layout.addStretch()

        self.clean_btn = QPushButton("清理选中项")
        self.clean_btn.setStyleSheet("""
            QPushButton {
                background-color: #e74c3c;
                color: white;
                font-weight: bold;
                padding: 5px 15px;
                border-radius: 3px;
            }
        """)
        self.clean_btn.clicked.connect(self.clean_folders)
        action_layout.addWidget(self.clean_btn)

        result_layout.addLayout(action_layout)
        content_layout.addWidget(self.result_widget)

        bottom_layout = QHBoxLayout()
        self.back_btn = QPushButton("返回主菜单")
        self.back_btn.clicked.connect(self.close)
        bottom_layout.addWidget(self.back_btn)
        bottom_layout.addStretch()
        content_layout.addLayout(bottom_layout)

        self.apply_strategy_preset(self.cleaner.DEFAULT_STRATEGY)

    def set_strategy_combo(self, strategy_id):
        """切换策略下拉框而不重复触发应用逻辑。"""
        index = self.strategy_combo.findData(strategy_id)
        if index < 0:
            return
        if self.strategy_combo.currentIndex() == index:
            return
        self._updating_strategy_combo = True
        self.strategy_combo.setCurrentIndex(index)
        self._updating_strategy_combo = False

    def on_strategy_changed(self, index):
        """响应策略切换。"""
        if self._updating_strategy_combo:
            return
        strategy_id = self.strategy_combo.itemData(index)
        if strategy_id and strategy_id != "custom":
            self.apply_strategy_preset(strategy_id, update_combo=False)

    def apply_strategy_preset(self, strategy_id, update_combo=True):
        """按预设策略勾选规则。"""
        selected_rules = self.cleaner.get_strategy_rule_ids(strategy_id)
        self.selected_system_files = set(selected_rules)

        self._applying_strategy_preset = True
        for rule_id, checkbox in self.system_file_checks.items():
            checkbox.setChecked(rule_id in selected_rules)
        self._applying_strategy_preset = False

        if update_combo:
            self.set_strategy_combo(strategy_id)

    def toggle_system_files(self, state):
        """切换忽略规则区域显示。"""
        visible = state == Qt.CheckState.Checked.value
        self.ignore_extension_case_check.setVisible(visible)
        self.strategy_widget.setVisible(visible)
        self.system_files_widget.setVisible(visible)
        self.clean_matching_files_in_nonempty_check.setVisible(visible)

    def toggle_small_folder_options(self, state):
        """切换小文件夹选项。"""
        enabled = state == Qt.CheckState.Checked.value
        self.size_threshold_spin.setEnabled(enabled)
        self.pending_folder_widget.setVisible(enabled)

    def update_system_files(self, rule_id, state):
        """更新文件类型选择。"""
        if state == Qt.CheckState.Checked.value:
            self.selected_system_files.add(rule_id)
        else:
            self.selected_system_files.discard(rule_id)

        if not self._applying_strategy_preset:
            self.set_strategy_combo("custom")

    def build_current_options(self):
        """汇总当前界面选项。"""
        return {
            'ignore_system_files': self.ignore_system_files_check.isChecked(),
            'system_files': sorted(self.selected_system_files),
            'ignore_extension_case': self.ignore_extension_case_check.isChecked(),
            'cleanup_strategy': self.strategy_combo.currentData(),
            'move_small_folders': self.move_small_folders_check.isChecked(),
            'size_threshold': self.size_threshold_spin.value() * 1024,
            'pending_folder': self.pending_folder_label.text() if self.pending_folder_label.text() != "未设置" else "",
            'source_root': self.current_path,
            'auto_repeat_cleanup': self.auto_repeat_cleanup_check.isChecked(),
            'max_repeat_rounds': self.cleaner.DEFAULT_MAX_REPEAT_ROUNDS,
            'clean_matching_files_in_nonempty': self.clean_matching_files_in_nonempty_check.isChecked(),
        }

    def select_directory(self):
        """选择目录。"""
        path = QFileDialog.getExistingDirectory(self, "选择要清理的目录")
        if path:
            self.current_path = path
            self.path_label.setText(path)
            self.scan_btn.setEnabled(True)
            self.result_widget.setVisible(False)

    def select_pending_folder(self):
        """选择待定文件夹。"""
        path = QFileDialog.getExistingDirectory(self, "选择待定文件夹")
        if path:
            self.pending_folder_label.setText(path)

    def start_scan(self):
        """开始扫描。"""
        options = self.build_current_options()

        self.scan_btn.setEnabled(False)
        self.select_btn.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.result_widget.setVisible(False)

        self.scan_thread = ScanThread(self.cleaner, self.current_path, options)
        self.scan_thread.progress.connect(self.update_progress)
        self.scan_thread.message.connect(self.update_status)
        self.scan_thread.result_ready.connect(self.scan_finished)
        self.scan_thread.finished.connect(self.scan_thread.deleteLater)
        self.scan_thread.start()

    def update_progress(self, value):
        """更新进度。"""
        self.progress_bar.setValue(value)

    def update_status(self, message):
        """更新状态。"""
        self.status_label.setText(message)

    def scan_finished(self, result):
        """扫描完成。"""
        self.scan_results = result
        self.progress_bar.setVisible(False)
        self.scan_btn.setEnabled(True)
        self.select_btn.setEnabled(True)

        if result['empty_folders'] or result['small_folders'] or result.get('partial_folders'):
            self.result_widget.setVisible(True)
            info_text = f"扫描完成！共扫描 {result['total_scanned']} 个文件夹\n"
            info_text += f"找到 {len(result['empty_folders'])} 个空文件夹"
            if result.get('partial_folders'):
                info_text += f"，{len(result['partial_folders'])} 个非空文件夹可定向清理文件"
            if result['small_folders']:
                info_text += f"，{len(result['small_folders'])} 个小文件夹"
            self.result_info_label.setText(info_text)
            self.populate_folder_tree(result)
        else:
            self.status_label.setText("未找到可清理的目标")

    def _apply_item_tooltip(self, item, tooltip):
        """为树节点各列统一写入 tooltip。"""
        for column in range(4):
            item.setToolTip(column, tooltip)

    def _create_folder_leaf(self, parent_item, folder, type_label, include_summary=True):
        """创建叶子节点。"""
        item = QTreeWidgetItem(parent_item)
        item.setText(0, folder.get('relative_path', folder['name']))
        item.setText(1, type_label)
        display_size = folder['size']
        if folder.get('type') == 'partial':
            display_size = folder.get('matched_file_size', 0)
        item.setText(2, self.format_size(display_size))
        if include_summary:
            item.setText(3, folder.get('ignored_summary', "完全空"))
        else:
            item.setText(3, f"{folder.get('item_count', len(folder.get('items', [])))} 个项目")
        item.setData(0, Qt.ItemDataRole.UserRole, folder)
        item.setCheckState(0, Qt.CheckState.Checked)
        self._apply_item_tooltip(item, self.cleaner.build_folder_tooltip(folder))
        return item

    def populate_folder_tree(self, result):
        """填充文件夹树。"""
        self.folder_tree.clear()

        if result['empty_folders']:
            empty_root = QTreeWidgetItem(self.folder_tree, [f"空文件夹（{len(result['empty_folders'])}）", "", "", ""])
            empty_root.setExpanded(True)

            grouped = {}
            for folder in result['empty_folders']:
                grouped.setdefault(folder.get('safety_level', 'empty'), []).append(folder)

            for safety_level in ("empty", "high", "medium", "caution", "unknown"):
                folders = grouped.get(safety_level)
                if not folders:
                    continue
                safety_meta = self.cleaner.SAFETY_LEVELS[safety_level]
                safety_root = QTreeWidgetItem(
                    empty_root,
                    [f"{safety_meta['label']}（{len(folders)}）", "", "", ""],
                )
                safety_root.setExpanded(safety_level in ("empty", "high", "medium"))
                self._apply_item_tooltip(safety_root, safety_meta["summary"])

                for folder in folders:
                    self._create_folder_leaf(safety_root, folder, "空文件夹")

        if result.get('partial_folders'):
            partial_root = QTreeWidgetItem(
                self.folder_tree,
                [f"非空文件夹（定向清理文件，{len(result['partial_folders'])}）", "", "", ""],
            )
            partial_root.setExpanded(True)
            self._apply_item_tooltip(
                partial_root,
                "这些文件夹不会被删除；清理时只会删除命中当前规则的文件，其他内容保留。",
            )

            grouped = {}
            for folder in result['partial_folders']:
                grouped.setdefault(folder.get('safety_level', 'medium'), []).append(folder)

            for safety_level in ("high", "medium", "caution", "unknown"):
                folders = grouped.get(safety_level)
                if not folders:
                    continue
                safety_meta = self.cleaner.SAFETY_LEVELS[safety_level]
                safety_root = QTreeWidgetItem(
                    partial_root,
                    [f"{safety_meta['label']}（{len(folders)}）", "", "", ""],
                )
                safety_root.setExpanded(safety_level in ("high", "medium"))
                self._apply_item_tooltip(safety_root, safety_meta["summary"])

                for folder in folders:
                    self._create_folder_leaf(safety_root, folder, "定向清理文件")

        if result['small_folders']:
            small_root = QTreeWidgetItem(self.folder_tree, [f"小文件夹（需人工确认，{len(result['small_folders'])}）", "", "", ""])
            small_root.setExpanded(True)
            self._apply_item_tooltip(
                small_root,
                "小文件夹按大小阈值筛出，不按删除安全等级自动忽略，建议人工确认后再移动。",
            )

            for folder in result['small_folders']:
                self._create_folder_leaf(small_root, folder, "小文件夹", include_summary=False)

    def _iter_leaf_items(self, parent_item):
        """遍历所有叶子节点。"""
        for index in range(parent_item.childCount()):
            child = parent_item.child(index)
            if child.childCount() > 0:
                yield from self._iter_leaf_items(child)
            elif child.data(0, Qt.ItemDataRole.UserRole):
                yield child

    def select_all_folders(self):
        """全选文件夹。"""
        self._set_all_check_state(Qt.CheckState.Checked)

    def select_no_folders(self):
        """取消全选。"""
        self._set_all_check_state(Qt.CheckState.Unchecked)

    def _set_all_check_state(self, state):
        """设置所有复选框状态。"""
        root = self.folder_tree.invisibleRootItem()
        for item in self._iter_leaf_items(root):
            item.setCheckState(0, state)

    def get_selected_folders(self):
        """获取选中的文件夹。"""
        empty_folders = []
        small_folders = []
        partial_folders = []

        root = self.folder_tree.invisibleRootItem()
        for item in self._iter_leaf_items(root):
            if item.checkState(0) != Qt.CheckState.Checked:
                continue
            folder_info = item.data(0, Qt.ItemDataRole.UserRole)
            if folder_info['type'] == 'empty':
                empty_folders.append(folder_info)
            elif folder_info['type'] == 'partial':
                partial_folders.append(folder_info)
            else:
                small_folders.append(folder_info)

        return empty_folders, small_folders, partial_folders

    def clean_folders(self):
        """清理文件夹。"""
        empty_folders, small_folders, partial_folders = self.get_selected_folders()

        if not empty_folders and not small_folders and not partial_folders:
            QMessageBox.information(self, "提示", "请选择要清理的文件夹")
            return

        total_count = len(empty_folders) + len(small_folders) + len(partial_folders)
        message = f"确定要清理 {total_count} 个文件夹吗？\n"
        if empty_folders:
            message += f"- 删除 {len(empty_folders)} 个空文件夹\n"
        if partial_folders:
            matched_file_count = sum(folder.get('matched_file_count', 0) for folder in partial_folders)
            message += f"- 清理 {len(partial_folders)} 个非空文件夹中的 {matched_file_count} 个命中文件\n"
        if small_folders:
            message += f"- 移动 {len(small_folders)} 个小文件夹\n"
        if self.auto_repeat_cleanup_check.isChecked():
            message += f"- 自动继续清理新变空的父文件夹（最多 {self.cleaner.DEFAULT_MAX_REPEAT_ROUNDS} 轮）\n"
        message += "\n此操作不可恢复！"

        reply = QMessageBox.question(
            self,
            "确认清理",
            message,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            options = self.build_current_options()

            self.clean_btn.setEnabled(False)
            self.progress_bar.setVisible(True)
            self.progress_bar.setValue(0)

            self.clean_thread = CleanThread(self.cleaner, empty_folders, small_folders, partial_folders, options)
            self.clean_thread.progress.connect(self.update_progress)
            self.clean_thread.message.connect(self.update_status)
            self.clean_thread.result_ready.connect(self.clean_finished)
            self.clean_thread.finished.connect(self.clean_thread.deleteLater)
            self.clean_thread.start()

    def clean_finished(self, result):
        """清理完成。"""
        self.progress_bar.setVisible(False)
        self.clean_btn.setEnabled(True)

        message = "清理完成！\n"
        message += f"- 删除: {result['deleted']} 个文件夹\n"
        if result.get('cleaned_files', 0) > 0:
            message += f"- 清理命中文件: {result['cleaned_files']} 个\n"
        if result['moved'] > 0:
            message += f"- 移动: {result['moved']} 个文件夹\n"
        if result.get('followup_deleted', 0) > 0:
            message += f"- 追加清理的新空父目录: {result['followup_deleted']} 个\n"
        message += f"- 失败: {result['failed']} 个\n"
        message += f"- 轮次: {result.get('rounds', 1)}\n"
        if not result.get('stabilized', True):
            message += f"- 已达到自动清理上限，请重新扫描确认\n"
        message += f"- 释放空间: {self.format_size(result['freed_space'])}"

        QMessageBox.information(self, "清理完成", message)

        self.result_widget.setVisible(False)
        if result.get('followup_deleted', 0) > 0:
            self.status_label.setText("清理完成，已自动继续清理新变空的父文件夹，可重新扫描确认")
        else:
            self.status_label.setText("清理完成，可以重新扫描")

    def format_size(self, size):
        """格式化文件大小。"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"

    def closeEvent(self, event):
        """关闭事件。"""
        if hasattr(self, 'scan_thread') and self.scan_thread.isRunning():
            self.cleaner.stop_cleaning()
            self.scan_thread.wait()
        if hasattr(self, 'clean_thread') and self.clean_thread.isRunning():
            self.cleaner.stop_cleaning()
            self.clean_thread.wait()
        self.finished.emit()
        event.accept()