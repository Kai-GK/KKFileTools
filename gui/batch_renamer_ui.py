# -*- coding: utf-8 -*-
"""
批量重命名界面
"""
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QFileDialog, QTableWidget, QTableWidgetItem, QCheckBox,
    QLineEdit, QComboBox, QSpinBox, QGroupBox, QTabWidget,
    QMessageBox, QProgressBar, QAbstractItemView, QHeaderView
)
from PyQt6.QtCore import Qt, pyqtSignal, QThread
from PyQt6.QtGui import QFont
from core.batch_renamer import BatchRenamer
import os

class RenameThread(QThread):
    """重命名线程"""
    progress = pyqtSignal(int)
    message = pyqtSignal(str)
    result_ready = pyqtSignal(dict)
    
    def __init__(self, renamer, preview_results, handle_conflicts):
        super().__init__()
        self.renamer = renamer
        self.preview_results = preview_results
        self.handle_conflicts = handle_conflicts
        
    def run(self):
        """运行重命名"""
        result = self.renamer.execute_rename(
            self.preview_results,
            self.handle_conflicts,
            progress_callback=self.progress.emit,
            message_callback=self.message.emit
        )
        self.result_ready.emit(result)

class BatchRenamerUI(QMainWindow):
    finished = pyqtSignal()
    
    def __init__(self):
        super().__init__()
        self.renamer = BatchRenamer()
        self.selected_files = []
        self.preview_results = []
        self.init_ui()
        
    def init_ui(self):
        """初始化界面"""
        self.setWindowTitle("批量重命名")
        self.setGeometry(100, 100, 1200, 800)
        
        # 创建中心部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 主布局
        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(15)
        main_layout.setContentsMargins(20, 20, 20, 20)
        
        # 标题栏
        title_layout = QHBoxLayout()
        
        title_label = QLabel("✏️ 批量重命名")
        title_font = QFont()
        title_font.setPointSize(18)
        title_font.setBold(True)
        title_label.setFont(title_font)
        title_layout.addWidget(title_label)
        
        title_layout.addStretch()
        
        # 文件数量标签
        self.file_count_label = QLabel("未选择文件")
        self.file_count_label.setStyleSheet("color: #7f8c8d; font-size: 14px;")
        title_layout.addWidget(self.file_count_label)
        
        main_layout.addLayout(title_layout)
        
        # 文件选择区域
        file_group = QGroupBox("选择文件")
        file_layout = QHBoxLayout()
        
        self.add_files_btn = QPushButton("添加文件")
        self.add_files_btn.clicked.connect(self.add_files)
        file_layout.addWidget(self.add_files_btn)
        
        self.add_folder_btn = QPushButton("添加文件夹")
        self.add_folder_btn.clicked.connect(self.add_folder)
        file_layout.addWidget(self.add_folder_btn)
        
        self.clear_files_btn = QPushButton("清空列表")
        self.clear_files_btn.clicked.connect(self.clear_files)
        file_layout.addWidget(self.clear_files_btn)
        
        file_layout.addStretch()
        file_group.setLayout(file_layout)
        main_layout.addWidget(file_group)
        
        # 主要内容区域
        content_layout = QHBoxLayout()
        
        # 左侧：重命名规则
        rules_widget = self.create_rules_widget()
        content_layout.addWidget(rules_widget, 1)
        
        # 右侧：文件预览
        preview_widget = self.create_preview_widget()
        content_layout.addWidget(preview_widget, 2)
        
        main_layout.addLayout(content_layout)
        
        # 进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        main_layout.addWidget(self.progress_bar)
        
        # 状态栏
        self.status_label = QLabel("请选择要重命名的文件")
        main_layout.addWidget(self.status_label)
        
        # 底部按钮
        bottom_layout = QHBoxLayout()
        
        self.back_btn = QPushButton("返回主菜单")
        self.back_btn.clicked.connect(self.close)
        bottom_layout.addWidget(self.back_btn)
        
        bottom_layout.addStretch()
        
        self.preview_btn = QPushButton("预览")
        self.preview_btn.setEnabled(False)
        self.preview_btn.setStyleSheet("""
            QPushButton:enabled {
                background-color: #3498db;
                color: white;
                padding: 8px 20px;
                border-radius: 4px;
                font-weight: bold;
            }
        """)
        self.preview_btn.clicked.connect(self.preview_rename)
        bottom_layout.addWidget(self.preview_btn)
        
        self.rename_btn = QPushButton("执行重命名")
        self.rename_btn.setEnabled(False)
        self.rename_btn.setStyleSheet("""
            QPushButton:enabled {
                background-color: #27ae60;
                color: white;
                padding: 8px 20px;
                border-radius: 4px;
                font-weight: bold;
            }
        """)
        self.rename_btn.clicked.connect(self.execute_rename)
        bottom_layout.addWidget(self.rename_btn)
        
        main_layout.addLayout(bottom_layout)
        
    def create_rules_widget(self):
        """创建规则设置部件"""
        rules_group = QGroupBox("重命名规则")
        rules_layout = QVBoxLayout()
        
        # 使用标签页组织不同的规则
        self.rules_tab = QTabWidget()
        
        # 查找替换标签页
        find_replace_tab = QWidget()
        find_replace_layout = QVBoxLayout()
        
        self.find_replace_check = QCheckBox("启用查找替换")
        find_replace_layout.addWidget(self.find_replace_check)
        
        find_layout = QHBoxLayout()
        find_layout.addWidget(QLabel("查找:"))
        self.find_edit = QLineEdit()
        self.find_edit.setPlaceholderText("要查找的文本")
        find_layout.addWidget(self.find_edit)
        find_replace_layout.addLayout(find_layout)
        
        replace_layout = QHBoxLayout()
        replace_layout.addWidget(QLabel("替换:"))
        self.replace_edit = QLineEdit()
        self.replace_edit.setPlaceholderText("替换为")
        replace_layout.addWidget(self.replace_edit)
        find_replace_layout.addLayout(replace_layout)
        
        self.regex_check = QCheckBox("使用正则表达式")
        self.case_sensitive_check = QCheckBox("区分大小写")
        self.case_sensitive_check.setChecked(True)
        
        find_replace_layout.addWidget(self.regex_check)
        find_replace_layout.addWidget(self.case_sensitive_check)
        find_replace_layout.addStretch()
        
        find_replace_tab.setLayout(find_replace_layout)
        self.rules_tab.addTab(find_replace_tab, "查找替换")
        
        # 添加文本标签页
        add_text_tab = QWidget()
        add_text_layout = QVBoxLayout()
        
        self.prefix_check = QCheckBox("添加前缀")
        add_text_layout.addWidget(self.prefix_check)
        
        prefix_layout = QHBoxLayout()
        prefix_layout.addWidget(QLabel("前缀:"))
        self.prefix_edit = QLineEdit()
        self.prefix_edit.setPlaceholderText("文件名前缀")
        prefix_layout.addWidget(self.prefix_edit)
        add_text_layout.addLayout(prefix_layout)
        
        add_text_layout.addWidget(QLabel(""))  # 空行
        
        self.suffix_check = QCheckBox("添加后缀")
        add_text_layout.addWidget(self.suffix_check)
        
        suffix_layout = QHBoxLayout()
        suffix_layout.addWidget(QLabel("后缀:"))
        self.suffix_edit = QLineEdit()
        self.suffix_edit.setPlaceholderText("文件名后缀")
        suffix_layout.addWidget(self.suffix_edit)
        add_text_layout.addLayout(suffix_layout)
        
        add_text_layout.addStretch()
        add_text_tab.setLayout(add_text_layout)
        self.rules_tab.addTab(add_text_tab, "添加文本")
        
        # 序号标签页
        sequence_tab = QWidget()
        sequence_layout = QVBoxLayout()
        
        self.sequence_check = QCheckBox("添加序号")
        sequence_layout.addWidget(self.sequence_check)
        
        seq_format_layout = QHBoxLayout()
        seq_format_layout.addWidget(QLabel("格式:"))
        self.sequence_format_edit = QLineEdit()
        self.sequence_format_edit.setText("_{num}")
        self.sequence_format_edit.setPlaceholderText("例如: _{num} 或 ({num})")
        seq_format_layout.addWidget(self.sequence_format_edit)
        sequence_layout.addLayout(seq_format_layout)
        
        seq_options_layout = QHBoxLayout()
        
        seq_options_layout.addWidget(QLabel("起始:"))
        self.sequence_start_spin = QSpinBox()
        self.sequence_start_spin.setMinimum(0)
        self.sequence_start_spin.setMaximum(9999)
        self.sequence_start_spin.setValue(1)
        seq_options_layout.addWidget(self.sequence_start_spin)
        
        seq_options_layout.addWidget(QLabel("步长:"))
        self.sequence_step_spin = QSpinBox()
        self.sequence_step_spin.setMinimum(1)
        self.sequence_step_spin.setMaximum(100)
        self.sequence_step_spin.setValue(1)
        seq_options_layout.addWidget(self.sequence_step_spin)
        
        seq_options_layout.addWidget(QLabel("位数:"))
        self.sequence_padding_spin = QSpinBox()
        self.sequence_padding_spin.setMinimum(0)
        self.sequence_padding_spin.setMaximum(10)
        self.sequence_padding_spin.setValue(3)
        seq_options_layout.addWidget(self.sequence_padding_spin)
        
        sequence_layout.addLayout(seq_options_layout)
        
        seq_position_layout = QHBoxLayout()
        seq_position_layout.addWidget(QLabel("位置:"))
        self.sequence_position_combo = QComboBox()
        self.sequence_position_combo.addItems(["后缀", "前缀", "替换整个名称"])
        seq_position_layout.addWidget(self.sequence_position_combo)
        seq_position_layout.addStretch()
        sequence_layout.addLayout(seq_position_layout)
        
        sequence_layout.addStretch()
        sequence_tab.setLayout(sequence_layout)
        self.rules_tab.addTab(sequence_tab, "序号")
        
        # 其他选项标签页
        other_tab = QWidget()
        other_layout = QVBoxLayout()
        
        # 大小写转换
        self.case_check = QCheckBox("大小写转换")
        other_layout.addWidget(self.case_check)
        
        case_layout = QHBoxLayout()
        case_layout.addWidget(QLabel("转换为:"))
        self.case_combo = QComboBox()
        self.case_combo.addItems(["小写", "大写", "首字母大写", "句子格式"])
        case_layout.addWidget(self.case_combo)
        case_layout.addStretch()
        other_layout.addLayout(case_layout)
        
        other_layout.addWidget(QLabel(""))  # 空行
        
        # 文件名清理
        self.clean_check = QCheckBox("清理文件名")
        other_layout.addWidget(self.clean_check)
        
        self.remove_special_check = QCheckBox("移除特殊字符")
        self.remove_special_check.setStyleSheet("margin-left: 20px;")
        other_layout.addWidget(self.remove_special_check)
        
        self.replace_spaces_check = QCheckBox("替换空格为下划线")
        self.replace_spaces_check.setStyleSheet("margin-left: 20px;")
        other_layout.addWidget(self.replace_spaces_check)
        
        other_layout.addStretch()
        other_tab.setLayout(other_layout)
        self.rules_tab.addTab(other_tab, "其他")
        
        rules_layout.addWidget(self.rules_tab)
        
        # 冲突处理选项
        conflict_group = QGroupBox("冲突处理")
        conflict_layout = QHBoxLayout()
        
        self.conflict_combo = QComboBox()
        self.conflict_combo.addItems(["跳过", "自动添加序号", "覆盖"])
        conflict_layout.addWidget(QLabel("当文件名冲突时:"))
        conflict_layout.addWidget(self.conflict_combo)
        conflict_layout.addStretch()
        
        conflict_group.setLayout(conflict_layout)
        rules_layout.addWidget(conflict_group)
        
        rules_group.setLayout(rules_layout)
        return rules_group
        
    def create_preview_widget(self):
        """创建预览部件"""
        preview_group = QGroupBox("预览")
        preview_layout = QVBoxLayout()
        
        # 预览表格
        self.preview_table = QTableWidget()
        self.preview_table.setColumnCount(3)
        self.preview_table.setHorizontalHeaderLabels(["原始文件名", "新文件名", "状态"])
        self.preview_table.horizontalHeader().setStretchLastSection(False)
        self.preview_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.preview_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.preview_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.preview_table.setColumnWidth(2, 100)
        self.preview_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.preview_table.setAlternatingRowColors(True)
        
        preview_layout.addWidget(self.preview_table)
        
        preview_group.setLayout(preview_layout)
        return preview_group
        
    def add_files(self):
        """添加文件"""
        files, _ = QFileDialog.getOpenFileNames(self, "选择文件")
        if files:
            self.selected_files.extend(files)
            self.selected_files = list(set(self.selected_files))  # 去重
            self.update_file_count()
            
    def add_folder(self):
        """添加文件夹中的文件"""
        folder = QFileDialog.getExistingDirectory(self, "选择文件夹")
        if folder:
            for root, dirs, files in os.walk(folder):
                for file in files:
                    self.selected_files.append(os.path.join(root, file))
            self.selected_files = list(set(self.selected_files))  # 去重
            self.update_file_count()
            
    def clear_files(self):
        """清空文件列表"""
        self.selected_files.clear()
        self.preview_table.setRowCount(0)
        self.update_file_count()
        
    def update_file_count(self):
        """更新文件数量显示"""
        count = len(self.selected_files)
        if count > 0:
            self.file_count_label.setText(f"已选择 {count} 个文件")
            self.preview_btn.setEnabled(True)
        else:
            self.file_count_label.setText("未选择文件")
            self.preview_btn.setEnabled(False)
            self.rename_btn.setEnabled(False)
            
    def get_rules(self):
        """获取当前设置的规则"""
        rules = {
            'keep_extension': True,
            'find_replace': {
                'enabled': self.find_replace_check.isChecked(),
                'find': self.find_edit.text(),
                'replace': self.replace_edit.text(),
                'use_regex': self.regex_check.isChecked(),
                'case_sensitive': self.case_sensitive_check.isChecked()
            },
            'prefix': {
                'enabled': self.prefix_check.isChecked(),
                'text': self.prefix_edit.text()
            },
            'suffix': {
                'enabled': self.suffix_check.isChecked(),
                'text': self.suffix_edit.text()
            },
            'sequence': {
                'enabled': self.sequence_check.isChecked(),
                'format': self.sequence_format_edit.text(),
                'start': self.sequence_start_spin.value(),
                'step': self.sequence_step_spin.value(),
                'padding': self.sequence_padding_spin.value(),
                'position': ['suffix', 'prefix', 'replace'][self.sequence_position_combo.currentIndex()]
            },
            'case': {
                'enabled': self.case_check.isChecked(),
                'type': ['lower', 'upper', 'title', 'sentence'][self.case_combo.currentIndex()]
            },
            'clean': {
                'enabled': self.clean_check.isChecked(),
                'remove_special': self.remove_special_check.isChecked(),
                'replace_spaces': self.replace_spaces_check.isChecked(),
                'trim_spaces': True
            }
        }
        return rules
        
    def preview_rename(self):
        """预览重命名"""
        if not self.selected_files:
            return
            
        rules = self.get_rules()
        
        # 执行预览
        self.preview_results = self.renamer.preview_rename(self.selected_files, rules)
        
        # 更新预览表格
        self.preview_table.setRowCount(len(self.preview_results))
        
        has_conflicts = False
        
        for i, result in enumerate(self.preview_results):
            # 原始文件名
            original_item = QTableWidgetItem(os.path.basename(result['original']))
            self.preview_table.setItem(i, 0, original_item)
            
            # 新文件名
            new_item = QTableWidgetItem(result.get('new_name', os.path.basename(result['new'])))
            self.preview_table.setItem(i, 1, new_item)
            
            # 状态
            if 'error' in result:
                status = "错误"
                status_item = QTableWidgetItem(status)
                status_item.setForeground(Qt.GlobalColor.red)
            elif result['conflict']:
                status = "冲突"
                status_item = QTableWidgetItem(status)
                status_item.setForeground(Qt.GlobalColor.yellow)
                has_conflicts = True
            elif result['original'] == result['new']:
                status = "未改变"
                status_item = QTableWidgetItem(status)
                status_item.setForeground(Qt.GlobalColor.gray)
            else:
                status = "正常"
                status_item = QTableWidgetItem(status)
                status_item.setForeground(Qt.GlobalColor.green)
                
            self.preview_table.setItem(i, 2, status_item)
            
        # 启用重命名按钮
        self.rename_btn.setEnabled(True)
        
        # 如果有冲突，提示用户
        if has_conflicts:
            self.status_label.setText("预览完成，发现文件名冲突，请检查冲突处理设置")
        else:
            self.status_label.setText("预览完成，可以执行重命名")
            
    def execute_rename(self):
        """执行重命名"""
        if not self.preview_results:
            return
            
        # 确认对话框
        reply = QMessageBox.question(
            self,
            "确认重命名",
            f"确定要重命名 {len(self.preview_results)} 个文件吗？\n此操作不可撤销！",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            # 获取冲突处理方式
            conflict_map = {
                0: 'skip',
                1: 'auto_rename',
                2: 'overwrite'
            }
            handle_conflicts = conflict_map[self.conflict_combo.currentIndex()]
            
            # 禁用控件
            self.rename_btn.setEnabled(False)
            self.preview_btn.setEnabled(False)
            self.progress_bar.setVisible(True)
            self.progress_bar.setValue(0)
            
            # 创建重命名线程
            self.rename_thread = RenameThread(self.renamer, self.preview_results, handle_conflicts)
            self.rename_thread.progress.connect(self.update_progress)
            self.rename_thread.message.connect(self.update_status)
            self.rename_thread.result_ready.connect(self.rename_finished)
            self.rename_thread.finished.connect(self.rename_thread.deleteLater)
            self.rename_thread.start()
            
    def update_progress(self, value):
        """更新进度"""
        self.progress_bar.setValue(value)
        
    def update_status(self, message):
        """更新状态"""
        self.status_label.setText(message)
        
    def rename_finished(self, result):
        """重命名完成"""
        self.progress_bar.setVisible(False)
        self.preview_btn.setEnabled(True)
        
        # 显示结果
        message = f"重命名完成！\n"
        message += f"- 成功: {result['success']} 个文件\n"
        message += f"- 失败: {result['failed']} 个文件\n"
        message += f"- 跳过: {result['skipped']} 个文件"
        
        QMessageBox.information(self, "完成", message)
        
        # 清空列表和预览
        self.clear_files()
        self.status_label.setText("重命名完成")
        
    def closeEvent(self, event):
        """关闭事件"""
        # 停止重命名
        if hasattr(self, 'rename_thread') and self.rename_thread.isRunning():
            self.renamer.stop_renaming()
            self.rename_thread.wait()
        self.finished.emit()
        event.accept() 