# -*- coding: utf-8 -*-
"""
图像兼容性工具。

按需注册 HEIC/HEIF 解码支持，让 Pillow 在安装了可选依赖时
自动获得读取能力；未安装时则保持安全降级。
"""
from PIL import Image

HEIF_EXTENSIONS = {'.heic', '.heif'}
HEIF_SUPPORT_AVAILABLE = False

try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
    HEIF_SUPPORT_AVAILABLE = True
except ImportError:
    HEIF_SUPPORT_AVAILABLE = False
except Exception:
    HEIF_SUPPORT_AVAILABLE = False

# 与现有模块风格保持一致，统一设置 Pillow 的大图限制。
Image.MAX_IMAGE_PIXELS = 500000000
