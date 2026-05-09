# -*- coding: utf-8 -*-
"""
统一的界面样式定义
"""

class AppStyles:
    """应用程序样式定义"""
    
    # 颜色定义
    COLORS = {
        'primary': '#3498db',      # 主色调 - 蓝色
        'success': '#27ae60',      # 成功 - 绿色
        'warning': '#f39c12',      # 警告 - 橙色
        'danger': '#e74c3c',       # 危险 - 红色
        'info': '#9b59b6',         # 信息 - 紫色
        'dark': '#2c3e50',         # 深色文字
        'light': '#ecf0f1',        # 浅色背景
        'muted': '#7f8c8d',        # 次要文字
        'border': '#bdc3c7',       # 边框颜色
        'hover': '#34495e',        # 悬停颜色
        'disabled': '#95a5a6'      # 禁用颜色
    }
    
    # 主窗口样式
    MAIN_WINDOW = """
        QMainWindow {
            background-color: palette(window);
        }
        QLabel {
            color: palette(window-text);
        }
    """
    
    # 功能按钮样式（主界面）
    FUNCTION_BUTTON = """
        QPushButton {
            border: 2px solid {color};
            border-radius: 10px;
            background-color: palette(button);
            color: palette(button-text);
            padding: 10px;
        }
        QPushButton:hover {
            background-color: {color}20;
            border: 3px solid {color};
        }
        QPushButton:pressed {
            background-color: {color}40;
        }
        QPushButton:disabled {
            border: 2px solid palette(mid);
            background-color: palette(window);
            color: palette(mid);
        }
    """
    
    # 主要操作按钮样式
    PRIMARY_BUTTON = """
        QPushButton {
            background-color: #3498db;
            color: white;
            border: none;
            padding: 8px 20px;
            border-radius: 4px;
            font-weight: bold;
            font-size: 14px;
        }
        QPushButton:hover {
            background-color: #2980b9;
        }
        QPushButton:pressed {
            background-color: #21618c;
        }
        QPushButton:disabled {
            background-color: #95a5a6;
            color: white;
        }
    """
    
    # 成功按钮样式
    SUCCESS_BUTTON = """
        QPushButton {
            background-color: #27ae60;
            color: white;
            border: none;
            padding: 8px 20px;
            border-radius: 4px;
            font-weight: bold;
            font-size: 14px;
        }
        QPushButton:hover {
            background-color: #229954;
        }
        QPushButton:pressed {
            background-color: #1e8449;
        }
        QPushButton:disabled {
            background-color: #95a5a6;
            color: white;
        }
    """
    
    # 危险按钮样式
    DANGER_BUTTON = """
        QPushButton {
            background-color: #e74c3c;
            color: white;
            border: none;
            padding: 8px 20px;
            border-radius: 4px;
            font-weight: bold;
            font-size: 14px;
        }
        QPushButton:hover {
            background-color: #c0392b;
        }
        QPushButton:pressed {
            background-color: #a93226;
        }
    """
    
    # 次要按钮样式
    SECONDARY_BUTTON = """
        QPushButton {
            background-color: palette(button);
            color: palette(button-text);
            border: 1px solid palette(mid);
            padding: 6px 15px;
            border-radius: 4px;
            font-size: 13px;
        }
        QPushButton:hover {
            background-color: palette(alternate-base);
            border-color: palette(mid);
        }
        QPushButton:pressed {
            background-color: palette(midlight);
        }
    """
    
    # 分组框样式
    GROUP_BOX = """
        QGroupBox {
            font-weight: bold;
            border: 2px solid palette(mid);
            border-radius: 5px;
            margin-top: 10px;
            padding-top: 10px;
        }
        QGroupBox::title {
            subcontrol-origin: margin;
            left: 10px;
            padding: 0 5px 0 5px;
            background-color: palette(window);
        }
    """
    
    # 输入框样式
    LINE_EDIT = """
        QLineEdit {
            border: 1px solid palette(mid);
            border-radius: 4px;
            padding: 5px 10px;
            font-size: 14px;
            background-color: palette(base);
            color: palette(text);
        }
        QLineEdit:focus {
            border: 2px solid #3498db;
        }
        QLineEdit:disabled {
            background-color: palette(alternate-base);
            color: palette(mid);
        }
    """
    
    # 下拉框样式
    COMBO_BOX = """
        QComboBox {
            border: 1px solid palette(mid);
            border-radius: 4px;
            padding: 5px 10px;
            font-size: 14px;
            background-color: palette(base);
            color: palette(text);
            min-width: 100px;
        }
        QComboBox:hover {
            border: 1px solid palette(mid);
        }
        QComboBox:focus {
            border: 2px solid #3498db;
        }
        QComboBox::drop-down {
            border: none;
            padding-right: 10px;
        }
        QComboBox::down-arrow {
            image: none;
            border-left: 5px solid transparent;
            border-right: 5px solid transparent;
            border-top: 5px solid palette(button-text);
            margin-right: 5px;
        }
        QComboBox QAbstractItemView {
            background-color: palette(base);
            color: palette(text);
            selection-background-color: palette(highlight);
            selection-color: palette(highlighted-text);
        }
    """
    
    # 复选框样式
    CHECK_BOX = """
        QCheckBox {
            spacing: 8px;
            font-size: 14px;
            color: palette(window-text);
        }
        QCheckBox::indicator {
            width: 18px;
            height: 18px;
            border: 2px solid palette(mid);
            border-radius: 3px;
            background-color: palette(base);
        }
        QCheckBox::indicator:checked {
            background-color: #3498db;
            border-color: #3498db;
        }
        QCheckBox::indicator:hover {
            border-color: palette(mid);
        }
    """
    
    # 进度条样式
    PROGRESS_BAR = """
        QProgressBar {
            border: 1px solid palette(mid);
            border-radius: 5px;
            text-align: center;
            height: 25px;
            font-weight: bold;
            background-color: palette(alternate-base);
            color: palette(text);
        }
        QProgressBar::chunk {
            background-color: #3498db;
            border-radius: 4px;
        }
    """
    
    # 表格样式
    TABLE_WIDGET = """
        QTableWidget {
            border: 1px solid palette(mid);
            border-radius: 4px;
            background-color: palette(base);
            color: palette(text);
            gridline-color: palette(alternate-base);
            selection-background-color: palette(highlight);
            selection-color: palette(highlighted-text);
        }
        QTableWidget::item {
            padding: 5px;
        }
        QTableWidget::item:hover {
            background-color: palette(alternate-base);
        }
        QHeaderView::section {
            background-color: palette(window);
            padding: 5px;
            border: none;
            border-bottom: 2px solid palette(mid);
            font-weight: bold;
            color: palette(window-text);
        }
    """
    
    # 列表样式
    LIST_WIDGET = """
        QListWidget {
            border: 1px solid palette(mid);
            border-radius: 4px;
            background-color: palette(base);
            color: palette(text);
            padding: 5px;
        }
        QListWidget::item {
            padding: 5px;
            border-bottom: 1px solid palette(alternate-base);
        }
        QListWidget::item:hover {
            background-color: palette(alternate-base);
        }
        QListWidget::item:selected {
            background-color: palette(highlight);
            color: palette(highlighted-text);
        }
    """
    
    # 标签页样式
    TAB_WIDGET = """
        QTabWidget::pane {
            border: 1px solid palette(mid);
            background-color: palette(base);
            border-radius: 4px;
        }
        QTabBar::tab {
            background-color: palette(alternate-base);
            padding: 8px 15px;
            margin-right: 2px;
            border-top-left-radius: 4px;
            border-top-right-radius: 4px;
            color: palette(button-text);
        }
        QTabBar::tab:selected {
            background-color: palette(base);
            border: 1px solid palette(mid);
            border-bottom: none;
        }
        QTabBar::tab:hover {
            background-color: palette(midlight);
        }
    """
    
    # 滑块样式
    SLIDER = """
        QSlider::groove:horizontal {
            border: 1px solid palette(mid);
            height: 8px;
            background: palette(alternate-base);
            border-radius: 4px;
        }
        QSlider::handle:horizontal {
            background: #3498db;
            border: 1px solid #2980b9;
            width: 18px;
            margin: -5px 0;
            border-radius: 9px;
        }
        QSlider::handle:horizontal:hover {
            background: #2980b9;
        }
    """
    
    # 状态栏样式
    STATUS_BAR = """
        QStatusBar {
            background-color: palette(window);
            border-top: 1px solid palette(mid);
            color: palette(window-text);
            font-size: 13px;
        }
    """
    
    # 工具提示样式
    TOOL_TIP = """
        QToolTip {
            background-color: #2c3e50;
            color: white;
            border: none;
            padding: 5px;
            border-radius: 3px;
            font-size: 13px;
        }
    """
    
    @classmethod
    def apply_theme(cls, widget, theme='default'):
        """应用主题到widget"""
        if theme == 'default':
            widget.setStyleSheet(cls.get_default_theme())
        elif theme == 'dark':
            widget.setStyleSheet(cls.get_dark_theme())
            
    @classmethod
    def get_default_theme(cls):
        """获取默认主题样式表"""
        return f"""
            {cls.MAIN_WINDOW}
            {cls.GROUP_BOX}
            {cls.LINE_EDIT}
            {cls.COMBO_BOX}
            {cls.CHECK_BOX}
            {cls.PROGRESS_BAR}
            {cls.TABLE_WIDGET}
            {cls.LIST_WIDGET}
            {cls.TAB_WIDGET}
            {cls.SLIDER}
            {cls.STATUS_BAR}
            {cls.TOOL_TIP}
        """
        
    @classmethod
    def get_button_style(cls, button_type='primary', color=None):
        """获取按钮样式"""
        styles = {
            'primary': cls.PRIMARY_BUTTON,
            'success': cls.SUCCESS_BUTTON,
            'danger': cls.DANGER_BUTTON,
            'secondary': cls.SECONDARY_BUTTON
        }
        
        style = styles.get(button_type, cls.PRIMARY_BUTTON)
        
        # 如果指定了颜色，使用自定义颜色
        if color:
            style = cls.FUNCTION_BUTTON.format(color=color)
            
        return style
        
    @classmethod
    def get_dark_theme(cls):
        """获取深色主题样式表"""
        return """
            QMainWindow {
                background-color: #1e1e2e;
            }
            QLabel {
                color: #cdd6f4;
            }
            QGroupBox {
                font-weight: bold;
                border: 2px solid #45475a;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
                color: #cdd6f4;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
                background-color: #1e1e2e;
            }
            QLineEdit {
                border: 1px solid #45475a;
                border-radius: 4px;
                padding: 5px 10px;
                font-size: 14px;
                background-color: #313244;
                color: #cdd6f4;
            }
            QLineEdit:focus {
                border: 2px solid #89b4fa;
            }
            QLineEdit:disabled {
                background-color: #181825;
                color: #6c7086;
            }
            QComboBox {
                border: 1px solid #45475a;
                border-radius: 4px;
                padding: 5px 10px;
                font-size: 14px;
                background-color: #313244;
                color: #cdd6f4;
                min-width: 100px;
            }
            QComboBox:hover {
                border: 1px solid #6c7086;
            }
            QComboBox:focus {
                border: 2px solid #89b4fa;
            }
            QComboBox::drop-down {
                border: none;
                padding-right: 10px;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 5px solid #cdd6f4;
                margin-right: 5px;
            }
            QComboBox QAbstractItemView {
                background-color: #313244;
                color: #cdd6f4;
                selection-background-color: #45475a;
            }
            QCheckBox {
                spacing: 8px;
                font-size: 14px;
                color: #cdd6f4;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border: 2px solid #45475a;
                border-radius: 3px;
                background-color: #313244;
            }
            QCheckBox::indicator:checked {
                background-color: #89b4fa;
                border-color: #89b4fa;
            }
            QCheckBox::indicator:hover {
                border-color: #6c7086;
            }
            QProgressBar {
                border: 1px solid #45475a;
                border-radius: 5px;
                text-align: center;
                height: 25px;
                font-weight: bold;
                background-color: #313244;
                color: #cdd6f4;
            }
            QProgressBar::chunk {
                background-color: #89b4fa;
                border-radius: 4px;
            }
            QTableWidget {
                border: 1px solid #45475a;
                border-radius: 4px;
                background-color: #313244;
                gridline-color: #45475a;
                selection-background-color: #89b4fa;
                selection-color: #1e1e2e;
                color: #cdd6f4;
            }
            QTableWidget::item {
                padding: 5px;
            }
            QTableWidget::item:hover {
                background-color: #45475a;
            }
            QHeaderView::section {
                background-color: #1e1e2e;
                padding: 5px;
                border: none;
                border-bottom: 2px solid #45475a;
                font-weight: bold;
                color: #cdd6f4;
            }
            QListWidget {
                border: 1px solid #45475a;
                border-radius: 4px;
                background-color: #313244;
                padding: 5px;
                color: #cdd6f4;
            }
            QListWidget::item {
                padding: 5px;
                border-bottom: 1px solid #45475a;
            }
            QListWidget::item:hover {
                background-color: #45475a;
            }
            QListWidget::item:selected {
                background-color: #89b4fa;
                color: #1e1e2e;
            }
            QTabWidget::pane {
                border: 1px solid #45475a;
                background-color: #313244;
                border-radius: 4px;
            }
            QTabBar::tab {
                background-color: #181825;
                padding: 8px 15px;
                margin-right: 2px;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
                color: #cdd6f4;
            }
            QTabBar::tab:selected {
                background-color: #313244;
                border: 1px solid #45475a;
                border-bottom: none;
            }
            QTabBar::tab:hover {
                background-color: #45475a;
            }
            QSlider::groove:horizontal {
                border: 1px solid #45475a;
                height: 8px;
                background: #313244;
                border-radius: 4px;
            }
            QSlider::handle:horizontal {
                background: #89b4fa;
                border: 1px solid #74c7ec;
                width: 18px;
                margin: -5px 0;
                border-radius: 9px;
            }
            QSlider::handle:horizontal:hover {
                background: #74c7ec;
            }
            QStatusBar {
                background-color: #1e1e2e;
                border-top: 1px solid #45475a;
                color: #6c7086;
                font-size: 13px;
            }
            QToolTip {
                background-color: #313244;
                color: #cdd6f4;
                border: 1px solid #45475a;
                padding: 5px;
                border-radius: 3px;
                font-size: 13px;
            }
            QPushButton {
                background-color: #313244;
                color: #cdd6f4;
                border: 1px solid #45475a;
                padding: 6px 15px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #45475a;
                border-color: #6c7086;
            }
            QPushButton:pressed {
                background-color: #585b70;
            }
            QPushButton:disabled {
                background-color: #181825;
                color: #6c7086;
            }
            QScrollBar:vertical {
                border: none;
                background: #1e1e2e;
                width: 12px;
                margin: 0px;
            }
            QScrollBar::handle:vertical {
                background: #45475a;
                min-height: 20px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical:hover {
                background: #6c7086;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            QScrollBar:horizontal {
                border: none;
                background: #1e1e2e;
                height: 12px;
                margin: 0px;
            }
            QScrollBar::handle:horizontal {
                background: #45475a;
                min-width: 20px;
                border-radius: 6px;
            }
            QScrollBar::handle:horizontal:hover {
                background: #6c7086;
            }
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
                width: 0px;
            }
            QMenu {
                background-color: #313244;
                color: #cdd6f4;
                border: 1px solid #45475a;
                border-radius: 4px;
            }
            QMenu::item {
                padding: 5px 20px;
            }
            QMenu::item:selected {
                background-color: #45475a;
            }
            QMenu::separator {
                height: 1px;
                background: #45475a;
                margin: 5px 0;
            }
        """
