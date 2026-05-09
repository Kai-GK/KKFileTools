# -*- coding: utf-8 -*-
"""
文件操作辅助模块
"""
import os
import shutil

try:
    from send2trash import send2trash
    TRASH_SUPPORT_AVAILABLE = True
except ImportError:
    send2trash = None
    TRASH_SUPPORT_AVAILABLE = False


def make_unique_path(path):
    """为目标路径生成不冲突的文件名。"""
    if not os.path.exists(path):
        return path

    directory = os.path.dirname(path)
    base_name, ext = os.path.splitext(os.path.basename(path))
    counter = 1

    while True:
        candidate = os.path.join(directory, f"{base_name}_{counter}{ext}")
        if not os.path.exists(candidate):
            return candidate
        counter += 1


def build_staging_path(source_path, staging_root, relative_root=None, preserve_relative=False):
    """构建移动到备份/待删除目录时的目标路径。"""
    source_abs = os.path.abspath(source_path)
    staging_root_abs = os.path.abspath(staging_root)

    if preserve_relative and relative_root:
        relative_root_abs = os.path.abspath(relative_root)
        try:
            relative_path = os.path.relpath(source_abs, relative_root_abs)
            if relative_path.startswith('..'):
                relative_path = os.path.basename(source_abs)
        except ValueError:
            relative_path = os.path.basename(source_abs)
        target_path = os.path.join(staging_root_abs, relative_path)
    else:
        target_path = os.path.join(staging_root_abs, os.path.basename(source_abs))

    return make_unique_path(target_path)


def move_to_staging(source_path, staging_root, relative_root=None, preserve_relative=False):
    """把文件移动到备份/待删除目录。"""
    target_path = build_staging_path(
        source_path,
        staging_root,
        relative_root=relative_root,
        preserve_relative=preserve_relative,
    )
    os.makedirs(os.path.dirname(target_path), exist_ok=True)
    shutil.move(source_path, target_path)
    return target_path


def send_path_to_trash(path):
    """把文件发送到系统回收站/废纸篓。"""
    if not TRASH_SUPPORT_AVAILABLE:
        raise RuntimeError("当前环境未安装 send2trash，无法使用系统回收站")
    send2trash(path)
