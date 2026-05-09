# -*- coding: utf-8 -*-
"""
工具模块

提供各种跨平台工具函数
"""
from .platform_utils import (
    IS_WINDOWS,
    IS_MACOS,
    IS_LINUX,
    open_file,
    open_file_location,
    open_folder,
    show_file_properties,
    get_default_documents_path,
    get_default_pictures_path,
    get_default_downloads_path,
    normalize_path,
    get_config_dir,
    get_cache_dir,
    get_cluster_size,
    get_platform_info,
    get_file_creation_time,
    get_file_creation_timestamp,
    get_creation_time_display_label,
    set_file_clipboard,
    get_file_clipboard_paths,
)

__all__ = [
    'IS_WINDOWS',
    'IS_MACOS',
    'IS_LINUX',
    'open_file',
    'open_file_location',
    'open_folder',
    'show_file_properties',
    'get_default_documents_path',
    'get_default_pictures_path',
    'get_default_downloads_path',
    'normalize_path',
    'get_config_dir',
    'get_cache_dir',
    'get_cluster_size',
    'get_platform_info',
    'get_file_creation_time',
    'get_file_creation_timestamp',
    'get_creation_time_display_label',
    'set_file_clipboard',
    'get_file_clipboard_paths'
]
