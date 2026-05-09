# -*- coding: utf-8 -*-
"""
Everything 搜索生成器界面
"""
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QLineEdit, QGroupBox, QComboBox, 
    QScrollArea, QMessageBox, QMenu, QApplication, 
    QSplitter, QFrame
)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer
from PyQt6.QtGui import QFont, QColor, QAction
from core.everything_utils import EverythingUtils
from gui.styles import AppStyles

class EveryRuleRow(QWidget):
    """Everything 单行规则组件"""
    
    changed = pyqtSignal()
    removed = pyqtSignal(QWidget)
    
    def __init__(self, parent=None, is_first=False):
        super().__init__(parent)
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(0, 5, 0, 5)
        self.layout.setSpacing(10)
        
        # 1. 逻辑关系
        self.logic_combo = QComboBox()
        if is_first:
            self.logic_combo.addItems(["查找"])
            self.logic_combo.setEnabled(False)
        else:
            self.logic_combo.addItems(["并且 (空格)", "或者 (|)", "排除 (!)"])
        self.logic_combo.setFixedWidth(120)
        self.logic_combo.currentIndexChanged.connect(self.emit_changed)
        self.layout.addWidget(self.logic_combo)
        
        # 2. 筛选类型
        self.type_combo = QComboBox()
        self.type_combo.addItems(EverythingUtils.TYPES.keys())
        self.type_combo.setFixedWidth(120)
        self.type_combo.currentIndexChanged.connect(self.on_type_changed)
        self.layout.addWidget(self.type_combo)
        
        # 3. 操作符 (根据类型动态变)
        self.op_combo = QComboBox()
        self.op_combo.setFixedWidth(120)
        self.op_combo.currentIndexChanged.connect(self.emit_changed)
        self.layout.addWidget(self.op_combo)
        
        # 4. 值输入 (输入框或下拉框，动态变)
        self.value_stack = QWidget() # 容器
        self.stack_layout = QHBoxLayout(self.value_stack)
        self.stack_layout.setContentsMargins(0,0,0,0)
        
        self.value_edit = QLineEdit()
        self.value_edit.setPlaceholderText("输入值...")
        self.value_edit.textChanged.connect(self.emit_changed)
        
        self.value_combo = QComboBox()
        self.value_combo.currentIndexChanged.connect(self.emit_changed)
        self.value_combo.setVisible(False)
        
        self.stack_layout.addWidget(self.value_edit)
        self.stack_layout.addWidget(self.value_combo)
        self.layout.addWidget(self.value_stack)
        
        # 5. 删除按钮
        if not is_first:
            self.del_btn = QPushButton("×")
            self.del_btn.setFixedSize(30, 30)
            self.del_btn.setStyleSheet("QPushButton { color: #e74c3c; font-weight: bold; border: 1px solid #bdc3c7; border-radius: 4px; background-color: transparent; } QPushButton:hover { background-color: rgba(231, 76, 60, 0.1); border-color: #e74c3c; }")
            self.del_btn.clicked.connect(lambda: self.removed.emit(self))
            self.layout.addWidget(self.del_btn)
        else:
            spacer = QWidget()
            spacer.setFixedSize(30, 30)
            self.layout.addWidget(spacer)
            
        # 初始化状态
        self.on_type_changed(0)

    def on_type_changed(self, index):
        """类型改变时更新操作符和值控件"""
        type_name = self.type_combo.currentText()
        config = EverythingUtils.TYPES.get(type_name, {})
        
        # 更新操作符
        self.op_combo.blockSignals(True)
        self.op_combo.clear()
        self.op_combo.addItems(config.get("ops", []))
        self.op_combo.blockSignals(False)
        
        # 更新值控件
        self.value_combo.blockSignals(True)
        self.value_edit.blockSignals(True)
        
        if "values" in config:
            # 使用下拉选择
            self.value_edit.setVisible(False)
            self.value_combo.setVisible(True)
            self.value_combo.clear()
            
            values = config["values"]
            if isinstance(values, dict):
                self.value_combo.addItems(values.keys())
            else:
                self.value_combo.addItems(values)
        else:
            # 使用文本输入
            self.value_edit.setVisible(True)
            self.value_combo.setVisible(False)
            self.value_edit.clear()
            
            # 设置占位符提示
            if type_name == "文件大小":
                self.value_edit.setPlaceholderText("例如: 10mb, 1gb")
            elif type_name == "扩展名":
                self.value_edit.setPlaceholderText("例如: jpg;png")
            else:
                self.value_edit.setPlaceholderText("输入搜索内容...")
                
        self.value_combo.blockSignals(False)
        self.value_edit.blockSignals(False)
        self.emit_changed()

    def emit_changed(self):
        self.changed.emit()

    def get_query_part(self):
        """生成当前行的搜索片段"""
        type_name = self.type_combo.currentText()
        config = EverythingUtils.TYPES.get(type_name, {})
        prefix = config.get("prefix", "")
        op = self.op_combo.currentText()
        
        # 获取值
        if self.value_combo.isVisible():
            val_key = self.value_combo.currentText()
            values = config.get("values")
            if isinstance(values, dict):
                value = values[val_key] # 获取对应代码
                # 特殊情况：如果值本身包含了前缀（如 file:），则不需要再加 prefix
                if value.endswith(":"): 
                    return value # 直接返回如 "file:"
                return f"{prefix}{value}"
            else:
                # 列表形式，值即为选项的一部分（通常只取第一部分如果没冒号）
                value = val_key.split(" ")[0]
        else:
            value = self.value_edit.text().strip()
            if not value and type_name != "文件名": return "" # 文件名允许为空（即不生成）
            
        # 根据操作符构建
        if type_name == "文件名":
            if op == "完全匹配": return f'exact:"{value}"'
            elif op == "开头是": return f'startwith:"{value}"'
            elif op == "结尾是": return f'endwith:"{value}"'
            elif op == "正则匹配": return f'regex:{value}'
            else: return f'"{value}"' if " " in value else value
            
        elif type_name in ["文件大小", "修改时间", "创建时间"]:
            if op.startswith("大于") or op.startswith("之后"): return f"{prefix}>{value}"
            elif op.startswith("小于") or op.startswith("之前"): return f"{prefix}<{value}"
            elif op == "等于" or op == "是": return f"{prefix}{value}"
            elif op.startswith("介于"): return f"{prefix}{value}" # 用户需输入范围如 10mb-20mb
            
        elif type_name == "路径":
            if op == "开头是": return f'path:"{value}"'
            else: return f'path:"{value}"' # Everything 默认 path: 就是包含
            
        # 默认处理
        return f"{prefix}{value}"

    def get_logic(self):
        txt = self.logic_combo.currentText()
        if "空格" in txt: return " "
        if "|" in txt: return " | "
        if "!" in txt: return " !"
        return " "


class EverythingGeneratorUI(QWidget):
    """Everything 搜索生成器主窗口"""
    
    finished = pyqtSignal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.rule_rows = []
        self.init_ui()
        
    def init_ui(self):
        # self.setWindowTitle("Everything 搜索生成器")
        # self.setGeometry(100, 100, 1000, 700)
        
        # 应用全局主题
        AppStyles.apply_theme(self, 'dark')
        
        # central_widget = QWidget()
        # self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(15)
        main_layout.setContentsMargins(20, 20, 20, 20)

        info_label = QLabel(
            "说明：这里仅生成 Everything 查询语法，不会在本机执行搜索。"
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: #a6adc8; font-size: 12px;")
        main_layout.addWidget(info_label)
        
        # === 顶部：结果预览 ===
        result_group = QGroupBox("生成结果")
        result_group.setMaximumHeight(100)
        result_layout = QHBoxLayout()
        result_layout.setContentsMargins(10, 15, 10, 15)
        
        self.output_edit = QLineEdit()
        self.output_edit.setReadOnly(False)
        self.output_edit.setFont(QFont("Consolas", 14))
        result_layout.addWidget(self.output_edit)
        
        copy_btn = QPushButton("复制")
        copy_btn.setFixedSize(80, 38)
        copy_btn.setStyleSheet(AppStyles.get_button_style('success'))
        copy_btn.clicked.connect(self.copy_result)
        result_layout.addWidget(copy_btn)
        
        result_group.setLayout(result_layout)
        main_layout.addWidget(result_group)
        
        # === 中部：规则构建器 ===
        builder_group = QGroupBox("规则构建器")
        builder_layout = QVBoxLayout()
        
        # 工具栏
        toolbar = QHBoxLayout()
        add_btn = QPushButton("＋ 添加规则")
        add_btn.setStyleSheet(AppStyles.get_button_style('primary'))
        add_btn.clicked.connect(lambda: self.add_rule_row())
        toolbar.addWidget(add_btn)
        
        # 常用模版菜单
        preset_btn = QPushButton("常用场景 ▼")
        preset_menu = QMenu(self)
        for category, presets in EverythingUtils.PRESETS.items():
            cat_menu = preset_menu.addMenu(category)
            for name, code in presets.items():
                action = QAction(name, self)
                action.triggered.connect(lambda checked, c=code: self.load_preset(c))
                cat_menu.addAction(action)
        preset_btn.setMenu(preset_menu)
        toolbar.addWidget(preset_btn)
        
        toolbar.addStretch()
        builder_layout.addLayout(toolbar)
        
        # 滚动区域
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        # scroll.setStyleSheet("border: none;") 
        
        self.rules_widget = QWidget()
        self.rules_layout = QVBoxLayout(self.rules_widget)
        self.rules_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.rules_layout.setSpacing(5)
        
        scroll.setWidget(self.rules_widget)
        builder_layout.addWidget(scroll)
        
        builder_group.setLayout(builder_layout)
        main_layout.addWidget(builder_group)
        
        # 初始规则
        self.add_rule_row(is_first=True)
        
    def add_rule_row(self, is_first=False):
        """添加一行规则"""
        row = EveryRuleRow(self.rules_widget, is_first)
        row.changed.connect(self.compile_rules)
        row.removed.connect(self.remove_rule_row)
        
        self.rules_layout.addWidget(row)
        self.rule_rows.append(row)
        
        # 自动滚动
        if not is_first:
            QTimer.singleShot(10, lambda: self.rules_widget.parent().parent().verticalScrollBar().setValue(
                self.rules_widget.parent().parent().verticalScrollBar().maximum()
            ))
            
        self.compile_rules()
        
    def remove_rule_row(self, row):
        if row in self.rule_rows:
            self.rule_rows.remove(row)
            self.rules_layout.removeWidget(row)
            row.deleteLater()
            self.compile_rules()
            
    def compile_rules(self):
        """编译所有规则"""
        query = ""
        for i, row in enumerate(self.rule_rows):
            part = row.get_query_part()
            if not part: continue
            
            if i == 0:
                query += part
            else:
                logic = row.get_logic()
                query += logic + part
                
        self.output_edit.setText(query)
        
    def load_preset(self, code):
        """加载预设"""
        self.output_edit.setText(code)
        # 这里不反向解析到Builder，只覆盖结果
        
    def copy_result(self):
        clipboard = QApplication.clipboard()
        clipboard.setText(self.output_edit.text())
        QMessageBox.information(self, "复制成功", "搜索语句已复制到剪贴板")
        
    def closeEvent(self, event):
        self.finished.emit()
        event.accept()

