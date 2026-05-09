# -*- coding: utf-8 -*-
"""
测试拖拽功能
"""

import sys
import os
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QMimeData, QUrl, Qt, QPointF
from PyQt6.QtGui import QDragEnterEvent, QDropEvent

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gui.duplicate_finder_ui import DuplicateFinderUI, MultiPathSelector


def test_multi_path_selector_drag_drop():
    """测试 MultiPathSelector 的拖拽功能。"""
    app = QApplication(sys.argv)

    # 创建 MultiPathSelector 实例
    selector = MultiPathSelector()
    selector.show()

    # 创建模拟的拖拽事件
    mime_data = QMimeData()
    # 添加一个文件夹路径（使用当前目录作为测试）
    current_dir = os.path.dirname(os.path.abspath(__file__))
    mime_data.setUrls([QUrl.fromLocalFile(current_dir)])

    # 创建拖拽进入事件
    drag_enter_event = QDragEnterEvent(
        selector.rect().center(),
        Qt.DropAction.CopyAction,
        mime_data,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )

    # 测试 dragEnterEvent
    selector.dragEnterEvent(drag_enter_event)
    print("dragEnterEvent 处理完成")

    # 创建放下事件
    drop_event = QDropEvent(
        QPointF(selector.rect().center()),
        Qt.DropAction.CopyAction,
        mime_data,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )

    # 测试 dropEvent
    selector.dropEvent(drop_event)
    print("dropEvent 处理完成")

    # 检查路径是否被添加
    paths, flags = selector.get_paths_and_flags()
    print(f"添加的路径: {paths}")
    print(f"递归标志: {flags}")

    normalized_current_dir = os.path.normpath(current_dir)
    normalized_paths = [os.path.normpath(p) for p in paths]
    if normalized_current_dir in normalized_paths:
        print("[OK] MultiPathSelector 拖拽功能正常")
    else:
        print("[FAIL] MultiPathSelector 拖拽功能异常")

    app.quit()


def test_duplicate_finder_ui_drag_drop():
    """测试 DuplicateFinderUI 的拖拽功能。"""
    app = QApplication(sys.argv)

    # 创建 DuplicateFinderUI 实例
    finder = DuplicateFinderUI()
    finder.show()

    # 测试模式一：文件夹拖拽
    print("\n=== 测试模式一：文件夹拖拽 ===")
    mime_data = QMimeData()
    current_dir = os.path.dirname(os.path.abspath(__file__))
    mime_data.setUrls([QUrl.fromLocalFile(current_dir)])

    # 创建拖拽进入事件
    drag_enter_event = QDragEnterEvent(
        finder.rect().center(),
        Qt.DropAction.CopyAction,
        mime_data,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )

    # 测试 dragEnterEvent
    finder.dragEnterEvent(drag_enter_event)
    print("dragEnterEvent 处理完成")

    # 创建放下事件
    drop_event = QDropEvent(
        QPointF(finder.rect().center()),
        Qt.DropAction.CopyAction,
        mime_data,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )

    # 测试 dropEvent
    finder.dropEvent(drop_event)
    print("dropEvent 处理完成")

    # 检查路径是否被添加
    paths, flags = finder.path_selector.get_paths_and_flags()
    print(f"添加的路径: {paths}")

    normalized_current_dir = os.path.normpath(current_dir)
    normalized_paths = [os.path.normpath(p) for p in paths]
    if normalized_current_dir in normalized_paths:
        print("[OK] 模式一拖拽功能正常")
    else:
        print("[FAIL] 模式一拖拽功能异常")

    # 测试模式二：文件拖拽
    print("\n=== 测试模式二：文件拖拽 ===")
    # 切换到模式二
    finder.radio_single_file.setChecked(True)

    # 创建模拟的拖拽事件（使用当前脚本文件作为测试）
    mime_data2 = QMimeData()
    current_file = os.path.abspath(__file__)
    mime_data2.setUrls([QUrl.fromLocalFile(current_file)])

    # 创建拖拽进入事件
    drag_enter_event2 = QDragEnterEvent(
        finder.rect().center(),
        Qt.DropAction.CopyAction,
        mime_data2,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )

    # 测试 dragEnterEvent
    finder.dragEnterEvent(drag_enter_event2)
    print("dragEnterEvent 处理完成")

    # 创建放下事件
    drop_event2 = QDropEvent(
        QPointF(finder.rect().center()),
        Qt.DropAction.CopyAction,
        mime_data2,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )

    # 测试 dropEvent
    finder.dropEvent(drop_event2)
    print("dropEvent 处理完成")

    # 检查参考文件是否被设置
    ref_path = finder.ref_path_edit.text()
    print(f"参考文件: {ref_path}")

    normalized_ref_path = os.path.normpath(ref_path)
    normalized_current_file = os.path.normpath(current_file)
    if normalized_ref_path == normalized_current_file:
        print("[OK] 模式二拖拽功能正常")
    else:
        print("[FAIL] 模式二拖拽功能异常")

    app.quit()


if __name__ == "__main__":
    print("=== 测试 MultiPathSelector 拖拽功能 ===")
    test_multi_path_selector_drag_drop()

    print("\n=== 测试 DuplicateFinderUI 拖拽功能 ===")
    test_duplicate_finder_ui_drag_drop()

    print("\n=== 所有测试完成 ===")
