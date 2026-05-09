# -*- coding: utf-8 -*-
"""
正则表达式生成器界面 (重构版)
"""
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QLineEdit, QTextEdit, QGroupBox, QComboBox, 
    QScrollArea, QMessageBox, QSpinBox, QMenu, QApplication, 
    QCheckBox, QSplitter, QFrame, QSizePolicy
)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer
from PyQt6.QtGui import QFont, QColor, QTextCharFormat, QSyntaxHighlighter, QAction
import re
from core.regex_utils import RegexUtils
from gui.styles import AppStyles

class RegexHighlighter(QSyntaxHighlighter):
    """正则匹配高亮器"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.pattern = None
        self.format = QTextCharFormat()
        # 适配深色模式的高亮颜色
        self.format.setBackground(QColor("#3d59a1"))  # 深蓝色背景
        self.format.setForeground(QColor("#ffffff"))  # 白色文字
        self.format.setFontWeight(QFont.Weight.Bold)

    def set_pattern(self, pattern_str):
        self.pattern = pattern_str
        self.rehighlight()


    def highlightBlock(self, text):
        if not self.pattern:
            return
        
        try:
            regex = re.compile(self.pattern)
            for match in regex.finditer(text):
                self.setFormat(match.start(), match.end() - match.start(), self.format)
        except:
            pass

class RuleRow(QWidget):
    """单行规则组件"""
    
    # 信号：内容改变时通知主窗口重新编译
    changed = pyqtSignal()
    removed = pyqtSignal(QWidget)
    
    def __init__(self, parent=None, is_first=False):
        super().__init__(parent)
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(0, 5, 0, 5)
        self.layout.setSpacing(10)
        
        # 1. 逻辑关系 (Logic)
        self.logic_combo = QComboBox()
        if is_first:
            self.logic_combo.addItems(["匹配"])
            self.logic_combo.setEnabled(False) # 第一行固定
        else:
            self.logic_combo.addItems([
                "并且 (AND)", 
                "或者 (OR)", 
                "不包含 (NOT)", 
                "后面跟随 (Lookahead)",
                "后面不能是 (Negative Lookahead)"
            ])
        self.logic_combo.setFixedWidth(140)
        self.logic_combo.currentIndexChanged.connect(self.emit_changed)
        self.layout.addWidget(self.logic_combo)
        
        # 2. 匹配类型 (Type)
        self.type_combo = QComboBox()
        self.type_combo.addItems([
            "特定文本", 
            "任意字符", 
            "数字", 
            "字母", 
            "汉字",
            "空白符",
            "非数字",
            "单词边界",
            "自定义正则"
        ])
        self.type_combo.setFixedWidth(120)
        self.type_combo.currentIndexChanged.connect(self.on_type_changed)
        self.layout.addWidget(self.type_combo)
        
        # 3. 内容/参数 (Content)
        self.content_edit = QLineEdit()
        self.content_edit.setPlaceholderText("输入文本...")
        self.content_edit.textChanged.connect(self.emit_changed)
        self.layout.addWidget(self.content_edit)
        
        # 4. 重复次数 (Quantifier)
        self.quant_combo = QComboBox()
        self.quant_combo.addItems([
            "1次", 
            "1次或多次 (+)", 
            "0次或多次 (*)", 
            "0次或1次 (?)", 
            "指定次数..."
        ])
        self.quant_combo.setFixedWidth(120)
        self.quant_combo.currentIndexChanged.connect(self.on_quant_changed)
        self.layout.addWidget(self.quant_combo)
        
        # 5. 指定次数参数 (默认隐藏)
        self.quant_spin_min = QSpinBox()
        self.quant_spin_min.setRange(0, 999)
        self.quant_spin_min.setSuffix(" 次(最少)")
        self.quant_spin_min.setVisible(False)
        self.quant_spin_min.valueChanged.connect(self.emit_changed)
        self.layout.addWidget(self.quant_spin_min)
        
        self.quant_spin_max = QSpinBox()
        self.quant_spin_max.setRange(0, 999)
        self.quant_spin_max.setSuffix(" 次(最多,0不限)")
        self.quant_spin_max.setVisible(False)
        self.quant_spin_max.valueChanged.connect(self.emit_changed)
        self.layout.addWidget(self.quant_spin_max)
        
        # 6. 删除按钮
        if not is_first:
            self.del_btn = QPushButton("×")
            self.del_btn.setFixedSize(30, 30)
            # 使用全局危险按钮样式，或者简单的红色文字
            self.del_btn.setStyleSheet("QPushButton { color: #e74c3c; font-weight: bold; border: 1px solid #bdc3c7; border-radius: 4px; background-color: transparent; } QPushButton:hover { background-color: rgba(231, 76, 60, 0.1); border-color: #e74c3c; }")
            self.del_btn.clicked.connect(lambda: self.removed.emit(self))
            self.layout.addWidget(self.del_btn)
        else:
            # 占位，保持对齐
            spacer = QWidget()
            spacer.setFixedSize(30, 30)
            self.layout.addWidget(spacer)

    def on_type_changed(self, index):
        """类型改变时调整输入框状态"""
        type_text = self.type_combo.currentText()
        needs_input = type_text in ["特定文本", "自定义正则"]
        self.content_edit.setEnabled(needs_input)
        if not needs_input:
            self.content_edit.clear()
        self.emit_changed()

    def on_quant_changed(self, index):
        """重复选项改变时"""
        is_custom = self.quant_combo.currentText() == "指定次数..."
        self.quant_spin_min.setVisible(is_custom)
        self.quant_spin_max.setVisible(is_custom)
        self.emit_changed()

    def emit_changed(self):
        self.changed.emit()

    def get_pattern(self):
        """生成当前行的正则片段"""
        # 1. 获取基础模式
        type_idx = self.type_combo.currentIndex()
        text = self.content_edit.text()
        
        pattern = ""
        if type_idx == 0: # 特定文本
            pattern = re.escape(text) if text else ""
        elif type_idx == 1: # 任意字符
            pattern = "."
        elif type_idx == 2: # 数字
            pattern = r"\d"
        elif type_idx == 3: # 字母
            pattern = "[a-zA-Z]"
        elif type_idx == 4: # 汉字
            pattern = r"[\u4e00-\u9fa5]"
        elif type_idx == 5: # 空白符
            pattern = r"\s"
        elif type_idx == 6: # 非数字
            pattern = r"\D"
        elif type_idx == 7: # 单词边界
            pattern = r"\b"
        elif type_idx == 8: # 自定义正则
            pattern = text
            
        if not pattern and type_idx != 8: # 允许自定义正则为空? 暂时不处理
            return ""

        # 2. 应用重复次数
        # 单词边界通常不需要重复次数，但这由用户决定
        quant_idx = self.quant_combo.currentIndex()
        if quant_idx == 1: pattern += "+"
        elif quant_idx == 2: pattern += "*"
        elif quant_idx == 3: pattern += "?"
        elif quant_idx == 4:
            min_v = self.quant_spin_min.value()
            max_v = self.quant_spin_max.value()
            if max_v == 0:
                pattern += f"{{{min_v},}}"
            elif min_v == max_v:
                pattern += f"{{{min_v}}}"
            else:
                pattern += f"{{{min_v},{max_v}}}"
                
        # 3. 包装分组 (如果需要重复修饰多字符，最好加括号，这里简化处理)
        if len(pattern) > 1 and not pattern.startswith("[") and not pattern.startswith("\\") and quant_idx > 0:
             # 简单的启发式：如果应用了量词且原模式不仅仅是一个转义符或字符集，可能需要分组
             # 这里为安全起见，对于特定文本，如果长度>1且有量词，应该用非捕获分组
             if type_idx == 0 and len(text) > 1:
                 pattern = f"(?:{re.escape(text)})" + pattern[len(re.escape(text)):]

        return pattern

    def get_logic(self):
        return self.logic_combo.currentIndex()


class RegexGeneratorUI(QWidget):
    """正则表达式生成器界面 (嵌入版)"""
    
    # finished 信号在此模式下可能不由子页面发射，但保留以兼容旧逻辑
    finished = pyqtSignal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.rule_rows = []
        self.init_ui()
        
    def init_ui(self):
        # 移除 setWindowTitle 等窗口级设置，因为现在是 QWidget
        # self.setWindowTitle("正则表达式生成器")
        # self.setGeometry(100, 100, 1100, 750)
        
        # 应用全局主题 (可以保留，或者由父窗口统一管理)
        AppStyles.apply_theme(self, 'dark')
        
        # 移除 setCentralWidget，改为直接设置布局
        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(15)
        main_layout.setContentsMargins(20, 20, 20, 20)
        
        # === 顶部：结果展示区 (紧凑) ===
        result_group = QGroupBox("生成结果")
        result_group.setMaximumHeight(120)
        result_layout = QHBoxLayout()
        result_layout.setContentsMargins(10, 10, 10, 10)
        
        self.regex_output = QLineEdit()
        self.regex_output.setReadOnly(False) # 允许手动微调
        self.regex_output.setFont(QFont("Consolas", 14))
        # 移除硬编码样式，使用全局样式
        # self.regex_output.setStyleSheet("padding: 5px; border: 2px solid #3498db; border-radius: 4px; color: #2c3e50;")
        self.regex_output.textChanged.connect(self.on_manual_regex_changed)
        result_layout.addWidget(self.regex_output)
        
        copy_btn = QPushButton("复制")
        copy_btn.setFixedSize(80, 35)
        copy_btn.setStyleSheet(AppStyles.get_button_style('success'))
        copy_btn.clicked.connect(self.copy_regex)
        result_layout.addWidget(copy_btn)
        
        result_group.setLayout(result_layout)
        main_layout.addWidget(result_group)
        
        # === 中间：可视化构建器 (Splitter 上半部分) ===
        # 使用 Splitter 将构建器和测试区分隔
        splitter = QSplitter(Qt.Orientation.Vertical)
        
        builder_container = QWidget()
        builder_layout = QVBoxLayout(builder_container)
        builder_layout.setContentsMargins(0, 0, 0, 0)
        
        # 工具栏
        toolbar_layout = QHBoxLayout()
        add_rule_btn = QPushButton("＋ 添加规则")
        add_rule_btn.setStyleSheet(AppStyles.get_button_style('primary'))
        add_rule_btn.clicked.connect(lambda: self.add_rule_row())
        toolbar_layout.addWidget(add_rule_btn)
        
        self.case_check = QCheckBox("忽略大小写 (?i)")
        self.case_check.stateChanged.connect(self.compile_rules)
        toolbar_layout.addWidget(self.case_check)
        
        self.anchor_start_check = QCheckBox("匹配行首 (^)")
        self.anchor_start_check.stateChanged.connect(self.compile_rules)
        toolbar_layout.addWidget(self.anchor_start_check)
        
        self.anchor_end_check = QCheckBox("匹配行尾 ($)")
        self.anchor_end_check.stateChanged.connect(self.compile_rules)
        toolbar_layout.addWidget(self.anchor_end_check)
        
        toolbar_layout.addStretch()
        
        # 常用模版下拉菜单
        preset_btn = QPushButton("常用模版 ▼")
        # preset_btn.setStyleSheet(AppStyles.get_button_style('secondary'))
        preset_menu = QMenu(self)
        for category, presets in RegexUtils.PRESETS.items():
            cat_menu = preset_menu.addMenu(category)
            for name, pattern in presets.items():
                action = QAction(name, self)
                # 使用闭包捕获 pattern
                action.triggered.connect(lambda checked, p=pattern: self.load_preset(p))
                cat_menu.addAction(action)
        preset_btn.setMenu(preset_menu)
        toolbar_layout.addWidget(preset_btn)
        
        builder_layout.addLayout(toolbar_layout)
        
        # 规则列表滚动区
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        # 移除硬编码的白色背景
        # scroll.setStyleSheet("QScrollArea { border: 1px solid #bdc3c7; border-radius: 4px; background-color: white; }")
        
        self.rules_widget = QWidget()
        # 移除硬编码的白色背景
        # self.rules_widget.setStyleSheet("background-color: white;")
        self.rules_layout = QVBoxLayout(self.rules_widget)
        self.rules_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.rules_layout.setSpacing(5)
        
        scroll.setWidget(self.rules_widget)
        builder_layout.addWidget(scroll)
        
        splitter.addWidget(builder_container)
        
        # === 底部：实时测试 (Splitter 下半部分) ===
        test_group = QGroupBox("实时测试")
        test_layout = QVBoxLayout()
        test_layout.setContentsMargins(10, 10, 10, 10)
        
        self.test_input = QTextEdit()
        self.test_input.setPlaceholderText("在此输入测试文本，匹配内容将被高亮显示...")
        self.test_input.setFont(QFont("Consolas", 11))
        test_layout.addWidget(self.test_input)
        
        self.match_status = QLabel("匹配数: 0")
        test_layout.addWidget(self.match_status)
        
        test_group.setLayout(test_layout)
        splitter.addWidget(test_group)
        
        # 设置 Splitter 比例 (构建器占更多空间)
        splitter.setStretchFactor(0, 6)
        splitter.setStretchFactor(1, 4)
        
        main_layout.addWidget(splitter)
        
        # 初始化
        self.highlighter = RegexHighlighter(self.test_input.document())
        self.test_input.textChanged.connect(self.update_match_status)
        
        # 添加初始规则行
        self.add_rule_row(is_first=True)

    def add_rule_row(self, is_first=False):
        """添加一行规则"""
        row = RuleRow(self.rules_widget, is_first)
        row.changed.connect(self.compile_rules)
        row.removed.connect(self.remove_rule_row)
        
        self.rules_layout.addWidget(row)
        self.rule_rows.append(row)
        
        # 如果不是第一行，自动滚动到底部
        if not is_first:
            # 使用 timer 确保布局刷新后滚动
            QTimer.singleShot(10, lambda: self.rules_widget.parent().parent().verticalScrollBar().setValue(
                self.rules_widget.parent().parent().verticalScrollBar().maximum()
            ))
            
        self.compile_rules()

    def remove_rule_row(self, row_widget):
        """移除规则行"""
        if row_widget in self.rule_rows:
            self.rule_rows.remove(row_widget)
            self.rules_layout.removeWidget(row_widget)
            row_widget.deleteLater()
            self.compile_rules()

    def compile_rules(self):
        """将所有规则行编译为正则表达式"""
        full_pattern = ""
        
        for i, row in enumerate(self.rule_rows):
            pattern = row.get_pattern()
            if not pattern: continue
            
            # 第一行不需要逻辑连接符（虽然逻辑组件禁用了，但为了逻辑统一）
            if i == 0:
                full_pattern += pattern
                continue
                
            logic = row.get_logic() # 0:并且, 1:或者, 2:不包含, 3:后面跟随, 4:后面不能是
            
            if logic == 0: # 并且 (AND)
                full_pattern += pattern
            elif logic == 1: # 或者 (OR)
                # 这是一个简化的处理，真正的OR可能需要把前面的部分也包起来
                # 为了简单易用，这里假设用户的意图是 (前面所有 | 当前) 
                # 或者 (上一个 | 当前)，这取决于用户的理解。
                # 更稳妥的方式是：A|B
                if full_pattern:
                    full_pattern += "|" + pattern
                else:
                    full_pattern += pattern
            elif logic == 2: # 不包含 (NOT - 负向预查? 不完全是，这通常指排除)
                # 这里的“不包含”对于拼接式正则比较难定义位置。
                # 假设用户想说：前面那些东西之后，不能是这个模式
                full_pattern += f"(?!{pattern})"
            elif logic == 3: # 后面跟随 (Lookahead)
                full_pattern += f"(?={pattern})"
            elif logic == 4: # 后面不能是
                full_pattern += f"(?!{pattern})"
        
        # 应用全局修饰符
        prefix = ""
        if self.case_check.isChecked():
            prefix += "(?i)"
        if self.anchor_start_check.isChecked():
            prefix += "^"
            
        suffix = ""
        if self.anchor_end_check.isChecked():
            suffix += "$"
            
        final_regex = prefix + full_pattern + suffix
        
        # 只有在非手动编辑模式下才自动更新 (简单起见，这里总是更新，除非用户正在聚焦输入框)
        if not self.regex_output.hasFocus():
            self.regex_output.setText(final_regex)
            
        # 触发高亮更新
        self.highlighter.set_pattern(final_regex)
        self.update_match_status()

    def load_preset(self, pattern):
        """加载常用模版"""
        # 模版直接覆盖当前正则，不走构建器（因为反解析太难）
        # 或者：清空构建器，添加一个“自定义正则”行填入模版
        
        # 方法1：清空并添加一行自定义
        # 清除现有行（除了第一行，或重置第一行）
        while len(self.rule_rows) > 1:
            self.remove_rule_row(self.rule_rows[-1])
            
        first_row = self.rule_rows[0]
        first_row.type_combo.setCurrentIndex(8) # 自定义正则
        first_row.content_edit.setText(pattern)
        first_row.quant_combo.setCurrentIndex(0) # 1次
        
        # 重置全局开关
        self.case_check.setChecked("(?i)" in pattern)
        self.anchor_start_check.setChecked(pattern.startswith("^"))
        self.anchor_end_check.setChecked(pattern.endswith("$"))
        
        self.compile_rules()

    def on_manual_regex_changed(self, text):
        """手动修改正则时更新高亮"""
        self.highlighter.set_pattern(text)
        self.update_match_status()

    def update_match_status(self):
        """更新匹配统计"""
        pattern = self.regex_output.text()
        text = self.test_input.toPlainText()
        
        if not pattern or not text:
            self.match_status.setText("匹配数: 0")
            return
            
        try:
            count = len(list(re.finditer(pattern, text)))
            self.match_status.setText(f"匹配数: {count}")
            if count > 0:
                self.match_status.setStyleSheet("font-weight: bold; color: #27ae60;") 
            else:
                self.match_status.setStyleSheet("font-weight: bold; color: #e74c3c;")
        except Exception as e:
            self.match_status.setText(f"正则语法错误: {str(e)}")
            self.match_status.setStyleSheet("font-weight: bold; color: #c0392b;")

    def copy_regex(self):
        clipboard = QApplication.clipboard()
        clipboard.setText(self.regex_output.text())
        QMessageBox.information(self, "复制成功", "正则表达式已复制到剪贴板")

    def closeEvent(self, event):
        self.finished.emit()
        event.accept()
