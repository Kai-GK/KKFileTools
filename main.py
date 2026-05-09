#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
文件整理工具主程序
"""
import sys
import os

# --- 环境检查 ---
try:
    from core.env_checker import check_environment, print_install_guide
    is_ok, missing_req, missing_opt = check_environment()
    
    if not is_ok:
        print_install_guide(missing_req, missing_opt)
        input("按回车键退出...")
        sys.exit(1)
        
    # 如果只有可选依赖缺失，可以在控制台提示一下，但继续运行
    if missing_opt:
        print(f"提示: 可选模块未安装: {', '.join(missing_opt)} (不影响主功能)")
        
except ImportError:
    # 极端情况：连 core.env_checker 都导不进来（理论上不应发生，除非文件丢失）
    print("错误：无法加载环境检查模块。请确保项目文件完整。")
    print("尝试运行: pip install PyQt6 Pillow")
    input("按回车键退出...")
    sys.exit(1)
# ----------------

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt
from gui.main_window import MainWindow

def main():
    # 启用高DPI支持
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setApplicationName("文件整理工具")
    
    # 创建并显示主窗口
    window = MainWindow()
    window.show()
    
    # 运行应用
    sys.exit(app.exec())

if __name__ == '__main__':
    main() 