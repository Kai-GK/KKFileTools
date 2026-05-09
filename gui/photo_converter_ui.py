# -*- coding: utf-8 -*-
"""
照片转码压缩界面
"""
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QFileDialog, QTableWidget, QTableWidgetItem, QCheckBox,
    QComboBox, QSpinBox, QGroupBox, QSlider, QLineEdit,
    QMessageBox, QProgressBar, QAbstractItemView, QHeaderView,
    QDialog, QDialogButtonBox, QGridLayout, QTextEdit, QDoubleSpinBox,
    QTabWidget, QMenu, QApplication, QInputDialog
)
from PyQt6.QtCore import Qt, pyqtSignal, QThread, QUrl, QRunnable, QThreadPool, QObject
from PyQt6.QtGui import QFont, QIcon, QAction, QDesktopServices
from core.photo_converter import PhotoConverter
import os
import json
import subprocess
import platform
import math

# 检查rawpy是否可用
try:
    import rawpy
    RAWPY_AVAILABLE = True
except ImportError:
    RAWPY_AVAILABLE = False

class _DimensionSignals(QObject):
    """尺寸读取完成后的信号载体。"""
    done = pyqtSignal(str, str)  # (file_path, dimensions_text)


class _DimensionWorker(QRunnable):
    """在线程池中异步读取单个文件尺寸。"""

    def __init__(self, file_path, raw_available, size_source, signals):
        super().__init__()
        self.file_path = file_path
        self.raw_available = raw_available
        self.size_source = size_source
        self.signals = signals
        self.setAutoDelete(True)

    def run(self):
        file_ext = os.path.splitext(self.file_path)[1].lower()
        dimensions = "未知"
        try:
            raw_exts = {'.dng', '.cr2', '.nef', '.arw', '.orf', '.rw2', '.cr3', '.raf'}
            if file_ext in raw_exts:
                if self.size_source == 1 and self.raw_available:
                    import rawpy
                    with rawpy.imread(self.file_path) as raw:
                        if hasattr(raw, 'sizes'):
                            dimensions = f"{raw.sizes.raw_width}×{raw.sizes.raw_height}"
                else:
                    try:
                        from PIL import Image
                        with Image.open(self.file_path) as img:
                            dimensions = f"{img.width}×{img.height}"
                    except Exception:
                        if self.raw_available:
                            import rawpy
                            with rawpy.imread(self.file_path) as raw:
                                if hasattr(raw, 'sizes'):
                                    dimensions = f"{raw.sizes.iwidth}×{raw.sizes.iheight}"
            else:
                from PIL import Image
                with Image.open(self.file_path) as img:
                    dimensions = f"{img.width}×{img.height}"
        except Exception:
            pass
        self.signals.done.emit(self.file_path, dimensions)


class ConvertThread(QThread):
    """转换线程"""
    progress = pyqtSignal(int)
    message = pyqtSignal(str)
    result_ready = pyqtSignal(dict)
    
    def __init__(self, converter, files, options):
        super().__init__()
        self.converter = converter
        self.files = files
        self.options = options
        
    def run(self):
        """运行转换"""
        self.converter.convert_photos(
            self.files,
            self.options,
            progress_callback=self.progress.emit,
            message_callback=self.message.emit
        )
        
        # 收集结果
        result = {
            'success': len(self.converter.processed_files),
            'failed': len(self.converter.errors),
            'skipped': self.converter.skipped_count + self.options.get('pre_skipped_count', 0),
            'processed_inputs': [f['input'] for f in self.converter.processed_files],
            'total_input_size': sum(f['original_size'] for f in self.converter.processed_files),
            'total_output_size': sum(f['output_size'] for f in self.converter.processed_files)
        }
        
        self.result_ready.emit(result)

class RawProcessingDialog(QDialog):
    """RAW处理参数配置对话框"""
    
    # 预览更新信号
    preview_requested = pyqtSignal(dict)
    
    def __init__(self, parent=None, camera_model=None, current_file=None):
        super().__init__(parent)
        self.camera_model = camera_model
        self.current_file = current_file
        self.init_ui()
        
    def init_ui(self):
        self.setWindowTitle("RAW处理参数配置")
        self.setModal(True)
        self.resize(800, 900)
        
        # 主布局
        main_layout = QVBoxLayout()
        
        # 相机信息栏
        if self.camera_model or self.current_file:
            info_group = QGroupBox("文件信息")
            info_layout = QVBoxLayout()
            
            if self.camera_model:
                model_label = QLabel(f"相机型号: {self.camera_model}")
                model_label.setStyleSheet("font-weight: bold;")
                info_layout.addWidget(model_label)
            
            if self.current_file:
                file_label = QLabel(f"文件: {os.path.basename(self.current_file)}")
                info_layout.addWidget(file_label)
            
            info_group.setLayout(info_layout)
            main_layout.addWidget(info_group)
        
        # 创建标签页
        tab_widget = QTabWidget()
        
        # 基础设置标签页
        basic_tab = QWidget()
        basic_layout = QVBoxLayout()
        
        # 预设选择
        preset_group = QGroupBox("预设")
        preset_layout = QHBoxLayout()
        
        preset_layout.addWidget(QLabel("选择预设:"))
        self.preset_combo = QComboBox()
        
        # 添加相机型号预设
        from core.photo_converter import CAMERA_PRESETS, get_camera_preset
        
        # 获取当前文件的相机预设
        current_preset_name = "Default"
        if self.camera_model:
            # 查找匹配的预设
            for preset_name, preset_data in CAMERA_PRESETS.items():
                if preset_name != "Default":  # 跳过默认预设
                    test_preset = get_camera_preset(self.camera_model)
                    if test_preset == preset_data:
                        current_preset_name = preset_name
                        break
        
        # 添加相机预设选项
        camera_presets = []
        for preset_name in CAMERA_PRESETS.keys():
            if preset_name != "Default":
                camera_presets.append(preset_name)
        
        # 排序并添加到下拉框
        camera_presets.sort()
        
        # 首先添加当前相机预设（如果有）
        if current_preset_name != "Default":
            self.preset_combo.addItem(f"✓ {current_preset_name} (当前相机)")
        
        # 添加分隔符
        self.preset_combo.insertSeparator(self.preset_combo.count())
        
        # 添加通用预设
        self.preset_combo.addItems([
            "相机默认", "自然", "鲜艳", "人像", "风景", 
            "黑白", "高对比度", "低对比度"
        ])
        
        # 添加分隔符
        self.preset_combo.insertSeparator(self.preset_combo.count())
        
        # 添加所有相机预设
        self.preset_combo.addItem("--- 相机型号预设 ---")
        for preset in camera_presets:
            if preset != current_preset_name:  # 避免重复
                self.preset_combo.addItem(preset)
        
        # 添加自定义选项
        self.preset_combo.insertSeparator(self.preset_combo.count())
        self.preset_combo.addItem("自定义")
        
        self.preset_combo.currentTextChanged.connect(self.load_preset)
        preset_layout.addWidget(self.preset_combo)
        
        self.save_preset_btn = QPushButton("保存当前设置为预设")
        self.save_preset_btn.clicked.connect(self.save_preset)
        preset_layout.addWidget(self.save_preset_btn)
        
        preset_group.setLayout(preset_layout)
        basic_layout.addWidget(preset_group)
        
        # 曝光设置
        exposure_group = QGroupBox("曝光")
        exposure_layout = QGridLayout()
        
        # 曝光补偿
        exposure_layout.addWidget(QLabel("曝光补偿:"), 0, 0)
        self.exposure_slider = QSlider(Qt.Orientation.Horizontal)
        self.exposure_slider.setRange(-300, 300)
        self.exposure_slider.setValue(0)
        self.exposure_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.exposure_slider.setTickInterval(100)
        exposure_layout.addWidget(self.exposure_slider, 0, 1)
        
        self.exposure_spin = QDoubleSpinBox()
        self.exposure_spin.setRange(-3.0, 3.0)
        self.exposure_spin.setValue(0.0)
        self.exposure_spin.setSingleStep(0.1)
        self.exposure_spin.setDecimals(1)
        self.exposure_spin.setSuffix(" EV")
        exposure_layout.addWidget(self.exposure_spin, 0, 2)
        
        # 连接滑块和数值框
        self.exposure_slider.valueChanged.connect(lambda v: self.exposure_spin.setValue(v / 100.0))
        self.exposure_spin.valueChanged.connect(lambda v: self.exposure_slider.setValue(int(v * 100)))
        
        # 高光
        exposure_layout.addWidget(QLabel("高光:"), 1, 0)
        self.highlight_slider = QSlider(Qt.Orientation.Horizontal)
        self.highlight_slider.setRange(-100, 100)
        self.highlight_slider.setValue(0)
        self.highlight_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.highlight_slider.setTickInterval(50)
        exposure_layout.addWidget(self.highlight_slider, 1, 1)
        
        self.highlight_spin = QSpinBox()
        self.highlight_spin.setRange(-100, 100)
        self.highlight_spin.setValue(0)
        exposure_layout.addWidget(self.highlight_spin, 1, 2)
        
        self.highlight_slider.valueChanged.connect(self.highlight_spin.setValue)
        self.highlight_spin.valueChanged.connect(self.highlight_slider.setValue)
        
        # 阴影
        exposure_layout.addWidget(QLabel("阴影:"), 2, 0)
        self.shadow_slider = QSlider(Qt.Orientation.Horizontal)
        self.shadow_slider.setRange(-100, 100)
        self.shadow_slider.setValue(0)
        self.shadow_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.shadow_slider.setTickInterval(50)
        exposure_layout.addWidget(self.shadow_slider, 2, 1)
        
        self.shadow_spin = QSpinBox()
        self.shadow_spin.setRange(-100, 100)
        self.shadow_spin.setValue(0)
        exposure_layout.addWidget(self.shadow_spin, 2, 2)
        
        self.shadow_slider.valueChanged.connect(self.shadow_spin.setValue)
        self.shadow_spin.valueChanged.connect(self.shadow_slider.setValue)
        
        # 亮度
        exposure_layout.addWidget(QLabel("亮度:"), 3, 0)
        self.brightness_slider = QSlider(Qt.Orientation.Horizontal)
        self.brightness_slider.setRange(50, 150)
        self.brightness_slider.setValue(100)
        self.brightness_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.brightness_slider.setTickInterval(25)
        exposure_layout.addWidget(self.brightness_slider, 3, 1)
        
        self.brightness_spin = QSpinBox()
        self.brightness_spin.setRange(50, 150)
        self.brightness_spin.setValue(100)
        self.brightness_spin.setSuffix("%")
        exposure_layout.addWidget(self.brightness_spin, 3, 2)
        
        self.brightness_slider.valueChanged.connect(self.brightness_spin.setValue)
        self.brightness_spin.valueChanged.connect(self.brightness_slider.setValue)
        
        exposure_group.setLayout(exposure_layout)
        basic_layout.addWidget(exposure_group)
        
        # 白平衡设置
        wb_group = QGroupBox("白平衡")
        wb_layout = QGridLayout()
        
        # 白平衡模式
        wb_layout.addWidget(QLabel("模式:"), 0, 0)
        self.wb_mode_combo = QComboBox()
        self.wb_mode_combo.addItems([
            "相机设置", "自动", "日光", "阴天", "阴影", 
            "钨丝灯", "荧光灯", "闪光灯", "自定义"
        ])
        self.wb_mode_combo.currentTextChanged.connect(self.on_wb_mode_changed)
        wb_layout.addWidget(self.wb_mode_combo, 0, 1, 1, 2)
        
        # 色温
        wb_layout.addWidget(QLabel("色温:"), 1, 0)
        self.temp_slider = QSlider(Qt.Orientation.Horizontal)
        self.temp_slider.setRange(2000, 10000)
        self.temp_slider.setValue(5500)
        self.temp_slider.setEnabled(False)
        wb_layout.addWidget(self.temp_slider, 1, 1)
        
        self.temp_spin = QSpinBox()
        self.temp_spin.setRange(2000, 10000)
        self.temp_spin.setValue(5500)
        self.temp_spin.setSuffix(" K")
        self.temp_spin.setEnabled(False)
        wb_layout.addWidget(self.temp_spin, 1, 2)
        
        self.temp_slider.valueChanged.connect(self.temp_spin.setValue)
        self.temp_spin.valueChanged.connect(self.temp_slider.setValue)
        
        # 色调
        wb_layout.addWidget(QLabel("色调:"), 2, 0)
        self.tint_slider = QSlider(Qt.Orientation.Horizontal)
        self.tint_slider.setRange(-50, 50)
        self.tint_slider.setValue(0)
        self.tint_slider.setEnabled(False)
        wb_layout.addWidget(self.tint_slider, 2, 1)
        
        self.tint_spin = QSpinBox()
        self.tint_spin.setRange(-50, 50)
        self.tint_spin.setValue(0)
        self.tint_spin.setEnabled(False)
        wb_layout.addWidget(self.tint_spin, 2, 2)
        
        self.tint_slider.valueChanged.connect(self.tint_spin.setValue)
        self.tint_spin.valueChanged.connect(self.tint_slider.setValue)
        
        wb_group.setLayout(wb_layout)
        basic_layout.addWidget(wb_group)
        
        basic_tab.setLayout(basic_layout)
        tab_widget.addTab(basic_tab, "基础调整")
        
        # 高级设置标签页
        advanced_tab = QWidget()
        advanced_layout = QVBoxLayout()
        
        # 色彩设置
        color_group = QGroupBox("色彩")
        color_layout = QGridLayout()
        
        # 饱和度
        color_layout.addWidget(QLabel("饱和度:"), 0, 0)
        self.saturation_slider = QSlider(Qt.Orientation.Horizontal)
        self.saturation_slider.setRange(0, 200)
        self.saturation_slider.setValue(100)
        color_layout.addWidget(self.saturation_slider, 0, 1)
        
        self.saturation_spin = QSpinBox()
        self.saturation_spin.setRange(0, 200)
        self.saturation_spin.setValue(100)
        self.saturation_spin.setSuffix("%")
        color_layout.addWidget(self.saturation_spin, 0, 2)
        
        self.saturation_slider.valueChanged.connect(self.saturation_spin.setValue)
        self.saturation_spin.valueChanged.connect(self.saturation_slider.setValue)
        
        # 自然饱和度
        color_layout.addWidget(QLabel("自然饱和度:"), 1, 0)
        self.vibrance_slider = QSlider(Qt.Orientation.Horizontal)
        self.vibrance_slider.setRange(0, 200)
        self.vibrance_slider.setValue(100)
        color_layout.addWidget(self.vibrance_slider, 1, 1)
        
        self.vibrance_spin = QSpinBox()
        self.vibrance_spin.setRange(0, 200)
        self.vibrance_spin.setValue(100)
        self.vibrance_spin.setSuffix("%")
        color_layout.addWidget(self.vibrance_spin, 1, 2)
        
        self.vibrance_slider.valueChanged.connect(self.vibrance_spin.setValue)
        self.vibrance_spin.valueChanged.connect(self.vibrance_slider.setValue)
        
        color_group.setLayout(color_layout)
        advanced_layout.addWidget(color_group)
        
        # 曲线设置
        curve_group = QGroupBox("色调曲线")
        curve_layout = QGridLayout()
        
        # 对比度
        curve_layout.addWidget(QLabel("对比度:"), 0, 0)
        self.contrast_slider = QSlider(Qt.Orientation.Horizontal)
        self.contrast_slider.setRange(50, 150)
        self.contrast_slider.setValue(100)
        curve_layout.addWidget(self.contrast_slider, 0, 1)
        
        self.contrast_spin = QSpinBox()
        self.contrast_spin.setRange(50, 150)
        self.contrast_spin.setValue(100)
        self.contrast_spin.setSuffix("%")
        curve_layout.addWidget(self.contrast_spin, 0, 2)
        
        self.contrast_slider.valueChanged.connect(self.contrast_spin.setValue)
        self.contrast_spin.valueChanged.connect(self.contrast_slider.setValue)
        
        # 清晰度
        curve_layout.addWidget(QLabel("清晰度:"), 1, 0)
        self.clarity_slider = QSlider(Qt.Orientation.Horizontal)
        self.clarity_slider.setRange(-100, 100)
        self.clarity_slider.setValue(0)
        curve_layout.addWidget(self.clarity_slider, 1, 1)
        
        self.clarity_spin = QSpinBox()
        self.clarity_spin.setRange(-100, 100)
        self.clarity_spin.setValue(0)
        curve_layout.addWidget(self.clarity_spin, 1, 2)
        
        self.clarity_slider.valueChanged.connect(self.clarity_spin.setValue)
        self.clarity_spin.valueChanged.connect(self.clarity_slider.setValue)
        
        curve_group.setLayout(curve_layout)
        advanced_layout.addWidget(curve_group)
        
        # 降噪设置
        noise_group = QGroupBox("降噪与锐化")
        noise_layout = QGridLayout()
        
        # 亮度降噪
        noise_layout.addWidget(QLabel("亮度降噪:"), 0, 0)
        self.luminance_noise_slider = QSlider(Qt.Orientation.Horizontal)
        self.luminance_noise_slider.setRange(0, 100)
        self.luminance_noise_slider.setValue(0)
        noise_layout.addWidget(self.luminance_noise_slider, 0, 1)
        
        self.luminance_noise_spin = QSpinBox()
        self.luminance_noise_spin.setRange(0, 100)
        self.luminance_noise_spin.setValue(0)
        noise_layout.addWidget(self.luminance_noise_spin, 0, 2)
        
        self.luminance_noise_slider.valueChanged.connect(self.luminance_noise_spin.setValue)
        self.luminance_noise_spin.valueChanged.connect(self.luminance_noise_slider.setValue)
        
        # 色彩降噪
        noise_layout.addWidget(QLabel("色彩降噪:"), 1, 0)
        self.color_noise_slider = QSlider(Qt.Orientation.Horizontal)
        self.color_noise_slider.setRange(0, 100)
        self.color_noise_slider.setValue(25)
        noise_layout.addWidget(self.color_noise_slider, 1, 1)
        
        self.color_noise_spin = QSpinBox()
        self.color_noise_spin.setRange(0, 100)
        self.color_noise_spin.setValue(25)
        noise_layout.addWidget(self.color_noise_spin, 1, 2)
        
        self.color_noise_slider.valueChanged.connect(self.color_noise_spin.setValue)
        self.color_noise_spin.valueChanged.connect(self.color_noise_slider.setValue)
        
        # 锐化
        noise_layout.addWidget(QLabel("锐化:"), 2, 0)
        self.sharpening_slider = QSlider(Qt.Orientation.Horizontal)
        self.sharpening_slider.setRange(0, 100)
        self.sharpening_slider.setValue(40)
        noise_layout.addWidget(self.sharpening_slider, 2, 1)
        
        self.sharpening_spin = QSpinBox()
        self.sharpening_spin.setRange(0, 100)
        self.sharpening_spin.setValue(40)
        noise_layout.addWidget(self.sharpening_spin, 2, 2)
        
        self.sharpening_slider.valueChanged.connect(self.sharpening_spin.setValue)
        self.sharpening_spin.valueChanged.connect(self.sharpening_slider.setValue)
        
        noise_group.setLayout(noise_layout)
        advanced_layout.addWidget(noise_group)
        
        advanced_tab.setLayout(advanced_layout)
        tab_widget.addTab(advanced_tab, "高级调整")
        
        # 技术设置标签页
        technical_tab = QWidget()
        technical_layout = QVBoxLayout()
        
        # 处理选项
        process_group = QGroupBox("处理选项")
        process_layout = QGridLayout()
        
        # 去马赛克算法
        process_layout.addWidget(QLabel("去马赛克算法:"), 0, 0)
        self.demosaic_combo = QComboBox()
        self.demosaic_combo.addItems([
            "AHD (自适应同质导向)", 
            "DCB (DCB插值)", 
            "VNG (变数梯度)", 
            "PPG (分段多项式)", 
            "LINEAR (线性)"
        ])
        process_layout.addWidget(self.demosaic_combo, 0, 1)
        
        # 色彩空间
        process_layout.addWidget(QLabel("输出色彩空间:"), 1, 0)
        self.colorspace_combo = QComboBox()
        self.colorspace_combo.addItems(["sRGB", "Adobe RGB", "ProPhoto RGB"])
        process_layout.addWidget(self.colorspace_combo, 1, 1)
        
        # 位深度
        process_layout.addWidget(QLabel("输出位深度:"), 2, 0)
        self.bit_depth_combo = QComboBox()
        self.bit_depth_combo.addItems(["8位", "16位"])
        process_layout.addWidget(self.bit_depth_combo, 2, 1)
        
        process_group.setLayout(process_layout)
        technical_layout.addWidget(process_group)
        
        # 尺寸读取选项
        size_group = QGroupBox("尺寸读取选项")
        size_layout = QVBoxLayout()
        
        size_info_label = QLabel("选择在文件列表中显示的尺寸信息：")
        size_layout.addWidget(size_info_label)
        
        self.size_source_combo = QComboBox()
        self.size_source_combo.addItems([
            "预览尺寸 (与系统文件管理器一致)",
            "原始传感器尺寸",
            "输出尺寸"
        ])
        self.size_source_combo.setCurrentIndex(0)  # 默认选择预览尺寸
        size_layout.addWidget(self.size_source_combo)
        
        size_hint_label = QLabel("提示：预览尺寸通常是内嵌的JPEG预览图尺寸")
        size_hint_label.setStyleSheet("color: gray; font-size: 10px;")
        size_layout.addWidget(size_hint_label)
        
        size_group.setLayout(size_layout)
        technical_layout.addWidget(size_group)
        
        # 性能选项
        performance_group = QGroupBox("性能选项")
        performance_layout = QVBoxLayout()
        
        self.half_size_check = QCheckBox("使用半尺寸处理 (更快但质量较低)")
        performance_layout.addWidget(self.half_size_check)
        
        self.fast_load_check = QCheckBox("快速加载模式")
        self.fast_load_check.setEnabled(False)
        self.fast_load_check.setToolTip("当前 rawpy 后端未提供可稳定映射的快速加载参数，因此此选项暂未启用。")
        performance_layout.addWidget(self.fast_load_check)
        
        self.use_camera_matrix_check = QCheckBox("使用相机色彩矩阵")
        self.use_camera_matrix_check.setChecked(True)
        self.use_camera_matrix_check.setEnabled(False)
        self.use_camera_matrix_check.setToolTip("当前 rawpy 后端未暴露独立的相机色彩矩阵开关，因此此选项暂未启用。")
        performance_layout.addWidget(self.use_camera_matrix_check)

        performance_note = QLabel("说明：未启用的技术选项会在后端具备稳定支持后再开放。")
        performance_note.setStyleSheet("color: gray; font-size: 10px;")
        performance_layout.addWidget(performance_note)
        
        performance_group.setLayout(performance_layout)
        technical_layout.addWidget(performance_group)
        
        technical_tab.setLayout(technical_layout)
        tab_widget.addTab(technical_tab, "技术设置")
        
        main_layout.addWidget(tab_widget)
        
        # 底部按钮
        button_layout = QHBoxLayout()
        
        # 预览按钮
        if self.current_file and RAWPY_AVAILABLE:
            self.preview_btn = QPushButton("预览功能开发中")
            self.preview_btn.setEnabled(False)
            self.preview_btn.setToolTip("为确保稳定性，当前版本暂不提供对话框内预览。保存参数后可直接用于转换。")
            button_layout.addWidget(self.preview_btn)
        
        # 重置按钮
        self.reset_btn = QPushButton("重置为默认值")
        self.reset_btn.clicked.connect(self.reset_to_defaults)
        button_layout.addWidget(self.reset_btn)
        
        button_layout.addStretch()
        
        # 确定/取消按钮
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | 
            QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        button_layout.addWidget(buttons)
        
        main_layout.addLayout(button_layout)
        self.setLayout(main_layout)
        
        # 加载相机默认设置
        self.load_camera_defaults()
    
    def load_preset(self, preset_name):
        """加载预设"""
        presets = {
            "相机默认": {
                "exposure": 0,
                "highlight": 0,
                "shadow": 0,
                "brightness": 100,
                "wb_mode": "相机设置",
                "temp": 5500,
                "tint": 0,
                "saturation": 100,
                "vibrance": 100,
                "contrast": 100,
                "clarity": 0
            },
            "自然": {
                "exposure": 0,
                "highlight": -10,
                "shadow": 10,
                "brightness": 100,
                "wb_mode": "自动",
                "temp": 5500,
                "tint": 0,
                "saturation": 95,
                "vibrance": 100,
                "contrast": 95,
                "clarity": 10
            },
            "鲜艳": {
                "exposure": 0.2,
                "highlight": -20,
                "shadow": 20,
                "brightness": 105,
                "wb_mode": "日光",
                "temp": 5500,
                "tint": 0,
                "saturation": 115,
                "vibrance": 120,
                "contrast": 110,
                "clarity": 20
            },
            "人像": {
                "exposure": 0.3,
                "highlight": -15,
                "shadow": 25,
                "brightness": 102,
                "wb_mode": "阴天",
                "temp": 6500,
                "tint": 5,
                "saturation": 95,
                "vibrance": 105,
                "contrast": 95,
                "clarity": -10
            },
            "风景": {
                "exposure": 0,
                "highlight": -25,
                "shadow": 15,
                "brightness": 100,
                "wb_mode": "日光",
                "temp": 5500,
                "tint": -5,
                "saturation": 110,
                "vibrance": 115,
                "contrast": 105,
                "clarity": 30
            },
            "黑白": {
                "exposure": 0,
                "highlight": -10,
                "shadow": 10,
                "brightness": 100,
                "wb_mode": "自动",
                "temp": 5500,
                "tint": 0,
                "saturation": 0,
                "vibrance": 0,
                "contrast": 115,
                "clarity": 25
            },
            "高对比度": {
                "exposure": 0,
                "highlight": -30,
                "shadow": -20,
                "brightness": 100,
                "wb_mode": "相机设置",
                "temp": 5500,
                "tint": 0,
                "saturation": 105,
                "vibrance": 110,
                "contrast": 125,
                "clarity": 15
            },
            "低对比度": {
                "exposure": 0,
                "highlight": 20,
                "shadow": 30,
                "brightness": 100,
                "wb_mode": "相机设置",
                "temp": 5500,
                "tint": 0,
                "saturation": 90,
                "vibrance": 95,
                "contrast": 80,
                "clarity": -5
            }
        }
        
        # 先处理特殊格式的预设名称
        display_name = preset_name
        if preset_name.startswith("✓ "):
            # 提取实际预设名称
            preset_name = preset_name.split(" (")[0][2:]  # 去掉 "✓ " 前缀
        
        # 检查是否是相机型号预设
        from core.photo_converter import CAMERA_PRESETS
        if preset_name in CAMERA_PRESETS and preset_name != "--- 相机型号预设 ---":
            # 加载相机预设
            camera_preset = CAMERA_PRESETS[preset_name]
            
            # 应用相机预设参数
            # 曝光相关
            exp_shift = camera_preset.get('exp_shift', 1.0)
            # 将倍数转换为EV值 (2^EV = exp_shift)
            import math
            ev_value = math.log2(exp_shift) if exp_shift > 0 else 0
            self.exposure_slider.setValue(int(ev_value * 100))
            
            # 亮度
            self.brightness_slider.setValue(int(camera_preset.get('bright', 1.0) * 100))
            
            # 白平衡
            if camera_preset.get('use_camera_wb', True):
                self.wb_mode_combo.setCurrentText("相机设置")
            elif camera_preset.get('use_auto_wb', False):
                self.wb_mode_combo.setCurrentText("自动")
            
            # 高光保护
            exp_preserve = camera_preset.get('exp_preserve_highlights', 0.0)
            self.highlight_slider.setValue(int(-exp_preserve * 100))
            
            # 伽马值转换为对比度
            gamma_val = camera_preset.get('gamma', (2.222, 4.5))[0]
            # gamma越小，对比度越高
            contrast = int(100 * (2.222 / gamma_val))
            self.contrast_slider.setValue(contrast)
            
            # 降噪
            noise_level = camera_preset.get('fbdd_noise_reduction', 'Full')
            if noise_level == 'Off':
                self.luminance_noise_slider.setValue(0)
                self.color_noise_slider.setValue(0)
            elif noise_level == 'Light':
                self.luminance_noise_slider.setValue(10)
                self.color_noise_slider.setValue(25)
            else:  # Full
                self.luminance_noise_slider.setValue(25)
                self.color_noise_slider.setValue(50)
            
            # 去马赛克算法
            demosaic = camera_preset.get('demosaic_algorithm', 'AHD')
            demosaic_map = {
                'AHD': 'AHD (自适应同质导向)',
                'DCB': 'DCB (DCB插值)',
                'VNG': 'VNG (变数梯度)',
                'PPG': 'PPG (分段多项式)',
                'LINEAR': 'LINEAR (线性)'
            }
            self.demosaic_combo.setCurrentText(demosaic_map.get(demosaic, 'AHD (自适应同质导向)'))
            
            # 半尺寸处理
            self.half_size_check.setChecked(camera_preset.get('half_size', False))
            
            # 中值滤波
            median_passes = camera_preset.get('median_filter_passes', 0)
            self.color_noise_slider.setValue(median_passes * 25)
            
            # 设置其他参数为默认值（相机预设通常只调整曝光和色彩）
            self.shadow_slider.setValue(0)
            self.saturation_slider.setValue(100)
            self.vibrance_slider.setValue(100)
            self.clarity_slider.setValue(0)
            self.sharpening_slider.setValue(40)
            
            return
        
        if preset_name in presets:
            preset = presets[preset_name]
            # 设置曝光值（转换为整数）
            self.exposure_slider.setValue(int(preset["exposure"] * 100))
            self.highlight_slider.setValue(preset["highlight"])
            self.shadow_slider.setValue(preset["shadow"])
            self.brightness_slider.setValue(preset["brightness"])
            self.wb_mode_combo.setCurrentText(preset["wb_mode"])
            self.temp_slider.setValue(preset["temp"])
            self.tint_slider.setValue(preset["tint"])
            self.saturation_slider.setValue(preset["saturation"])
            self.vibrance_slider.setValue(preset["vibrance"])
            self.contrast_slider.setValue(preset["contrast"])
            self.clarity_slider.setValue(preset["clarity"])
        
        # 如果选择的是"自定义"，不做任何改变
        if preset_name == "自定义":
            pass
    
    def save_preset(self):
        """保存预设"""
        # 这里可以实现保存自定义预设的功能
        QMessageBox.information(self, "保存预设", "预设保存功能将在后续版本中实现")
    
    def preview(self):
        """预览效果"""
        if self.current_file:
            QMessageBox.information(
                self,
                "预览暂未启用",
                "为确保稳定性，当前版本暂不提供窗口内预览。\n请保存参数后直接执行转换。"
            )
    
    def reset_to_defaults(self):
        """重置为默认值"""
        self.exposure_slider.setValue(0)
        self.highlight_slider.setValue(0)
        self.shadow_slider.setValue(0)
        self.brightness_slider.setValue(100)
        self.wb_mode_combo.setCurrentText("相机设置")
        self.temp_slider.setValue(5500)
        self.tint_slider.setValue(0)
        self.saturation_slider.setValue(100)
        self.vibrance_slider.setValue(100)
        self.contrast_slider.setValue(100)
        self.clarity_slider.setValue(0)
    
    def load_camera_defaults(self):
        """加载相机默认设置"""
        # 这里可以添加代码从相机获取默认设置
        pass
    
    def on_wb_mode_changed(self, mode):
        """白平衡模式改变时的处理"""
        # 自定义模式时启用色温和色调调整
        is_custom = (mode == "自定义")
        self.temp_slider.setEnabled(is_custom)
        self.temp_spin.setEnabled(is_custom)
        self.tint_slider.setEnabled(is_custom)
        self.tint_spin.setEnabled(is_custom)
        
        # 根据预设白平衡模式设置默认值
        wb_presets = {
            "日光": (5500, 0),
            "阴天": (6500, 0),
            "阴影": (7500, 0),
            "钨丝灯": (2850, 0),
            "荧光灯": (4200, 5),
            "闪光灯": (5500, 0)
        }
        
        if mode in wb_presets and is_custom:
            temp, tint = wb_presets[mode]
            self.temp_slider.setValue(temp)
            self.tint_slider.setValue(tint)
    
    def get_params(self):
        """获取所有参数"""
        params = {}
        
        # 基础参数 - 转换为rawpy需要的格式
        exposure = self.exposure_spin.value()
        params['exp_shift'] = 2.0 ** exposure  # 曝光补偿转换为倍数
        
        # 亮度调整
        params['bright'] = self.brightness_spin.value() / 100.0
        
        # 白平衡
        wb_mode = self.wb_mode_combo.currentText()
        if wb_mode == "相机设置":
            params['use_camera_wb'] = True
            params['use_auto_wb'] = False
        elif wb_mode == "自动":
            params['use_camera_wb'] = False
            params['use_auto_wb'] = True
        elif wb_mode == "自定义":
            params['use_camera_wb'] = False
            params['use_auto_wb'] = False
            # 色温转换为RGB倍数
            # 这里简化处理，实际应该使用更精确的色温转换算法
            temp = self.temp_spin.value()
            tint = self.tint_spin.value()
            # 简单的色温转换示例
            if temp < 5500:
                r_mult = 1.0 + (5500 - temp) / 5500 * 0.5
                b_mult = 1.0 - (5500 - temp) / 5500 * 0.3
            else:
                r_mult = 1.0 - (temp - 5500) / 4500 * 0.3
                b_mult = 1.0 + (temp - 5500) / 4500 * 0.5
            
            g_mult = 1.0
            # 色调调整
            tint_factor = tint / 100.0
            params['user_wb'] = [r_mult, g_mult, b_mult, g_mult]
        else:
            # 其他预设白平衡
            params['use_camera_wb'] = False
            params['use_auto_wb'] = False
            # 使用预设值
        
        # 高光和阴影保护
        params['exp_preserve_highlights'] = max(0, -self.highlight_spin.value() / 100.0)
        
        # 伽马曲线 - 根据对比度调整
        contrast = self.contrast_spin.value() / 100.0
        gamma_power = 2.222 * (1.0 / contrast)
        params['gamma'] = (gamma_power, 4.5)
        
        # 去马赛克算法
        demosaic_map = {
            "AHD (自适应同质导向)": "AHD",
            "DCB (DCB插值)": "DCB",
            "VNG (变数梯度)": "VNG",
            "PPG (分段多项式)": "PPG",
            "LINEAR (线性)": "LINEAR"
        }
        params['demosaic_algorithm'] = demosaic_map.get(self.demosaic_combo.currentText(), "AHD")
        
        # 降噪
        lum_noise = self.luminance_noise_spin.value()
        if lum_noise > 50:
            params['fbdd_noise_reduction'] = "Full"
        elif lum_noise > 25:
            params['fbdd_noise_reduction'] = "Light"
        else:
            params['fbdd_noise_reduction'] = "Off"
        
        params['median_filter_passes'] = max(0, int(self.color_noise_spin.value() / 25))
        
        # 性能选项
        params['half_size'] = self.half_size_check.isChecked()
        params['four_color_rgb'] = False
        params['highlight_mode'] = 0
        params['no_auto_bright'] = False

        params['postprocess_settings'] = {
            'shadow': self.shadow_spin.value(),
            'highlight': self.highlight_spin.value(),
            'tint': self.tint_spin.value(),
            'saturation': self.saturation_spin.value(),
            'vibrance': self.vibrance_spin.value(),
            'clarity': self.clarity_spin.value(),
            'sharpening': self.sharpening_spin.value(),
        }
        
        # 附加UI设置（不直接用于rawpy）
        params['ui_settings'] = {
            'size_source': self.size_source_combo.currentIndex(),
            'colorspace': self.colorspace_combo.currentText(),
            'bit_depth': self.bit_depth_combo.currentText()
        }
        
        return params

class PhotoConverterUI(QMainWindow):
    finished = pyqtSignal()
    
    def __init__(self):
        super().__init__()
        self.converter = PhotoConverter()
        self.selected_files = []
        self.rename_overrides = {}
        self.convert_thread = None
        self.raw_params = None  # 存储RAW参数
        self._dim_pool = QThreadPool.globalInstance()
        self._dim_pool.setMaxThreadCount(4)
        self._path_to_row = {}  # file_path → table row index，供异步回填
        self.init_ui()
        
    def init_ui(self):
        """初始化界面"""
        self.setWindowTitle("照片转码压缩")
        self.setGeometry(100, 100, 1400, 900)
        
        # 主窗口部件
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QHBoxLayout(main_widget)
        
        # ========== 左侧参数面板 ==========
        left_panel = QWidget()
        left_panel.setMaximumWidth(450)
        left_panel.setMinimumWidth(400)
        left_layout = QVBoxLayout(left_panel)
        
        # 输出格式组
        format_group = QGroupBox("输出格式")
        format_layout = QVBoxLayout()
        
        # 格式选择
        format_select_layout = QHBoxLayout()
        format_select_layout.addWidget(QLabel("格式:"))
        self.format_combo = QComboBox()
        self.format_combo.addItems(["JPEG", "PNG", "WEBP", "BMP", "TIFF"])
        self.format_combo.currentTextChanged.connect(self.on_format_changed)
        self.format_combo.setMinimumWidth(150)
        format_select_layout.addWidget(self.format_combo)
        format_select_layout.addStretch()
        format_layout.addLayout(format_select_layout)
        
        # 质量设置（仅JPEG和WEBP）
        self.quality_widget = QWidget()
        quality_layout = QVBoxLayout(self.quality_widget)
        quality_layout.setContentsMargins(0, 0, 0, 0)
        
        # 质量滑块
        quality_slider_layout = QHBoxLayout()
        quality_slider_layout.addWidget(QLabel("质量:"))
        self.quality_slider = QSlider(Qt.Orientation.Horizontal)
        self.quality_slider.setRange(1, 100)
        self.quality_slider.setValue(85)
        self.quality_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.quality_slider.setTickInterval(10)
        quality_slider_layout.addWidget(self.quality_slider)
        
        self.quality_label = QLabel("85%")
        self.quality_label.setMinimumWidth(40)
        self.quality_slider.valueChanged.connect(lambda v: self.quality_label.setText(f"{v}%"))
        quality_slider_layout.addWidget(self.quality_label)
        quality_layout.addLayout(quality_slider_layout)
        
        # 质量预设按钮
        quality_preset_layout = QHBoxLayout()
        quality_preset_layout.addWidget(QLabel("预设:"))
        
        self.quality_low_btn = QPushButton("低 (60)")
        self.quality_low_btn.clicked.connect(lambda: self.quality_slider.setValue(60))
        quality_preset_layout.addWidget(self.quality_low_btn)
        
        self.quality_medium_btn = QPushButton("中 (80)")
        self.quality_medium_btn.clicked.connect(lambda: self.quality_slider.setValue(80))
        quality_preset_layout.addWidget(self.quality_medium_btn)
        
        self.quality_high_btn = QPushButton("高 (90)")
        self.quality_high_btn.clicked.connect(lambda: self.quality_slider.setValue(90))
        quality_preset_layout.addWidget(self.quality_high_btn)
        
        self.quality_best_btn = QPushButton("最佳 (95)")
        self.quality_best_btn.clicked.connect(lambda: self.quality_slider.setValue(95))
        quality_preset_layout.addWidget(self.quality_best_btn)
        
        quality_preset_layout.addStretch()
        quality_layout.addLayout(quality_preset_layout)
        
        format_layout.addWidget(self.quality_widget)
        format_group.setLayout(format_layout)
        left_layout.addWidget(format_group)
        
        # 尺寸设置组
        size_group = QGroupBox("尺寸设置")
        size_layout = QGridLayout()
        
        # 添加说明文字
        size_info_label = QLabel("图片将自动保持原始宽高比")
        size_info_label.setStyleSheet("color: #666; font-size: 11px; padding: 5px;")
        size_layout.addWidget(size_info_label, 0, 0, 1, 4)
        
        # 最大宽度和高度（使用相同大小的输入框）
        size_layout.addWidget(QLabel("最大宽度:"), 1, 0)
        self.max_width_spin = QSpinBox()
        self.max_width_spin.setRange(0, 10000)
        self.max_width_spin.setValue(0)
        self.max_width_spin.setSpecialValueText("不限制")
        self.max_width_spin.setSuffix(" px")
        self.max_width_spin.setMinimumWidth(120)
        size_layout.addWidget(self.max_width_spin, 1, 1)
        
        size_layout.addWidget(QLabel("最大高度:"), 1, 2)
        self.max_height_spin = QSpinBox()
        self.max_height_spin.setRange(0, 10000)
        self.max_height_spin.setValue(0)
        self.max_height_spin.setSpecialValueText("不限制")
        self.max_height_spin.setSuffix(" px")
        self.max_height_spin.setMinimumWidth(120)
        size_layout.addWidget(self.max_height_spin, 1, 3)
        
        # 文件大小限制
        size_layout.addWidget(QLabel("最大文件:"), 2, 0)
        self.max_size_spin = QSpinBox()
        self.max_size_spin.setRange(0, 10240)
        self.max_size_spin.setValue(0)
        self.max_size_spin.setSpecialValueText("不限制")
        self.max_size_spin.setSuffix(" KB")
        self.max_size_spin.setMinimumWidth(120)
        size_layout.addWidget(self.max_size_spin, 2, 1)
        
        # 尺寸预设
        size_layout.addWidget(QLabel("快速设置:"), 3, 0)
        self.size_preset_combo = QComboBox()
        self.size_preset_combo.addItems([
            "不调整", "1920×1080 (Full HD)", "1280×720 (HD)", 
            "800×600", "640×480", "适合网页 (1200px)", "适合邮件 (800px)"
        ])
        self.size_preset_combo.currentTextChanged.connect(self.on_size_preset_changed)
        size_layout.addWidget(self.size_preset_combo, 3, 1, 1, 3)
        
        size_group.setLayout(size_layout)
        left_layout.addWidget(size_group)
        
        # 文件处理组
        file_group = QGroupBox("文件处理")
        file_layout = QVBoxLayout()
        
        # 保留原文件
        self.keep_original_check = QCheckBox("保留原文件")
        self.keep_original_check.setChecked(True)
        self.keep_original_check.toggled.connect(self.on_keep_original_changed)
        file_layout.addWidget(self.keep_original_check)
        
        # 保留元数据
        self.keep_metadata_check = QCheckBox("保留EXIF元数据")
        self.keep_metadata_check.setChecked(True)
        file_layout.addWidget(self.keep_metadata_check)
        
        # 输出目录
        output_dir_layout = QHBoxLayout()
        output_dir_layout.addWidget(QLabel("输出位置:"))
        output_dir_layout.addStretch()
        file_layout.addLayout(output_dir_layout)
        
        self.output_location_combo = QComboBox()
        self.output_location_combo.addItems([
            "原文件夹", "原文件夹的子目录", "自定义目录"
        ])
        self.output_location_combo.currentIndexChanged.connect(self.on_output_location_changed)
        file_layout.addWidget(self.output_location_combo)
        
        # 子目录名称（默认隐藏）
        self.subfolder_widget = QWidget()
        subfolder_layout = QHBoxLayout(self.subfolder_widget)
        subfolder_layout.setContentsMargins(20, 0, 0, 0)
        subfolder_layout.addWidget(QLabel("子目录名:"))
        self.subfolder_edit = QLineEdit("已转换")
        subfolder_layout.addWidget(self.subfolder_edit)
        self.subfolder_widget.setVisible(False)
        file_layout.addWidget(self.subfolder_widget)
        
        # 自定义目录（默认隐藏）
        self.custom_dir_widget = QWidget()
        custom_dir_layout = QHBoxLayout(self.custom_dir_widget)
        custom_dir_layout.setContentsMargins(0, 0, 0, 0)
        self.output_dir_edit = QLineEdit()
        self.output_dir_edit.setPlaceholderText("选择输出目录...")
        custom_dir_layout.addWidget(self.output_dir_edit)
        self.browse_output_btn = QPushButton("浏览")
        self.browse_output_btn.clicked.connect(self.browse_output_dir)
        custom_dir_layout.addWidget(self.browse_output_btn)
        self.custom_dir_widget.setVisible(False)
        file_layout.addWidget(self.custom_dir_widget)
        
        # 重命名规则
        rename_layout = QHBoxLayout()
        rename_layout.addWidget(QLabel("重命名:"))
        self.rename_pattern_combo = QComboBox()
        self.rename_pattern_combo.addItems([
            "保持原名", "原名_已转换", "原名_尺寸", 
            "日期_序号", "自定义规则"
        ])
        self.rename_pattern_combo.currentIndexChanged.connect(self.on_rename_pattern_changed)
        rename_layout.addWidget(self.rename_pattern_combo)
        file_layout.addLayout(rename_layout)
        
        # 自定义重命名规则（默认隐藏）
        self.custom_rename_widget = QWidget()
        custom_rename_layout = QHBoxLayout(self.custom_rename_widget)
        custom_rename_layout.setContentsMargins(20, 0, 0, 0)
        self.rename_pattern_edit = QLineEdit("{name}_converted")
        self.rename_pattern_edit.setPlaceholderText("{name}_{date}_{size}")
        custom_rename_layout.addWidget(self.rename_pattern_edit)
        
        rename_help_btn = QPushButton("?")
        rename_help_btn.setMaximumWidth(30)
        rename_help_btn.clicked.connect(self.show_rename_help)
        custom_rename_layout.addWidget(rename_help_btn)
        
        self.custom_rename_widget.setVisible(False)
        file_layout.addWidget(self.custom_rename_widget)
        
        # 文件冲突处理
        conflict_layout = QHBoxLayout()
        conflict_layout.addWidget(QLabel("同名文件:"))
        self.conflict_combo = QComboBox()
        self.conflict_combo.addItems(["询问", "跳过", "覆盖", "自动重命名"])
        conflict_layout.addWidget(self.conflict_combo)
        file_layout.addLayout(conflict_layout)
        
        file_group.setLayout(file_layout)
        left_layout.addWidget(file_group)
        
        # RAW参数配置按钮
        self.raw_config_btn = QPushButton("RAW处理参数配置")
        self.raw_config_btn.setIcon(QIcon())  # 可以添加图标
        self.raw_config_btn.clicked.connect(self.configure_raw_params)
        left_layout.addWidget(self.raw_config_btn)
        
        # 添加弹簧，将控制按钮推到底部
        left_layout.addStretch()
        
        # 控制按钮
        control_layout = QVBoxLayout()
        
        # 开始转换按钮
        self.start_btn = QPushButton("开始转换")
        self.start_btn.setEnabled(False)
        self.start_btn.clicked.connect(self.start_conversion)
        self.start_btn.setStyleSheet("""
            QPushButton {
                font-size: 16px;
                font-weight: bold;
                padding: 12px;
                background-color: #2196F3;
                color: white;
                border: none;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #1976D2;
            }
            QPushButton:disabled {
                background-color: #CCCCCC;
            }
        """)
        control_layout.addWidget(self.start_btn)
        
        # 停止按钮
        self.stop_btn = QPushButton("停止转换")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop_conversion)
        self.stop_btn.setStyleSheet("""
            QPushButton {
                font-size: 14px;
                padding: 8px;
                background-color: #F44336;
                color: white;
                border: none;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #D32F2F;
            }
            QPushButton:disabled {
                background-color: #CCCCCC;
            }
        """)
        control_layout.addWidget(self.stop_btn)
        
        left_layout.addLayout(control_layout)
        
        # ========== 右侧文件列表面板 ==========
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        
        # 文件列表标题栏
        file_list_header = QHBoxLayout()
        file_list_label = QLabel("文件列表")
        file_list_label.setStyleSheet("font-size: 16px; font-weight: bold;")
        file_list_header.addWidget(file_list_label)
        
        file_list_header.addStretch()
        
        # 文件操作按钮
        self.add_files_btn = QPushButton("添加文件")
        self.add_files_btn.clicked.connect(self.add_files)
        file_list_header.addWidget(self.add_files_btn)
        
        self.add_folder_btn = QPushButton("添加文件夹")
        self.add_folder_btn.clicked.connect(self.add_folder)
        file_list_header.addWidget(self.add_folder_btn)
        
        self.clear_btn = QPushButton("清空")
        self.clear_btn.clicked.connect(self.clear_list)
        file_list_header.addWidget(self.clear_btn)
        
        right_layout.addLayout(file_list_header)
        
        # 文件表格
        self.file_table = QTableWidget()
        self.file_table.setColumnCount(6)  # 增加一列
        self.file_table.setHorizontalHeaderLabels(["文件名", "格式", "大小", "尺寸", "相机预设", "路径"])
        self.file_table.horizontalHeader().setStretchLastSection(True)
        self.file_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.file_table.setAlternatingRowColors(True)
        self.file_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.file_table.customContextMenuRequested.connect(self.show_file_context_menu)
        right_layout.addWidget(self.file_table)
        
        # 文件统计信息
        stats_layout = QHBoxLayout()
        self.file_count_label = QLabel("文件数: 0")
        stats_layout.addWidget(self.file_count_label)
        
        stats_layout.addWidget(QLabel("|"))
        
        self.total_size_label = QLabel("总大小: 0 MB")
        stats_layout.addWidget(self.total_size_label)
        
        stats_layout.addStretch()
        right_layout.addLayout(stats_layout)
        
        # 进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setTextVisible(True)  # 显示百分比文字
        right_layout.addWidget(self.progress_bar)
        
        # 状态日志（可折叠）
        self.log_group = QGroupBox("处理日志")  # 保存引用
        self.log_group.setCheckable(True)
        self.log_group.setChecked(False)  # 默认折叠
        log_layout = QVBoxLayout()
        
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMinimumHeight(100)
        self.log_text.setMaximumHeight(200)  # 限制最大高度
        self.log_text.setStyleSheet("""
            QTextEdit {
                font-family: Consolas, Monaco, monospace;
                font-size: 12px;
                background-color: #F5F5F5;
                border: 1px solid #DDDDDD;
                padding: 5px;
            }
        """)
        log_layout.addWidget(self.log_text)
        
        self.log_group.setLayout(log_layout)
        right_layout.addWidget(self.log_group)
        
        # 将左右面板添加到主布局
        main_layout.addWidget(left_panel)
        main_layout.addWidget(right_panel)
        main_layout.setStretchFactor(right_panel, 1)  # 右侧面板占据剩余空间
        
    def configure_raw_params(self):
        """配置RAW参数"""
        # 获取当前选中的文件
        current_file = None
        camera_model = None
        
        if self.file_table.currentRow() >= 0:
            row = self.file_table.currentRow()
            current_file = self.file_table.item(row, 5).text()
            
            # 如果是RAW文件，尝试获取相机型号
            if RAWPY_AVAILABLE and current_file.lower().endswith(('.dng', '.cr2', '.nef', '.arw', '.orf', '.rw2', '.cr3', '.raf')):
                try:
                    with rawpy.imread(current_file) as raw:
                        if hasattr(raw, 'camera_model'):
                            camera_model = raw.camera_model[0] if isinstance(raw.camera_model, list) else raw.camera_model
                except:
                    pass
        
        # 打开配置对话框
        dialog = RawProcessingDialog(self, camera_model, current_file)
        
        # 如果已有参数，设置到对话框
        if self.raw_params:
            # 这里可以添加代码将已保存的参数应用到对话框
            pass
        
        # 连接预览信号
        dialog.preview_requested.connect(self.preview_raw_processing)
        
        if dialog.exec() == QDialog.DialogCode.Accepted:
            old_params = self.raw_params
            self.raw_params = dialog.get_params()
            self.log_text.append("RAW处理参数已更新")
            
            # 如果尺寸显示模式改变了，刷新文件列表
            if old_params is None or \
               old_params.get('ui_settings', {}).get('size_source') != self.raw_params.get('ui_settings', {}).get('size_source'):
                self.refresh_file_list()
    
    def preview_raw_processing(self, params):
        """预览RAW处理效果"""
        self.log_text.append("RAW 预览暂未启用，请保存参数后直接执行转换")
        
    def add_files(self):
        """添加照片"""
        available_exts = self.converter.get_available_input_formats()
        ordered_exts = [
            '.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.tiff', '.tif',
            '.heic', '.heif', '.cr2', '.nef', '.arw', '.dng', '.orf', '.rw2', '.cr3', '.raf'
        ]
        patterns = [f"*{ext}" for ext in ordered_exts if ext in available_exts]
        supported_formats = f"图片文件 ({' '.join(patterns)});;所有文件 (*.*)"
        files, _ = QFileDialog.getOpenFileNames(self, "选择照片", "", supported_formats)
        if files:
            self.add_files_to_list(files)
            
    def add_folder(self):
        """添加文件夹中的照片"""
        folder = QFileDialog.getExistingDirectory(self, "选择文件夹")
        if folder:
            # 询问是否包含子文件夹
            reply = QMessageBox.question(
                self,
                "扫描选项",
                """是否包含子文件夹中的文件？

选择"否"只会添加所选文件夹中的文件，
选择"是"会递归扫描所有子文件夹。""",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No  # 默认选择"否"
            )
            
            include_subfolders = (reply == QMessageBox.StandardButton.Yes)
            
            files = []
            supported_exts = self.converter.get_available_input_formats()
            
            if include_subfolders:
                # 递归扫描所有子文件夹
                for root, dirs, filenames in os.walk(folder):
                    for filename in filenames:
                        if os.path.splitext(filename)[1].lower() in supported_exts:
                            files.append(os.path.join(root, filename))
            else:
                # 只扫描当前文件夹（不包括子文件夹）
                try:
                    for filename in os.listdir(folder):
                        filepath = os.path.join(folder, filename)
                        # 确保是文件而不是目录
                        if os.path.isfile(filepath):
                            if os.path.splitext(filename)[1].lower() in supported_exts:
                                files.append(filepath)
                except Exception as e:
                    QMessageBox.warning(self, "错误", f"读取文件夹失败: {str(e)}")
                    return
                        
            if files:
                self.add_files_to_list(files)
                # 添加日志说明
                if include_subfolders:
                    self.log_text.append(f"从文件夹添加了 {len(files)} 个文件（包含子文件夹）")
                else:
                    self.log_text.append(f"从文件夹添加了 {len(files)} 个文件（不包含子文件夹）")
            else:
                QMessageBox.information(self, "提示", "所选文件夹中没有找到支持的图片格式")
                
    def add_files_to_list(self, files):
        """添加文件到列表"""
        # 过滤已存在的文件
        existing_files = set(self.selected_files)
        new_files = [f for f in files if f not in existing_files]
        
        if not new_files:
            return
            
        self.selected_files.extend(new_files)
        
        # 添加到表格
        for file_path in new_files:
            self.add_file_to_table(file_path)
            
        self.update_file_info()
        
    def add_file_to_table(self, file_path):
        """添加文件到表格（尺寸异步读取，不阻塞界面）。"""
        try:
            file_name = self.rename_overrides.get(file_path, os.path.basename(file_path))
            file_ext = os.path.splitext(file_path)[1].upper()
            file_size = os.path.getsize(file_path)

            row = self.file_table.rowCount()
            self.file_table.insertRow(row)
            self.file_table.setItem(row, 0, QTableWidgetItem(file_name))
            self.file_table.setItem(row, 1, QTableWidgetItem(file_ext))
            self.file_table.setItem(row, 2, QTableWidgetItem(self.format_size(file_size)))
            self.file_table.setItem(row, 3, QTableWidgetItem("读取中…"))
            self.file_table.setItem(row, 4, QTableWidgetItem(self.get_camera_preset_name(file_path)))
            self.file_table.setItem(row, 5, QTableWidgetItem(file_path))

            self._path_to_row[file_path] = row

            size_source = 0
            if self.raw_params and 'ui_settings' in self.raw_params:
                size_source = self.raw_params['ui_settings'].get('size_source', 0)

            signals = _DimensionSignals()
            signals.done.connect(self._on_dimension_ready)
            worker = _DimensionWorker(file_path, RAWPY_AVAILABLE, size_source, signals)
            worker._signals = signals  # 防止被 GC
            self._dim_pool.start(worker)

        except Exception as e:
            print(f"添加文件到表格失败: {e}")

    def _on_dimension_ready(self, file_path, dimensions):
        """异步尺寸读取完成后回填表格。"""
        row = self._path_to_row.get(file_path)
        if row is None:
            return
        if row < self.file_table.rowCount():
            item = self.file_table.item(row, 3)
            if item:
                item.setText(dimensions)
            
    def clear_list(self):
        """清空文件列表"""
        self.selected_files.clear()
        self.rename_overrides.clear()
        self._path_to_row.clear()
        self.file_table.setRowCount(0)
        self.update_file_info()
        
    def update_file_info(self):
        """更新文件信息显示"""
        count = len(self.selected_files)
        
        if count > 0:
            # 计算总大小
            total_size = sum(os.path.getsize(f) for f in self.selected_files if os.path.exists(f))
            
            # 更新统计标签
            self.file_count_label.setText(f"文件数: {count}")
            self.total_size_label.setText(f"总大小: {self.format_size(total_size)}")
            
            # 启用开始按钮
            self.start_btn.setEnabled(True)
            
            # 添加日志信息
            self.log_text.append(f"已选择 {count} 个文件，总大小: {self.format_size(total_size)}")
        else:
            # 重置统计标签
            self.file_count_label.setText("文件数: 0")
            self.total_size_label.setText("总大小: 0 MB")
            
            # 禁用开始按钮
            self.start_btn.setEnabled(False)
            
            # 添加日志信息
            self.log_text.append("文件列表已清空")
        
    def on_format_changed(self, format_name):
        """格式改变时的处理"""
        # JPEG和WEBP支持质量设置
        supports_quality = format_name in ["JPEG", "WEBP"]
        self.quality_widget.setVisible(supports_quality)
        
    def start_conversion(self):
        """开始转换"""
        if not self.selected_files:
            return

        files_to_convert = self.selected_files.copy()
        
        # 构建输出目录
        output_dir = None
        output_location_index = self.output_location_combo.currentIndex()
        
        if output_location_index == 0:  # 原文件夹
            output_dir = None  # 使用原文件夹
        elif output_location_index == 1:  # 原文件夹的子目录
            output_dir = "subfolder:" + self.subfolder_edit.text()
        elif output_location_index == 2:  # 自定义目录
            output_dir = self.output_dir_edit.text()
            if not output_dir:
                QMessageBox.warning(self, "警告", "请选择输出目录")
                return
        
        # 构建重命名规则
        rename_pattern = None
        rename_index = self.rename_pattern_combo.currentIndex()
        
        if rename_index == 0:  # 保持原名
            rename_pattern = None
        elif rename_index == 1:  # 原名_已转换
            rename_pattern = "{name}_converted"
        elif rename_index == 2:  # 原名_尺寸
            rename_pattern = "{name}_{size}"
        elif rename_index == 3:  # 日期_序号
            rename_pattern = "{date}_{num3}_{name}"
        elif rename_index == 4:  # 自定义规则
            rename_pattern = self.rename_pattern_edit.text()
            if not rename_pattern:
                QMessageBox.warning(self, "警告", "请输入重命名规则")
                return
        
        # 构建选项字典
        options = {
            'format': self.format_combo.currentText(),
            'output_dir': output_dir,
            'quality': self.quality_slider.value(),
            'max_file_size': self.max_size_spin.value() if self.max_size_spin.value() > 0 else None,
            'max_width': self.max_width_spin.value() if self.max_width_spin.value() > 0 else None,
            'max_height': self.max_height_spin.value() if self.max_height_spin.value() > 0 else None,
            'keep_metadata': self.keep_metadata_check.isChecked(),
            'keep_original': self.keep_original_check.isChecked(),
            'rename_pattern': rename_pattern,
            'rename_overrides': self.rename_overrides.copy(),
            'conflict_action': self.conflict_combo.currentText(),
            'raw_params': self.raw_params
        }

        if options['conflict_action'] == "询问":
            resolved_output_paths, files_to_convert = self.resolve_conflicts_interactively(files_to_convert, options)
            if resolved_output_paths is None:
                return
            if not files_to_convert:
                QMessageBox.information(self, "没有可处理文件", "所有冲突文件都被跳过了。")
                return
            options['resolved_output_paths'] = resolved_output_paths
            options['pre_skipped_count'] = len(self.selected_files) - len(files_to_convert)
        else:
            options['pre_skipped_count'] = 0
        
        # 确认对话框
        message = f"确定要转换 {len(files_to_convert)} 个文件吗？\n\n"
        message += f"输出格式: {options['format']}\n"
        
        if self.quality_widget.isVisible():
            message += f"质量: {options['quality']}%\n"
        
        if options['max_width'] or options['max_height']:
            message += f"最大尺寸: {options['max_width'] or '不限'}×{options['max_height'] or '不限'}\n"
        
        if rename_pattern:
            message += f"重命名规则: {rename_pattern}\n"
        
        reply = QMessageBox.question(
            self,
            "确认转换",
            message,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            # 禁用控件
            self.start_btn.setEnabled(False)
            self.stop_btn.setEnabled(True)
            self.progress_bar.setVisible(True)
            self.progress_bar.setValue(0)
            
            # 展开日志组以显示处理进度
            self.log_group.setChecked(True)
            
            # 清空日志
            self.log_text.clear()
            self.log_text.append("开始转换...")
            
            # 创建转换线程
            self.convert_thread = ConvertThread(self.converter, files_to_convert, options)
            self.convert_thread.progress.connect(self.update_progress)
            self.convert_thread.message.connect(self.update_status)
            self.convert_thread.result_ready.connect(self.convert_finished)
            self.convert_thread.finished.connect(self.convert_thread.deleteLater)
            self.convert_thread.start()
            
    def update_progress(self, value):
        """更新进度"""
        self.progress_bar.setValue(value)
        
    def update_status(self, message):
        """更新状态"""
        self.log_text.append(message)
        
    def convert_finished(self, result):
        """转换完成"""
        self.progress_bar.setVisible(False)
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        
        # 提取结果数据
        total_input_size = result.get('total_input_size', 0)
        total_output_size = result.get('total_output_size', 0)
        success_count = result.get('success', 0)
        failed_count = result.get('failed', 0)
        skipped_count = result.get('skipped', 0)
        
        # 计算压缩率
        compression_rate = 0
        if total_input_size > 0:
            compression_rate = (1 - total_output_size / total_input_size) * 100
        
        # 构建结果消息
        message = f"转换完成！\n\n"
        message += f"处理结果：\n"
        message += f"✓ 成功: {success_count} 个文件\n"
        
        if failed_count > 0:
            message += f"✗ 失败: {failed_count} 个文件\n"
        
        if skipped_count > 0:
            message += f"→ 跳过: {skipped_count} 个文件\n"
        
        message += f"\n文件大小：\n"
        message += f"原始大小: {self.format_size(total_input_size)}\n"
        message += f"转换后: {self.format_size(total_output_size)}\n"
        
        if compression_rate > 0:
            message += f"节省空间: {compression_rate:.1f}%"
        
        # 显示结果对话框
        if failed_count == 0:
            QMessageBox.information(self, "转换完成", message)
        else:
            QMessageBox.warning(self, "转换完成（有错误）", message)
        
        # 更新日志
        self.log_text.append("-" * 50)
        self.log_text.append(f"转换完成 - 成功: {success_count}, 失败: {failed_count}")
        
        # 如果不保留原文件，清空文件列表
        if not self.keep_original_check.isChecked():
            processed_inputs = set(result.get('processed_inputs', []))
            if processed_inputs:
                self.selected_files = [file_path for file_path in self.selected_files if file_path not in processed_inputs]
                for file_path in processed_inputs:
                    self.rename_overrides.pop(file_path, None)

                if self.selected_files:
                    self.refresh_file_list()
                else:
                    self.clear_list()
        
    def format_size(self, size):
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"
        
    def closeEvent(self, event):
        """关闭事件"""
        # 停止转换
        if hasattr(self, 'convert_thread') and self.convert_thread is not None and self.convert_thread.isRunning():
            self.converter.stop()
            self.convert_thread.wait()
        self.finished.emit()
        event.accept()
    
    def browse_output_dir(self):
        """浏览输出目录"""
        directory = QFileDialog.getExistingDirectory(self, "选择输出目录")
        if directory:
            self.output_dir_edit.setText(directory)
    
    def stop_conversion(self):
        """停止转换"""
        if self.convert_thread and self.convert_thread.isRunning():
            self.converter.stop()
            self.convert_thread.wait()
            self.log_text.append("用户取消了转换")

    def refresh_file_list(self):
        """刷新文件列表（保持文件不变，只更新显示）"""
        # 保存当前文件列表
        files = self.selected_files.copy()
        
        # 清空表格（但不清空selected_files）
        self.file_table.setRowCount(0)
        
        # 重新添加文件到表格
        for file_path in files:
            self.add_file_to_table(file_path)
            
        self.log_text.append("文件列表已刷新")

    def show_file_context_menu(self, position):
        """显示文件上下文菜单"""
        # 获取选中的文件
        selected_items = self.file_table.selectedIndexes()
        if not selected_items:
            return
        
        file_path = self.file_table.item(selected_items[0].row(), 5).text()
        
        # 创建菜单
        menu = QMenu(self)
        
        # 添加预览选项
        preview_action = QAction("预览", self)
        preview_action.triggered.connect(lambda: self.preview_file(file_path))
        menu.addAction(preview_action)
        
        # 添加分隔线
        menu.addSeparator()
        
        # 添加重命名选项
        rename_action = QAction("重命名", self)
        rename_action.triggered.connect(lambda: self.rename_file(file_path))
        menu.addAction(rename_action)
        
        # 添加删除选项
        delete_action = QAction("从列表中移除", self)
        delete_action.triggered.connect(lambda: self.delete_file(file_path))
        menu.addAction(delete_action)
        
        # 显示菜单
        menu.exec(self.file_table.viewport().mapToGlobal(position))

    def preview_file(self, file_path):
        """预览文件"""
        # 使用系统默认程序打开文件
        try:
            if platform.system() == 'Windows':
                os.startfile(file_path)
            elif platform.system() == 'Darwin':  # macOS
                subprocess.Popen(['open', file_path])
            else:  # Linux
                subprocess.Popen(['xdg-open', file_path])
        except Exception as e:
            QMessageBox.warning(self, "预览失败", f"无法打开文件: {str(e)}")

    def rename_file(self, file_path):
        """重命名文件（从列表中）"""
        # 获取当前文件名
        current_name = self.rename_overrides.get(file_path, os.path.basename(file_path))
        
        # 弹出输入对话框
        new_name, ok = QInputDialog.getText(
            self, 
            "重命名文件", 
            "请输入新文件名:", 
            text=current_name
        )
        
        if ok and new_name and new_name != current_name:
            clean_name = os.path.basename(new_name.strip())
            if not clean_name or clean_name in {'.', '..'}:
                QMessageBox.warning(self, "重命名失败", "请输入有效的文件名。")
                return

            self.rename_overrides[file_path] = clean_name

            # 更新文件表格中的名称
            for row in range(self.file_table.rowCount()):
                if self.file_table.item(row, 5).text() == file_path:
                    self.file_table.item(row, 0).setText(clean_name)
                    break

            self.log_text.append(f"文件将输出为: {clean_name}")
    
    def delete_file(self, file_path):
        """从列表中删除文件"""
        # 确认删除
        reply = QMessageBox.question(
            self,
            "确认删除",
            f"确定要从列表中移除该文件吗？\n{os.path.basename(file_path)}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            # 从列表中移除
            if file_path in self.selected_files:
                self.selected_files.remove(file_path)
            self.rename_overrides.pop(file_path, None)
            
            # 从表格中移除
            for row in range(self.file_table.rowCount()):
                if self.file_table.item(row, 5).text() == file_path:
                    self.file_table.removeRow(row)
                    break
            
            # 更新文件信息
            self.update_file_info()

    def on_size_preset_changed(self, text):
        """尺寸预设改变时的处理"""
        # 注意：这里设置的是最大宽度和高度
        # 图片会自动缩放以适应这个范围，同时保持原始宽高比
        # 例如：原图2000x1000，设置1920x1080后
        # 结果将是1920x960（保持2:1宽高比）
        
        if text == "1920×1080 (Full HD)":
            self.max_width_spin.setValue(1920)
            self.max_height_spin.setValue(1080)
        elif text == "1280×720 (HD)":
            self.max_width_spin.setValue(1280)
            self.max_height_spin.setValue(720)
        elif text == "800×600":
            self.max_width_spin.setValue(800)
            self.max_height_spin.setValue(600)
        elif text == "640×480":
            self.max_width_spin.setValue(640)
            self.max_height_spin.setValue(480)
        elif text == "适合网页 (1200px)":
            # 只限制宽度，高度不限制，适合网页显示
            self.max_width_spin.setValue(1200)
            self.max_height_spin.setValue(0)
        elif text == "适合邮件 (800px)":
            # 只限制宽度，高度不限制，适合邮件附件
            self.max_width_spin.setValue(800)
            self.max_height_spin.setValue(0)
        else:  # "不调整"
            self.max_width_spin.setValue(0)
            self.max_height_spin.setValue(0)

    def on_keep_original_changed(self, checked):
        """保留原文件选项改变时的处理"""
        # 这里可以根据选项改变其他相关设置
        pass

    def resolve_conflicts_interactively(self, files, options):
        """逐个询问冲突文件的处理策略。"""
        resolved_output_paths = {}
        files_to_convert = []
        reserved_paths = set()

        for index, file_path in enumerate(files, start=1):
            options_with_index = options.copy()
            options_with_index['file_index'] = index
            output_path = self.converter._build_output_path(file_path, options_with_index)

            while True:
                same_as_input = (
                    os.path.normcase(os.path.abspath(output_path)) ==
                    os.path.normcase(os.path.abspath(file_path))
                )
                internal_conflict = output_path in reserved_paths
                external_conflict = os.path.exists(output_path)

                if not same_as_input and not internal_conflict and not external_conflict:
                    resolved_output_paths[file_path] = output_path
                    reserved_paths.add(output_path)
                    files_to_convert.append(file_path)
                    break

                message = f"文件：{os.path.basename(file_path)}\n目标：{output_path}\n\n"
                dialog = QMessageBox(self)
                dialog.setWindowTitle("处理输出冲突")

                if same_as_input:
                    dialog.setText(message + "当前输出路径与源文件相同，无法安全原地覆盖。")
                    auto_button = dialog.addButton("自动重命名", QMessageBox.ButtonRole.AcceptRole)
                    skip_button = dialog.addButton("跳过此文件", QMessageBox.ButtonRole.DestructiveRole)
                    cancel_button = dialog.addButton("取消全部", QMessageBox.ButtonRole.RejectRole)
                elif internal_conflict:
                    dialog.setText(message + "该目标路径已被本次转换中的其他文件占用。")
                    auto_button = dialog.addButton("自动重命名", QMessageBox.ButtonRole.AcceptRole)
                    skip_button = dialog.addButton("跳过此文件", QMessageBox.ButtonRole.DestructiveRole)
                    cancel_button = dialog.addButton("取消全部", QMessageBox.ButtonRole.RejectRole)
                else:
                    dialog.setText(message + "目标文件已存在，请选择处理方式。")
                    overwrite_button = dialog.addButton("覆盖", QMessageBox.ButtonRole.AcceptRole)
                    auto_button = dialog.addButton("自动重命名", QMessageBox.ButtonRole.ActionRole)
                    skip_button = dialog.addButton("跳过此文件", QMessageBox.ButtonRole.DestructiveRole)
                    cancel_button = dialog.addButton("取消全部", QMessageBox.ButtonRole.RejectRole)

                dialog.exec()
                clicked_button = dialog.clickedButton()

                if clicked_button == cancel_button:
                    return None, None
                if clicked_button == skip_button:
                    break
                if not same_as_input and not internal_conflict and clicked_button == overwrite_button:
                    resolved_output_paths[file_path] = output_path
                    reserved_paths.add(output_path)
                    files_to_convert.append(file_path)
                    break
                if clicked_button == auto_button:
                    output_path = self.converter._make_unique_output_path(output_path, reserved_paths)

        return resolved_output_paths, files_to_convert

    def on_output_location_changed(self, index):
        """输出位置改变时的处理"""
        # 这里可以根据选择的输出位置显示或隐藏相应的输入框
        self.subfolder_widget.setVisible(index == 1)
        self.custom_dir_widget.setVisible(index == 2)

    def on_rename_pattern_changed(self, index):
        """重命名规则改变时的处理"""
        # 这里可以根据选择的规则显示或隐藏自定义重命名输入框
        self.custom_rename_widget.setVisible(index == 4)

    def show_rename_help(self):
        """显示重命名帮助"""
        help_text = """
重命名规则说明：

可用的变量：
• {name} - 原文件名（不含扩展名）
• {ext} - 文件扩展名
• {date} - 当前日期（YYYYMMDD）
• {time} - 当前时间（HHMMSS）
• {datetime} - 日期时间（YYYYMMDD_HHMMSS）
• {size} - 输出尺寸（如 1920x1080）
• {format} - 输出格式（如 JPEG）
• {num} - 序号（001, 002...）
• {num2} - 两位序号（01, 02...）
• {num4} - 四位序号（0001, 0002...）

示例：
• {name}_converted → IMG_001_converted.jpg
• {date}_{num}_{name} → 20241230_001_IMG_001.jpg
• {name}_{size} → IMG_001_1920x1080.jpg
• photo_{num4} → photo_0001.jpg

注意：
- 变量区分大小写
- 可以自由组合变量和文本
- 序号会自动递增
        """
        
        QMessageBox.information(self, "重命名规则帮助", help_text)

    def get_camera_preset_name(self, file_path):
        """获取文件对应的相机预设名称"""
        try:
            # 检查是否是RAW文件
            file_ext = os.path.splitext(file_path)[1].lower()
            if file_ext not in ['.dng', '.cr2', '.nef', '.arw', '.orf', '.rw2', '.cr3', '.raf']:
                return "-"
            
            if not RAWPY_AVAILABLE:
                return "需要rawpy"
            
            # 读取相机型号
            with rawpy.imread(file_path) as raw:
                camera_model = None
                if hasattr(raw, 'camera_model'):
                    camera_model = raw.camera_model
                    if isinstance(camera_model, list) and camera_model:
                        camera_model = camera_model[0]
                
                if not camera_model:
                    return "未知相机"
                
                # 获取预设名称
                from core.photo_converter import get_camera_preset, CAMERA_PRESETS
                preset = get_camera_preset(camera_model)
                
                # 查找匹配的预设名称
                for preset_name, preset_data in CAMERA_PRESETS.items():
                    if preset_data == preset:
                        return preset_name
                
                # 如果找不到精确匹配，返回相机型号
                return camera_model
                
        except Exception as e:
            return f"错误: {str(e)[:20]}..." 