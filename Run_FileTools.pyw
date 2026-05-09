# -*- coding: utf-8 -*-
"""
Windows 双击启动入口（无控制台窗口）。

说明：
- 依赖系统对 .pyw 的文件关联（通常随 Python 安装自动完成）。
- 启动失败时，建议改用 `启动程序(调试模式).bat` 查看错误信息。
"""
import os
import sys

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT_DIR)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import main as _main

_main.main()


