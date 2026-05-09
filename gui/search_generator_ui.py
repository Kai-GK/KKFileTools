# -*- coding: utf-8 -*-
"""
搜索规则生成器主窗口 (整合版)
"""
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QTabWidget
)
from PyQt6.QtCore import pyqtSignal
from gui.regex_generator_ui import RegexGeneratorUI
from gui.everything_generator_ui import EverythingGeneratorUI
from gui.styles import AppStyles

class SearchGeneratorUI(QMainWindow):
    """搜索规则生成器"""
    
    finished = pyqtSignal()
    
    def __init__(self):
        super().__init__()
        self.init_ui()
        
    def init_ui(self):
        self.setWindowTitle("搜索规则生成器")
        self.setGeometry(100, 100, 1100, 800)
        
        # 应用主题
        AppStyles.apply_theme(self, 'dark')
        
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(10, 10, 10, 10)
        
        # 创建标签页
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane { border: 1px solid #45475a; border-radius: 4px; background-color: #1e1e2e; }
            QTabBar::tab { padding: 10px 20px; font-weight: bold; font-size: 14px; }
        """)
        
        # 添加子页面
        self.regex_tab = RegexGeneratorUI(self)
        self.everything_tab = EverythingGeneratorUI(self)
        
        self.tabs.addTab(self.regex_tab, "🧩 正则表达式")
        self.tabs.addTab(self.everything_tab, "🔍 Everything 语法")
        
        layout.addWidget(self.tabs)
        
    def closeEvent(self, event):
        self.finished.emit()
        event.accept()

