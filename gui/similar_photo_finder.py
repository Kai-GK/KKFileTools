# -*- coding: utf-8 -*-
"""
相似照片查找界面
"""
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QFileDialog, QTableWidget, QTableWidgetItem, QHeaderView,
    QProgressBar, QGroupBox, QSlider, QComboBox, QCheckBox,
    QSplitter, QListWidget, QListWidgetItem, QAbstractItemView,
    QMessageBox, QMenu, QScrollArea, QApplication
)
from PyQt6.QtCore import Qt, pyqtSignal, QThread, pyqtSlot, QSize, QProcess
from PyQt6.QtGui import QFont, QPixmap, QAction, QIcon, QClipboard
from core.similar_photo_processor import SimilarPhotoProcessor
from utils.file_operations import TRASH_SUPPORT_AVAILABLE
import os
import sys
import subprocess

# 检查imagehash是否可用
try:
    import imagehash
    IMAGEHASH_AVAILABLE = True
except ImportError:
    IMAGEHASH_AVAILABLE = False

class ScanThread(QThread):
    """扫描线程"""
    progress = pyqtSignal(int)
    message = pyqtSignal(str)
    result_ready = pyqtSignal(dict)
    
    def __init__(self, processor, path, threshold):
        super().__init__()
        self.processor = processor
        self.path = path
        self.threshold = threshold
        
    def run(self):
        """运行扫描"""
        result = self.processor.scan_for_similar_photos(
            self.path,
            self.threshold,
            progress_callback=self.progress.emit,
            message_callback=self.message.emit
        )
        self.result_ready.emit(result)

class PhotoThumbnail(QWidget):
    """照片缩略图组件"""
    def __init__(self, image_info, parent=None):
        super().__init__(parent)
        self.image_info = image_info
        self.selected = False
        self.init_ui()
        
    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        
        # 图片显示
        self.image_label = QLabel()
        self.image_label.setFixedSize(150, 150)
        self.image_label.setScaledContents(True)
        self.image_label.setStyleSheet("border: 2px solid #ddd;")
        
        # 加载缩略图
        self.load_thumbnail()
        
        layout.addWidget(self.image_label)
        
        # 文件信息
        info_text = f"{os.path.basename(self.image_info['path'])}\n"
        info_text += f"{self.format_size(self.image_info['size'])}"
        self.info_label = QLabel(info_text)
        self.info_label.setWordWrap(True)
        self.info_label.setMaximumWidth(150)
        self.info_label.setStyleSheet("font-size: 11px;")
        layout.addWidget(self.info_label)
        
        # 选择复选框
        self.checkbox = QCheckBox("选择")
        self.checkbox.stateChanged.connect(self.on_selection_changed)
        layout.addWidget(self.checkbox)
        
    def load_thumbnail(self):
        """加载缩略图"""
        try:
            pixmap = QPixmap(self.image_info['path'])
            if not pixmap.isNull():
                scaled_pixmap = pixmap.scaled(
                    150, 150, 
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation
                )
                self.image_label.setPixmap(scaled_pixmap)
            else:
                self.image_label.setText("无法加载")
        except:
            self.image_label.setText("加载失败")
            
    def on_selection_changed(self, state):
        """选择状态改变"""
        self.selected = state == Qt.CheckState.Checked.value
        if self.selected:
            self.image_label.setStyleSheet("border: 3px solid #3498db;")
        else:
            self.image_label.setStyleSheet("border: 2px solid #ddd;")
            
    def format_size(self, size):
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"
        
    def set_selected(self, selected):
        """设置选中状态"""
        self.checkbox.setChecked(selected)

class SimilarPhotoFinder(QMainWindow):
    finished = pyqtSignal()
    
    def __init__(self):
        super().__init__()
        self.processor = SimilarPhotoProcessor()
        self.current_path = ""
        self.scan_results = None
        self.current_group_index = 0
        self.photo_widgets = []
        self.init_ui()
        
    def init_ui(self):
        """初始化界面"""
        self.setWindowTitle("相似照片查找")
        self.setGeometry(100, 100, 1200, 800)
        
        # 创建中心部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 主布局
        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(15)
        main_layout.setContentsMargins(20, 20, 20, 20)
        
        # 如果imagehash不可用，显示详细的安装指南
        if not IMAGEHASH_AVAILABLE:
            warning_widget = QWidget()
            warning_layout = QVBoxLayout(warning_widget)
            warning_widget.setStyleSheet("background-color: #fff3cd; border-radius: 5px; padding: 10px;")
            
            # 警告标题
            warning_title = QLabel("⚠️ 需要安装 imagehash 库以启用完整功能")
            warning_title.setStyleSheet("color: #856404; font-size: 16px; font-weight: bold;")
            warning_layout.addWidget(warning_title)
            
            # 说明文本
            warning_text = QLabel(
                "当前仅支持检测完全相同的文件。\n"
                "安装 imagehash 后可以识别经过缩放、轻微裁剪的相似照片。"
            )
            warning_text.setStyleSheet("color: #856404; margin: 5px 0;")
            warning_layout.addWidget(warning_text)
            
            # 安装说明
            install_instructions = QLabel(
                "<b>安装方法：</b><br>"
                "1. 打开命令提示符（CMD）或终端<br>"
                "2. 运行命令：<code style='background: #f8f9fa; padding: 2px 4px;'>pip install imagehash</code><br>"
                "3. 重新启动本程序"
            )
            install_instructions.setTextFormat(Qt.TextFormat.RichText)
            install_instructions.setStyleSheet("color: #856404; margin: 5px 0;")
            install_instructions.setWordWrap(True)
            warning_layout.addWidget(install_instructions)
            
            # 按钮布局
            button_layout = QHBoxLayout()
            
            # 复制命令按钮
            copy_cmd_btn = QPushButton("📋 复制安装命令")
            copy_cmd_btn.clicked.connect(self.copy_install_command)
            copy_cmd_btn.setStyleSheet("""
                QPushButton {
                    background-color: #ffc107;
                    color: #212529;
                    padding: 5px 15px;
                    border: none;
                    border-radius: 3px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #e0a800;
                }
            """)
            button_layout.addWidget(copy_cmd_btn)
            
            # 尝试自动安装按钮
            auto_install_btn = QPushButton("🔧 尝试自动安装")
            auto_install_btn.clicked.connect(self.try_auto_install)
            auto_install_btn.setStyleSheet("""
                QPushButton {
                    background-color: #28a745;
                    color: white;
                    padding: 5px 15px;
                    border: none;
                    border-radius: 3px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #218838;
                }
            """)
            button_layout.addWidget(auto_install_btn)
            
            button_layout.addStretch()
            warning_layout.addLayout(button_layout)
            
            main_layout.addWidget(warning_widget)
        
        # 顶部工具栏
        toolbar_layout = QHBoxLayout()
        
        # 标题
        title_label = QLabel("🔍 相似照片查找")
        title_font = QFont()
        title_font.setPointSize(18)
        title_font.setBold(True)
        title_label.setFont(title_font)
        toolbar_layout.addWidget(title_label)
        
        toolbar_layout.addStretch()
        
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
        
        main_layout.addLayout(toolbar_layout)
        
        # 扫描设置组
        settings_group = QGroupBox("扫描设置")
        settings_layout = QHBoxLayout()
        
        # 相似度阈值
        settings_layout.addWidget(QLabel("相似度阈值:"))
        self.threshold_slider = QSlider(Qt.Orientation.Horizontal)
        self.threshold_slider.setMinimum(70)
        self.threshold_slider.setMaximum(100)
        self.threshold_slider.setValue(95)
        self.threshold_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.threshold_slider.setTickInterval(5)
        self.threshold_slider.valueChanged.connect(self.update_threshold_label)
        settings_layout.addWidget(self.threshold_slider)
        
        self.threshold_label = QLabel("95%")
        self.threshold_label.setMinimumWidth(40)
        settings_layout.addWidget(self.threshold_label)
        
        settings_layout.addStretch()
        
        # 开始扫描按钮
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
        settings_layout.addWidget(self.scan_btn)
        
        settings_group.setLayout(settings_layout)
        main_layout.addWidget(settings_group)
        
        # 进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        main_layout.addWidget(self.progress_bar)
        
        # 状态标签
        self.status_label = QLabel("请选择要扫描的目录")
        main_layout.addWidget(self.status_label)
        
        # 结果显示区域
        self.result_widget = QWidget()
        self.result_widget.setVisible(False)
        result_layout = QVBoxLayout(self.result_widget)
        
        # 结果统计
        self.result_info_label = QLabel()
        result_layout.addWidget(self.result_info_label)
        
        # 分割器
        splitter = QSplitter(Qt.Orientation.Horizontal)
        
        # 左侧：相似组列表
        group_widget = QWidget()
        group_layout = QVBoxLayout(group_widget)
        
        group_layout.addWidget(QLabel("相似照片组:"))
        
        self.group_list = QListWidget()
        self.group_list.currentRowChanged.connect(self.on_group_selected)
        group_layout.addWidget(self.group_list)
        
        # 批量操作按钮
        batch_layout = QHBoxLayout()
        
        self.select_all_btn = QPushButton("全选重复项")
        self.select_all_btn.clicked.connect(self.select_all_duplicates)
        batch_layout.addWidget(self.select_all_btn)
        
        self.delete_selected_btn = QPushButton("删除选中")
        self.delete_selected_btn.setStyleSheet("""
            QPushButton {
                background-color: #e74c3c;
                color: white;
                font-weight: bold;
                padding: 5px 10px;
                border-radius: 3px;
            }
        """)
        self.delete_selected_btn.clicked.connect(self.delete_selected)
        batch_layout.addWidget(self.delete_selected_btn)
        
        group_layout.addLayout(batch_layout)
        
        # 保留策略
        strategy_layout = QHBoxLayout()
        strategy_layout.addWidget(QLabel("保留策略:"))
        
        self.keep_strategy = QComboBox()
        self.keep_strategy.addItems(["保留最大的", "保留最早的", "保留最新的"])
        strategy_layout.addWidget(self.keep_strategy)
        
        self.auto_clean_btn = QPushButton("自动清理")
        self.auto_clean_btn.setToolTip("根据策略自动保留每组一张照片")
        self.auto_clean_btn.clicked.connect(self.auto_clean_duplicates)
        strategy_layout.addWidget(self.auto_clean_btn)
        
        group_layout.addLayout(strategy_layout)

        # 删除策略
        delete_mode_layout = QHBoxLayout()
        delete_mode_layout.addWidget(QLabel("处理方式:"))

        self.delete_mode_combo = QComboBox()
        self.delete_mode_combo.addItems(["移到系统回收站", "移动到待删除目录", "永久删除"])
        self.delete_mode_combo.currentIndexChanged.connect(self.update_delete_mode_options)
        delete_mode_layout.addWidget(self.delete_mode_combo)

        group_layout.addLayout(delete_mode_layout)

        quarantine_layout = QHBoxLayout()
        self.quarantine_dir_btn = QPushButton("待删除目录")
        self.quarantine_dir_btn.clicked.connect(self.select_quarantine_dir)
        quarantine_layout.addWidget(self.quarantine_dir_btn)

        self.quarantine_dir_label = QLabel("未选择")
        self.quarantine_dir_label.setWordWrap(True)
        self.quarantine_dir_label.setStyleSheet("color: #7f8c8d; font-size: 11px;")
        quarantine_layout.addWidget(self.quarantine_dir_label)

        group_layout.addLayout(quarantine_layout)

        self.quarantine_preserve_check = QCheckBox("保留子路径")
        self.quarantine_preserve_check.setChecked(True)
        self.quarantine_preserve_check.setToolTip("以当前扫描目录为根保留原有文件夹结构")
        group_layout.addWidget(self.quarantine_preserve_check)

        self.delete_mode_notice = QLabel()
        self.delete_mode_notice.setWordWrap(True)
        self.delete_mode_notice.setStyleSheet("color: #c0392b; font-size: 11px;")
        group_layout.addWidget(self.delete_mode_notice)
        self.update_delete_mode_options()
        
        splitter.addWidget(group_widget)
        
        # 右侧：照片显示区
        self.photo_scroll = QScrollArea()
        self.photo_widget = QWidget()
        self.photo_layout = QHBoxLayout(self.photo_widget)
        self.photo_layout.setSpacing(10)
        self.photo_scroll.setWidget(self.photo_widget)
        self.photo_scroll.setWidgetResizable(True)
        
        splitter.addWidget(self.photo_scroll)
        splitter.setSizes([300, 900])
        
        result_layout.addWidget(splitter)
        main_layout.addWidget(self.result_widget)
        
        # 底部按钮
        bottom_layout = QHBoxLayout()
        
        self.back_btn = QPushButton("返回主菜单")
        self.back_btn.clicked.connect(self.close)
        bottom_layout.addWidget(self.back_btn)
        
        bottom_layout.addStretch()
        
        main_layout.addLayout(bottom_layout)
        
    def update_threshold_label(self, value):
        """更新阈值标签"""
        self.threshold_label.setText(f"{value}%")
        
    def select_directory(self):
        """选择目录"""
        path = QFileDialog.getExistingDirectory(self, "选择要扫描的目录")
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
            self.scan_btn.setEnabled(True)
            self.result_widget.setVisible(False)

    def select_quarantine_dir(self):
        """选择待删除目录"""
        path = QFileDialog.getExistingDirectory(self, "选择待删除目录")
        if path:
            self.quarantine_dir = path
            self.quarantine_dir_label.setText(path)
            self.quarantine_dir_label.setStyleSheet("font-size: 11px; font-weight: bold;")

    def update_delete_mode_options(self):
        """根据处理方式更新相关选项。"""
        quarantine_enabled = self.delete_mode_combo.currentIndex() == 1
        self.quarantine_dir_btn.setEnabled(quarantine_enabled)
        self.quarantine_dir_label.setEnabled(quarantine_enabled)
        self.quarantine_preserve_check.setEnabled(quarantine_enabled)

        if self.delete_mode_combo.currentIndex() == 0 and not TRASH_SUPPORT_AVAILABLE:
            self.delete_mode_notice.setText("当前环境未安装 send2trash，系统回收站模式暂不可用。")
        elif quarantine_enabled:
            self.delete_mode_notice.setText("待删除目录适合保守清理，可在确认后再手动做最终删除。")
        else:
            self.delete_mode_notice.setText("")

    def _get_delete_options(self):
        """读取当前删除/转移策略。"""
        delete_mode_map = {
            0: 'trash',
            1: 'quarantine',
            2: 'permanent',
        }
        delete_mode = delete_mode_map[self.delete_mode_combo.currentIndex()]

        if delete_mode == 'trash' and not TRASH_SUPPORT_AVAILABLE:
            QMessageBox.warning(
                self,
                "回收站不可用",
                "当前环境未安装 send2trash，无法使用系统回收站。\n"
                "请安装完整依赖，或切换到“移动到待删除目录 / 永久删除”。"
            )
            return None

        quarantine_dir = getattr(self, 'quarantine_dir', '').strip()
        if delete_mode == 'quarantine' and not quarantine_dir:
            QMessageBox.information(self, "提示", "请先选择待删除目录")
            return None

        return {
            'delete_mode': delete_mode,
            'quarantine_dir': quarantine_dir or None,
            'preserve_relative': self.quarantine_preserve_check.isChecked(),
            'base_dir': self.current_path,
        }

    def _get_delete_action_label(self, delete_mode):
        """获取当前删除策略的文案。"""
        labels = {
            'trash': '移到系统回收站',
            'quarantine': '移动到待删除目录',
            'permanent': '永久删除',
        }
        return labels.get(delete_mode, '处理')

    def _build_delete_confirm_text(self, count, space_text, delete_mode, quarantine_dir=None):
        """构建确认提示文本。"""
        action_label = self._get_delete_action_label(delete_mode)
        lines = [f"将要{action_label} {count} 张照片"]

        if space_text:
            lines.append(f"预计释放空间: {space_text}")

        if delete_mode == 'trash':
            lines.append("文件将进入系统回收站/废纸篓，可在系统中恢复。")
        elif delete_mode == 'quarantine':
            lines.append("文件将从原位置移出，放入待删除目录。")
            if quarantine_dir:
                lines.append(f"待删除目录: {quarantine_dir}")
        else:
            lines.append("此操作将直接永久删除文件，无法恢复。")

        lines.append("确定继续吗？")
        return "\n".join(lines)

    def _show_delete_result(self, result):
        """展示处理结果。"""
        message_lines = [
            f"{result['action_label']}成功: {result['deleted_count']} 张照片",
            f"释放空间: {self.format_size(result['freed_space'])}",
        ]

        if result.get('failed_count', 0):
            message_lines.append(f"失败: {result['failed_count']} 张")
            failed_preview = "\n".join(
                f"{item['name']}: {item['error']}"
                for item in result['failed_files'][:5]
            )
            if failed_preview:
                message_lines.append("")
                message_lines.append(failed_preview)
            if result['failed_count'] > 5:
                message_lines.append("...")
            QMessageBox.warning(self, "处理完成（部分失败）", "\n".join(message_lines))
            return

        QMessageBox.information(self, "处理完成", "\n".join(message_lines))
            
    def start_scan(self):
        """开始扫描"""
        self.scan_btn.setEnabled(False)
        self.select_btn.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.result_widget.setVisible(False)
        self.group_list.clear()
        
        # 创建扫描线程
        self.scan_thread = ScanThread(
            self.processor,
            self.current_path,
            self.threshold_slider.value()
        )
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
        self.scan_results = result
        self.progress_bar.setVisible(False)
        self.scan_btn.setEnabled(True)
        self.select_btn.setEnabled(True)
        
        if result['total_groups'] > 0:
            # 显示结果
            self.result_widget.setVisible(True)
            
            # 更新统计信息
            info_text = f"扫描完成！共扫描 {result['total_scanned']} 张照片，"
            info_text += f"找到 {result['total_groups']} 组相似照片，"
            info_text += f"可释放空间: {self.format_size(result['potential_space_saved'])}"
            self.result_info_label.setText(info_text)
            
            # 填充组列表
            for i, group in enumerate(result['groups']):
                item_text = f"第 {i+1} 组 ({group['count']} 张照片)"
                item = QListWidgetItem(item_text)
                item.setData(Qt.ItemDataRole.UserRole, i)
                self.group_list.addItem(item)
                
            # 默认选中第一组
            if self.group_list.count() > 0:
                self.group_list.setCurrentRow(0)
        else:
            self.status_label.setText("未找到相似照片")
            
    def on_group_selected(self, index):
        """选择相似组"""
        if index < 0 or not self.scan_results:
            return
            
        # 清空当前显示
        for widget in self.photo_widgets:
            widget.deleteLater()
        self.photo_widgets.clear()
        
        # 显示选中组的照片
        group = self.scan_results['groups'][index]
        for i, image_info in enumerate(group['images']):
            photo_widget = PhotoThumbnail(image_info)
            self.photo_layout.addWidget(photo_widget)
            self.photo_widgets.append(photo_widget)
            
            # 第一张默认不选中（作为保留项）
            if i > 0:
                photo_widget.set_selected(True)
                
    def select_all_duplicates(self):
        """选择所有重复项（保留每组第一张）"""
        for i, widget in enumerate(self.photo_widgets):
            widget.set_selected(i > 0)
            
    def get_selected_images(self):
        """获取选中的图片"""
        selected = []
        for widget in self.photo_widgets:
            if widget.selected:
                selected.append(widget.image_info)
        return selected
        
    def delete_selected(self):
        """删除选中的照片"""
        selected = self.get_selected_images()
        if not selected:
            QMessageBox.information(self, "提示", "请先选择要删除的照片")
            return

        delete_options = self._get_delete_options()
        if not delete_options:
            return
            
        # 确认对话框
        reply = QMessageBox.question(
            self,
            "确认处理",
            self._build_delete_confirm_text(
                len(selected),
                self.format_size(sum(image['size'] for image in selected)),
                delete_options['delete_mode'],
                delete_options['quarantine_dir'],
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            result = self.processor.delete_images(selected, **delete_options)
            self._show_delete_result(result)
            if result['deleted_count'] > 0:
                self.result_widget.setVisible(False)
                self.group_list.clear()
                self.status_label.setText(f"{result['action_label']}完成，请重新扫描以刷新结果")
                
    def auto_clean_duplicates(self):
        """自动清理重复照片"""
        if not self.scan_results or self.scan_results['total_groups'] == 0:
            QMessageBox.information(self, "提示", "没有可清理的相似照片")
            return

        delete_options = self._get_delete_options()
        if not delete_options:
            return
            
        # 确认对话框
        strategy_map = {
            0: 'largest',
            1: 'oldest', 
            2: 'newest'
        }
        strategy = strategy_map[self.keep_strategy.currentIndex()]
        
        total_duplicates = sum(group['count'] - 1 for group in self.scan_results['groups'])
        
        reply = QMessageBox.question(
            self,
            "确认自动清理",
            f"将根据'{self.keep_strategy.currentText()}'策略清理重复照片\n\n"
            + self._build_delete_confirm_text(
                total_duplicates,
                self.format_size(self.scan_results['potential_space_saved']),
                delete_options['delete_mode'],
                delete_options['quarantine_dir'],
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            result = self.processor.delete_duplicates(
                self.scan_results['groups'],
                strategy,
                **delete_options,
            )
            self._show_delete_result(result)
            
            # 重新扫描或清空结果
            self.result_widget.setVisible(False)
            self.group_list.clear()
            self.status_label.setText(f"{result['action_label']}完成，可以重新扫描")
            
    def format_size(self, size):
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size < 1024.0:
                return f"{size:.2f} {unit}"
            size /= 1024.0
        return f"{size:.2f} PB"
        
    def closeEvent(self, event):
        """关闭事件"""
        # 停止扫描
        if hasattr(self, 'scan_thread') and self.scan_thread.isRunning():
            self.processor.stop_scanning()
            self.scan_thread.wait()
        self.finished.emit()
        event.accept()

    def copy_install_command(self):
        """复制安装命令"""
        command = "pip install imagehash"
        clipboard = QApplication.clipboard()
        clipboard.setText(command)
        QMessageBox.information(self, "复制成功", f"安装命令已复制到剪贴板：\n{command}")
        
    def try_auto_install(self):
        """尝试自动安装imagehash"""
        reply = QMessageBox.question(
            self,
            "确认安装",
            "将尝试自动安装 imagehash 库。\n"
            "这需要您的系统已正确安装 Python 和 pip。\n\n"
            "是否继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            try:
                # 创建进度对话框
                progress_msg = QMessageBox(self)
                progress_msg.setWindowTitle("正在安装")
                progress_msg.setText("正在安装 imagehash，请稍候...")
                progress_msg.setStandardButtons(QMessageBox.StandardButton.NoButton)
                progress_msg.show()
                QApplication.processEvents()
                
                # 尝试使用不同的pip命令
                commands = [
                    [sys.executable, "-m", "pip", "install", "imagehash"],
                    ["pip", "install", "imagehash"],
                    ["pip3", "install", "imagehash"],
                    ["python", "-m", "pip", "install", "imagehash"],
                    ["python3", "-m", "pip", "install", "imagehash"]
                ]
                
                success = False
                last_error = None
                
                for cmd in commands:
                    try:
                        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
                        success = True
                        break
                    except Exception as e:
                        last_error = str(e)
                        continue
                
                progress_msg.close()
                
                if success:
                    QMessageBox.information(
                        self, 
                        "安装成功", 
                        "imagehash 安装成功！\n"
                        "请重新启动程序以加载新安装的库。"
                    )
                    # 提供重启按钮
                    restart_reply = QMessageBox.question(
                        self,
                        "重启程序",
                        "是否立即重启程序？",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                    )
                    if restart_reply == QMessageBox.StandardButton.Yes:
                        QApplication.quit()
                        os.execl(sys.executable, sys.executable, *sys.argv)
                else:
                    QMessageBox.warning(
                        self, 
                        "安装失败", 
                        f"无法自动安装 imagehash。\n\n"
                        f"错误信息：{last_error}\n\n"
                        f"请手动打开命令提示符并运行：\n"
                        f"pip install imagehash"
                    )
            except Exception as e:
                QMessageBox.critical(
                    self, 
                    "安装出错", 
                    f"安装过程中发生错误：\n{str(e)}\n\n"
                    f"请手动安装 imagehash。"
                )
