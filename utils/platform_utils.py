# -*- coding: utf-8 -*-
"""
跨平台工具模块
提供统一的跨平台文件操作和系统调用接口
"""
import os
import platform
import subprocess
from datetime import datetime

# 系统平台标识
IS_WINDOWS = platform.system() == 'Windows'
IS_MACOS = platform.system() == 'Darwin'
IS_LINUX = platform.system() == 'Linux'


def get_file_creation_timestamp(file_path: str = "", stat_result=None) -> float:
    """
    获取尽可能接近“创建时间”的时间戳。

    macOS 提供 st_birthtime，可避免把 st_ctime 误当作创建时间。
    其他平台在缺少 birthtime 时回退到 st_ctime，以保持兼容行为。
    """
    if stat_result is None:
        stat_result = os.stat(file_path)

    birthtime = getattr(stat_result, 'st_birthtime', None)
    if birthtime is not None:
        return birthtime

    return stat_result.st_ctime


def get_file_creation_time(file_path: str = "", stat_result=None) -> datetime:
    """
    获取尽可能准确的文件创建时间。
    """
    return datetime.fromtimestamp(get_file_creation_timestamp(file_path, stat_result))


def get_creation_time_display_label() -> str:
    """
    获取当前平台下更合适的“创建时间”展示文案。
    """
    if IS_LINUX:
        return "创建时间（近似）"
    return "创建时间"


def set_file_clipboard(paths, operation: str = "copy"):
    """
    将文件路径写入系统剪贴板，尽量使用各平台能识别的文件列表格式。

    Returns:
        tuple[bool, str]: (是否成功, 提示信息)
    """
    if not paths:
        return False, "没有可写入剪贴板的文件"

    try:
        from PyQt6.QtCore import QByteArray, QMimeData, QUrl
        from PyQt6.QtWidgets import QApplication
    except Exception:
        return False, "当前环境无法访问图形剪贴板"

    absolute_paths = [os.path.abspath(path) for path in paths]
    urls = [QUrl.fromLocalFile(path) for path in absolute_paths]
    mime_data = QMimeData()
    mime_data.setUrls(urls)
    mime_data.setText("\n".join(absolute_paths))

    operation = operation.lower()
    if operation not in {"copy", "cut"}:
        operation = "copy"
    requested_operation = operation

    if IS_WINDOWS:
        effect = 2 if operation == "cut" else 1
        mime_data.setData(
            'application/x-qt-windows-mime;value="Preferred DropEffect"',
            QByteArray(bytes([effect, 0, 0, 0]))
        )
    elif IS_LINUX:
        action_name = "cut" if operation == "cut" else "copy"
        uri_text = "\n".join(url.toString() for url in urls)
        mime_data.setData(
            "x-special/gnome-copied-files",
            QByteArray(f"{action_name}\n{uri_text}\n".encode("utf-8"))
        )
        mime_data.setData(
            "application/x-kde-cutselection",
            QByteArray(b"1" if operation == "cut" else b"0")
        )
    elif IS_MACOS and operation == "cut":
        operation = "copy"

    clipboard = QApplication.clipboard()
    clipboard.setMimeData(mime_data)

    if IS_MACOS and requested_operation == "cut":
        return True, "macOS 已复制文件引用到系统剪贴板，请在 Finder 中使用 Option-Command-V 执行移动"

    if IS_MACOS and operation == "copy":
        return True, "文件已复制到系统剪贴板"

    if IS_WINDOWS:
        return True, "文件已写入系统剪贴板"

    if IS_LINUX:
        return True, "文件已写入系统剪贴板"

    return True, "文件已写入系统剪贴板"


def get_file_clipboard_paths():
    """
    尝试从系统剪贴板读取文件路径及操作类型。

    Returns:
        tuple[list[str], str | None]: (路径列表, 操作类型 copy/cut)
    """
    try:
        from PyQt6.QtCore import QUrl
        from PyQt6.QtWidgets import QApplication
    except Exception:
        return [], None

    clipboard = QApplication.clipboard()
    mime_data = clipboard.mimeData()
    if mime_data is None:
        return [], None

    operation = "copy"

    if IS_WINDOWS:
        raw_effect = mime_data.data('application/x-qt-windows-mime;value="Preferred DropEffect"')
        raw_bytes = bytes(raw_effect)
        if raw_bytes:
            operation = "cut" if raw_bytes[0] == 2 else "copy"
    elif IS_LINUX:
        gnome_data = mime_data.data("x-special/gnome-copied-files")
        if gnome_data:
            decoded = bytes(gnome_data).decode("utf-8", errors="ignore").splitlines()
            if decoded:
                operation = "cut" if decoded[0].strip().lower() == "cut" else "copy"
        elif mime_data.hasFormat("application/x-kde-cutselection"):
            kde_data = bytes(mime_data.data("application/x-kde-cutselection"))
            operation = "cut" if kde_data == b"1" else "copy"

    paths = []
    urls = mime_data.urls()
    if urls:
        for url in urls:
            if url.isLocalFile():
                local_path = os.path.abspath(url.toLocalFile())
                if local_path not in paths:
                    paths.append(local_path)

    if not paths:
        text = mime_data.text().strip()
        if text:
            for line in text.splitlines():
                candidate = line.strip().strip('"')
                if candidate and os.path.exists(candidate):
                    absolute_path = os.path.abspath(candidate)
                    if absolute_path not in paths:
                        paths.append(absolute_path)

    return paths, operation if paths else None


def open_file(file_path: str) -> bool:
    """
    使用系统默认程序打开文件
    
    Args:
        file_path: 文件路径
        
    Returns:
        bool: 是否成功
    """
    try:
        if IS_WINDOWS:
            os.startfile(file_path)
        elif IS_MACOS:
            subprocess.Popen(['open', file_path])
        else:  # Linux 或其他系统
            subprocess.Popen(['xdg-open', file_path])
        return True
    except Exception:
        return False


def open_file_location(file_path: str) -> bool:
    """
    在文件管理器中打开文件所在位置并选中文件
    
    Args:
        file_path: 文件路径
        
    Returns:
        bool: 是否成功
    """
    try:
        if IS_WINDOWS:
            # Windows下选中文件
            normalized_path = os.path.normpath(file_path)
            subprocess.Popen(["explorer", f"/select,{normalized_path}"])
        elif IS_MACOS:
            # macOS下在Finder中显示文件
            subprocess.Popen(['open', '-R', file_path])
        else:  # Linux
            # Linux只能打开文件夹
            folder_path = os.path.dirname(file_path)
            subprocess.Popen(['xdg-open', folder_path])
        return True
    except Exception:
        return False


def open_folder(folder_path: str) -> bool:
    """
    在文件管理器中打开文件夹
    
    Args:
        folder_path: 文件夹路径
        
    Returns:
        bool: 是否成功
    """
    try:
        if IS_WINDOWS:
            os.startfile(folder_path)
        elif IS_MACOS:
            subprocess.Popen(['open', folder_path])
        else:  # Linux
            subprocess.Popen(['xdg-open', folder_path])
        return True
    except Exception:
        return False


def show_file_properties(file_path: str) -> bool:
    """
    显示文件属性对话框
    
    Args:
        file_path: 文件路径
        
    Returns:
        bool: 是否成功（仅Windows支持，其他平台返回False）
    """
    try:
        if IS_WINDOWS:
            import ctypes
            ctypes.windll.shell32.ShellExecuteW(None, "properties", file_path, None, None, 1)
            return True
        else:
            # macOS 和 Linux 不支持直接显示属性对话框
            return False
    except Exception:
        return False


def get_default_documents_path() -> str:
    """
    获取系统默认的文档目录
    
    Returns:
        str: 文档目录路径
    """
    if IS_WINDOWS:
        return os.path.join(os.environ.get('USERPROFILE', ''), 'Documents')
    elif IS_MACOS:
        return os.path.join(os.path.expanduser('~'), 'Documents')
    else:  # Linux
        return os.path.join(os.path.expanduser('~'), 'Documents')


def get_default_pictures_path() -> str:
    """
    获取系统默认的图片目录
    
    Returns:
        str: 图片目录路径
    """
    if IS_WINDOWS:
        return os.path.join(os.environ.get('USERPROFILE', ''), 'Pictures')
    elif IS_MACOS:
        return os.path.join(os.path.expanduser('~'), 'Pictures')
    else:  # Linux
        return os.path.join(os.path.expanduser('~'), 'Pictures')


def get_default_downloads_path() -> str:
    """
    获取系统默认的下载目录
    
    Returns:
        str: 下载目录路径
    """
    if IS_WINDOWS:
        return os.path.join(os.environ.get('USERPROFILE', ''), 'Downloads')
    elif IS_MACOS:
        return os.path.join(os.path.expanduser('~'), 'Downloads')
    else:  # Linux
        return os.path.join(os.path.expanduser('~'), 'Downloads')


def normalize_path(path: str) -> str:
    """
    规范化路径，处理不同平台的路径分隔符
    
    Args:
        path: 原始路径
        
    Returns:
        str: 规范化后的路径
    """
    # 使用 os.path.normpath 处理路径
    return os.path.normpath(path)


def get_config_dir() -> str:
    """
    获取应用程序配置目录
    
    Returns:
        str: 配置目录路径
    """
    app_name = "FileTools"
    
    if IS_WINDOWS:
        base = os.environ.get('APPDATA', os.path.expanduser('~'))
        config_dir = os.path.join(base, app_name)
    elif IS_MACOS:
        config_dir = os.path.join(os.path.expanduser('~'), 'Library', 'Application Support', app_name)
    else:  # Linux
        xdg_config = os.environ.get('XDG_CONFIG_HOME', os.path.join(os.path.expanduser('~'), '.config'))
        config_dir = os.path.join(xdg_config, app_name.lower())
    
    # 确保目录存在
    os.makedirs(config_dir, exist_ok=True)
    
    return config_dir


def get_cache_dir() -> str:
    """
    获取应用程序缓存目录
    
    Returns:
        str: 缓存目录路径
    """
    app_name = "FileTools"
    
    if IS_WINDOWS:
        base = os.environ.get('LOCALAPPDATA', os.path.expanduser('~'))
        cache_dir = os.path.join(base, app_name, 'cache')
    elif IS_MACOS:
        cache_dir = os.path.join(os.path.expanduser('~'), 'Library', 'Caches', app_name)
    else:  # Linux
        xdg_cache = os.environ.get('XDG_CACHE_HOME', os.path.join(os.path.expanduser('~'), '.cache'))
        cache_dir = os.path.join(xdg_cache, app_name.lower())
    
    # 确保目录存在
    os.makedirs(cache_dir, exist_ok=True)
    
    return cache_dir


def get_cluster_size(path: str) -> int:
    """
    获取文件系统的簇大小
    
    Args:
        path: 文件或目录路径
        
    Returns:
        int: 簇大小（字节），默认4096
    """
    try:
        if IS_WINDOWS:
            import ctypes
            # Windows API 获取簇大小
            sectors_per_cluster = ctypes.c_ulong()
            bytes_per_sector = ctypes.c_ulong()
            free_clusters = ctypes.c_ulong()
            total_clusters = ctypes.c_ulong()
            
            # 获取驱动器根目录
            root = os.path.splitdrive(path)[0] + '\\'
            
            ctypes.windll.kernel32.GetDiskFreeSpaceW(
                root,
                ctypes.byref(sectors_per_cluster),
                ctypes.byref(bytes_per_sector),
                ctypes.byref(free_clusters),
                ctypes.byref(total_clusters)
            )
            
            return sectors_per_cluster.value * bytes_per_sector.value
        else:
            # Unix系统使用statvfs
            statvfs = os.statvfs(path)
            return statvfs.f_bsize
    except Exception:
        # 默认返回4KB
        return 4096


def get_platform_info() -> dict:
    """
    获取平台信息
    
    Returns:
        dict: 包含平台信息的字典
    """
    return {
        'system': platform.system(),
        'release': platform.release(),
        'version': platform.version(),
        'machine': platform.machine(),
        'processor': platform.processor(),
        'python_version': platform.python_version(),
        'is_windows': IS_WINDOWS,
        'is_macos': IS_MACOS,
        'is_linux': IS_LINUX
    }

