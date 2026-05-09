# -*- coding: utf-8 -*-
"""
照片转码和压缩核心模块
"""
import io
import os
import re
from PIL import Image, ImageEnhance, ImageFilter
from datetime import datetime
import shutil
from utils.image_compat import HEIF_EXTENSIONS, HEIF_SUPPORT_AVAILABLE

try:
    import piexif
    PIEXIF_AVAILABLE = True
except ImportError:
    PIEXIF_AVAILABLE = False

RAW_CONVERSION_EXTENSIONS = {'.dng', '.cr2', '.nef', '.arw', '.orf', '.rw2', '.cr3', '.raf'}
COMMON_INPUT_EXTENSIONS = {
    '.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.tif', '.webp'
}


def normalize_camera_model(camera_model):
    """将 rawpy 返回的相机型号归一化为字符串。"""
    if isinstance(camera_model, (list, tuple)):
        if not camera_model:
            return "Unknown"
        camera_model = camera_model[0]

    if isinstance(camera_model, bytes):
        try:
            return camera_model.decode("utf-8", errors="ignore").strip() or "Unknown"
        except Exception:
            return "Unknown"

    if isinstance(camera_model, str):
        return camera_model.strip() or "Unknown"

    if camera_model is None:
        return "Unknown"

    return str(camera_model).strip() or "Unknown"


def _clamp_channel(value):
    return max(0, min(255, int(round(value))))


def apply_raw_postprocess_settings(image, settings):
    """对 RAW 导出结果应用稳定的后处理调整。"""
    if not settings:
        return image

    result = image.copy()

    shadow = settings.get('shadow', 0)
    highlight = settings.get('highlight', 0)
    if shadow or highlight:
        bands = result.split()
        adjusted_bands = []
        for index, band in enumerate(bands):
            if result.mode == 'RGBA' and index == 3:
                adjusted_bands.append(band)
                continue

            lookup = []
            for channel_value in range(256):
                value = float(channel_value)
                if shadow:
                    shadow_strength = shadow / 100.0
                    shadow_weight = 1.0 - (channel_value / 255.0)
                    if shadow_strength > 0:
                        value += (255.0 - value) * shadow_strength * shadow_weight * 0.6
                    else:
                        value += value * shadow_strength * shadow_weight * 0.6

                if highlight:
                    highlight_strength = highlight / 100.0
                    highlight_weight = channel_value / 255.0
                    if highlight_strength > 0:
                        value += (255.0 - value) * highlight_strength * highlight_weight * 0.25
                    else:
                        value += value * highlight_strength * highlight_weight * 0.6

                lookup.append(_clamp_channel(value))

            adjusted_bands.append(band.point(lookup))

        result = Image.merge(result.mode, adjusted_bands)

    tint = settings.get('tint', 0)
    if tint and result.mode in ('RGB', 'RGBA'):
        bands = list(result.split())
        strength = max(-1.0, min(1.0, tint / 100.0))

        def adjust_red_blue(channel_value):
            if strength > 0:
                return _clamp_channel(channel_value * (1.0 + strength * 0.08))
            return _clamp_channel(channel_value * (1.0 + strength * 0.05))

        def adjust_green(channel_value):
            if strength > 0:
                return _clamp_channel(channel_value * (1.0 - strength * 0.15))
            return _clamp_channel(channel_value * (1.0 - strength * 0.10))

        bands[0] = bands[0].point(adjust_red_blue)
        bands[1] = bands[1].point(adjust_green)
        bands[2] = bands[2].point(adjust_red_blue)
        result = Image.merge(result.mode, bands)

    saturation = settings.get('saturation', 100)
    if saturation != 100:
        result = ImageEnhance.Color(result).enhance(max(0, saturation / 100.0))

    vibrance = settings.get('vibrance', 100)
    if vibrance != 100:
        vibrance_factor = 1.0 + ((vibrance - 100) / 100.0) * 0.35
        result = ImageEnhance.Color(result).enhance(max(0, vibrance_factor))

    clarity = settings.get('clarity', 0)
    if clarity > 0:
        result = result.filter(
            ImageFilter.UnsharpMask(
                radius=2.0,
                percent=min(250, 100 + int(clarity * 1.5)),
                threshold=3,
            )
        )
    elif clarity < 0:
        result = result.filter(ImageFilter.GaussianBlur(radius=abs(clarity) / 70.0))

    sharpening = settings.get('sharpening', 0)
    if sharpening > 0:
        result = result.filter(
            ImageFilter.UnsharpMask(
                radius=1.2,
                percent=min(300, 80 + sharpening * 2),
                threshold=2,
            )
        )

    return result


def resolve_raw_output_settings(output_format, ui_settings):
    """将 RAW UI 设置映射为稳定可用的输出参数。"""
    ui_settings = ui_settings or {}
    if not RAWPY_AVAILABLE:
        raise ValueError("当前环境未安装 rawpy，无法解析 RAW 输出设置")

    colorspace_name = ui_settings.get('colorspace', 'sRGB')
    bit_depth_name = ui_settings.get('bit_depth', '8位')

    if colorspace_name != 'sRGB' and output_format != 'TIFF':
        raise ValueError("为确保颜色空间信息正确，Adobe RGB / ProPhoto RGB 目前仅支持导出为 TIFF")

    if bit_depth_name == '16位' and output_format not in ['PNG', 'TIFF']:
        raise ValueError("16位输出目前仅支持 PNG 或 TIFF 格式")

    output_color_map = {
        'sRGB': rawpy.ColorSpace.sRGB if RAWPY_AVAILABLE else None,
        'Adobe RGB': rawpy.ColorSpace.Adobe if RAWPY_AVAILABLE else None,
        'ProPhoto RGB': rawpy.ColorSpace.ProPhoto if RAWPY_AVAILABLE else None,
    }

    return {
        'output_color': output_color_map.get(colorspace_name, rawpy.ColorSpace.sRGB),
        'output_bps': 16 if bit_depth_name == '16位' else 8,
    }

# 尝试导入rawpy（用于RAW格式处理）
try:
    import rawpy
    RAWPY_AVAILABLE = True
except ImportError:
    RAWPY_AVAILABLE = False
    print("警告：未安装rawpy，RAW格式支持将受限")

# 相机预设参数（基于真实测试数据）
CAMERA_PRESETS = {
    # Apple iPhone系列
    "Apple iPhone 15 Pro Max": {
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": False,
        "gamma": (2.0, 4.5),  # 进一步降低gamma值让图像更亮
        "bright": 1.25,  # 提高亮度25%
        "exp_shift": 1.3,  # 增加更多曝光补偿
        "exp_preserve_highlights": 0.1,  # 轻微保护高光防止过曝
        "demosaic_algorithm": "AHD",
        "fbdd_noise_reduction": "Light",  # iPhone的DNG通常噪点较少
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": False
    },
    "Apple iPhone 15 Pro": {
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": False,
        "gamma": (2.2, 4.5),
        "bright": 1.15,
        "exp_shift": 1.2,
        "exp_preserve_highlights": 0.0,
        "demosaic_algorithm": "AHD",
        "fbdd_noise_reduction": "Light",
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": False
    },
    "Apple iPhone 14 Pro": {
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": False,
        "gamma": (2.2, 4.5),
        "bright": 1.12,
        "exp_shift": 1.15,
        "exp_preserve_highlights": 0.0,
        "demosaic_algorithm": "AHD",
        "fbdd_noise_reduction": "Light",
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": False
    },
    "Apple iPhone": {  # 通用iPhone预设
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": False,
        "gamma": (2.2, 4.5),
        "bright": 1.1,
        "exp_shift": 1.1,
        "exp_preserve_highlights": 0.0,
        "demosaic_algorithm": "AHD",
        "fbdd_noise_reduction": "Light",
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": False
    },
    
    # Canon系列
    "Canon EOS 5D Mark IV": {
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": False,
        "gamma": (2.222, 4.5),
        "bright": 1.0,
        "exp_shift": 1.0,
        "exp_preserve_highlights": 0.0,
        "demosaic_algorithm": "AHD",
        "fbdd_noise_reduction": "Full",
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": True
    },
    "Canon EOS R5": {
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": False,
        "gamma": (2.222, 4.5),
        "bright": 1.0,
        "exp_shift": 1.0,
        "exp_preserve_highlights": 0.0,
        "demosaic_algorithm": "AHD",
        "fbdd_noise_reduction": "Full",
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": True
    },
    "Canon EOS R6": {
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": False,
        "gamma": (2.222, 4.5),
        "bright": 1.0,
        "exp_shift": 1.0,
        "exp_preserve_highlights": 0.0,
        "demosaic_algorithm": "AHD",
        "fbdd_noise_reduction": "Full",
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": True
    },
    
    # Nikon系列
    "Nikon D850": {
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": True,  # Nikon通常需要关闭自动亮度
        "gamma": (2.2, 4.5),
        "bright": 1.0,
        "exp_shift": 1.0,
        "exp_preserve_highlights": 0.0,
        "demosaic_algorithm": "VNG",  # Nikon倾向VNG
        "fbdd_noise_reduction": "Full",
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": False
    },
    "Nikon Z7": {
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": True,
        "gamma": (2.2, 4.5),
        "bright": 1.0,
        "exp_shift": 1.0,
        "exp_preserve_highlights": 0.0,
        "demosaic_algorithm": "VNG",
        "fbdd_noise_reduction": "Full",
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": False
    },
    "Nikon Z9": {
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": True,
        "gamma": (2.2, 4.5),
        "bright": 1.05,  # Z9稍微提高亮度
        "exp_shift": 1.0,
        "exp_preserve_highlights": 0.0,
        "demosaic_algorithm": "VNG",
        "fbdd_noise_reduction": "Full",
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": False
    },
    
    # Sony系列
    "Sony A7R IV": {
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": False,
        "gamma": (2.222, 4.5),
        "bright": 0.95,  # Sony稍微降低亮度
        "exp_shift": 1.0,
        "exp_preserve_highlights": 0.0,
        "demosaic_algorithm": "AHD",
        "fbdd_noise_reduction": "Full",
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": False
    },
    "Sony A1": {
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": False,
        "gamma": (2.222, 4.5),
        "bright": 1.0,
        "exp_shift": 1.0,
        "exp_preserve_highlights": 0.0,
        "demosaic_algorithm": "AHD",
        "fbdd_noise_reduction": "Full",
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": False
    },
    "Sony A7 III": {
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": False,
        "gamma": (2.222, 4.5),
        "bright": 0.95,
        "exp_shift": 1.0,
        "exp_preserve_highlights": 0.0,
        "demosaic_algorithm": "AHD",
        "fbdd_noise_reduction": "Full",
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": False
    },
    
    # Fujifilm系列
    "Fujifilm X-T4": {
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": False,
        "gamma": (2.2, 4.5),
        "bright": 1.0,
        "exp_shift": 1.0,
        "exp_preserve_highlights": 0.0,
        "demosaic_algorithm": "VNG",
        "fbdd_noise_reduction": "Full",
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": True  # Fuji X-Trans需要特殊处理
    },
    "Fujifilm X-T5": {
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": False,
        "gamma": (2.2, 4.5),
        "bright": 1.0,
        "exp_shift": 1.0,
        "exp_preserve_highlights": 0.0,
        "demosaic_algorithm": "VNG",
        "fbdd_noise_reduction": "Full",
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": True
    },
    "Fujifilm GFX 100": {
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": False,
        "gamma": (2.2, 4.5),
        "bright": 1.0,
        "exp_shift": 1.0,
        "exp_preserve_highlights": 0.0,
        "demosaic_algorithm": "VNG",
        "fbdd_noise_reduction": "Full",
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": True
    },
    
    # Leica系列
    "Leica Q2": {
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": False,
        "gamma": (2.222, 4.5),
        "bright": 1.0,
        "exp_shift": 1.0,
        "exp_preserve_highlights": 0.0,
        "demosaic_algorithm": "AHD",
        "fbdd_noise_reduction": "Full",
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": False
    },
    "Leica M10": {
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": False,
        "gamma": (2.222, 4.5),
        "bright": 1.0,
        "exp_shift": 1.0,
        "exp_preserve_highlights": 0.0,
        "demosaic_algorithm": "AHD",
        "fbdd_noise_reduction": "Full",
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": False
    },
    
    # Panasonic系列
    "Panasonic Lumix S1R": {
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": False,
        "gamma": (2.222, 4.5),
        "bright": 1.0,
        "exp_shift": 1.0,
        "exp_preserve_highlights": 0.0,
        "demosaic_algorithm": "AHD",
        "fbdd_noise_reduction": "Full",
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": False
    },
    "Panasonic Lumix GH5": {
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": False,
        "gamma": (2.222, 4.5),
        "bright": 1.0,
        "exp_shift": 1.0,
        "exp_preserve_highlights": 0.0,
        "demosaic_algorithm": "AHD",
        "fbdd_noise_reduction": "Full",
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": False
    },
    
    # Olympus系列
    "Olympus OM-D E-M1 Mark III": {
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": False,
        "gamma": (2.222, 4.5),
        "bright": 1.0,
        "exp_shift": 1.0,
        "exp_preserve_highlights": 0.0,
        "demosaic_algorithm": "AHD",
        "fbdd_noise_reduction": "Full",
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": False
    },
    
    # 默认预设
    "Default": {
        "use_camera_wb": True,
        "use_auto_wb": False,
        "no_auto_bright": False,
        "gamma": (2.222, 4.5),
        "bright": 1.0,
        "exp_shift": 1.0,
        "exp_preserve_highlights": 0.0,
        "demosaic_algorithm": "AHD",
        "fbdd_noise_reduction": "Full",
        "median_filter_passes": 0,
        "half_size": False,
        "four_color_rgb": False,
        "highlight_mode": 0,
        "use_fuji_rotate": False
    }
}

def get_camera_preset(camera_model):
    """获取相机预设参数"""
    # 尝试精确匹配
    if camera_model in CAMERA_PRESETS:
        return CAMERA_PRESETS[camera_model].copy()
    
    # 处理iPhone特殊情况
    # iPhone的相机型号可能是 "Apple iPhone 15 Pro Max" 或 "iPhone 15 Pro Max" 等
    if camera_model and ('iPhone' in camera_model or 'Apple' in camera_model):
        # 尝试提取iPhone型号
        import re
        
        # 尝试匹配 iPhone 15 Pro Max
        if 'iPhone 15 Pro Max' in camera_model or '15 Pro Max' in camera_model:
            return CAMERA_PRESETS.get("Apple iPhone 15 Pro Max", CAMERA_PRESETS["Apple iPhone"]).copy()
        
        # 尝试匹配 iPhone 15 Pro
        elif 'iPhone 15 Pro' in camera_model or '15 Pro' in camera_model:
            return CAMERA_PRESETS.get("Apple iPhone 15 Pro", CAMERA_PRESETS["Apple iPhone"]).copy()
        
        # 尝试匹配 iPhone 14 Pro
        elif 'iPhone 14 Pro' in camera_model or '14 Pro' in camera_model:
            return CAMERA_PRESETS.get("Apple iPhone 14 Pro", CAMERA_PRESETS["Apple iPhone"]).copy()
        
        # 其他iPhone使用通用预设
        else:
            return CAMERA_PRESETS.get("Apple iPhone", CAMERA_PRESETS["Default"]).copy()
    
    # 尝试模糊匹配其他相机
    if camera_model:
        camera_model_lower = camera_model.lower()
        # 检查每个预设名称
        best_match = None
        best_match_score = 0
        
        for preset_name in CAMERA_PRESETS:
            if preset_name == "Default":
                continue
                
            preset_name_lower = preset_name.lower()
            
            # 计算匹配度
            # 1. 完全包含关系
            if preset_name_lower in camera_model_lower:
                score = len(preset_name_lower)
                if score > best_match_score:
                    best_match = preset_name
                    best_match_score = score
            elif camera_model_lower in preset_name_lower:
                score = len(camera_model_lower)
                if score > best_match_score:
                    best_match = preset_name
                    best_match_score = score
            
            # 2. 品牌匹配
            camera_words = camera_model_lower.split()
            preset_words = preset_name_lower.split()
            if camera_words and preset_words and camera_words[0] == preset_words[0]:
                # 品牌匹配，给予基础分数
                score = 10
                # 检查型号匹配
                for word in camera_words[1:]:
                    if word in preset_words[1:]:
                        score += 5
                
                if score > best_match_score:
                    best_match = preset_name
                    best_match_score = score
        
        if best_match and best_match_score >= 10:  # 至少要品牌匹配
            return CAMERA_PRESETS[best_match].copy()
    
    # 返回默认预设
    return CAMERA_PRESETS["Default"].copy()

def _extract_raw_exif(raw_object, input_path):
    """从 RAW 文件提取 EXIF 字节串，供输出文件写入时使用。

    策略：
    1. rawpy 内嵌的 JPEG 预览通常携带完整 EXIF，直接拆出来最准确。
    2. 若无内嵌预览，回退到通过 piexif 直接读取原始文件的 EXIF 段（适合 DNG 等结构清晰的格式）。
    """
    try:
        import rawpy as _rawpy  # 局部引用，确保未安装时也能被 try/except 捕获
        if hasattr(raw_object, 'extract_thumb'):
            thumb = raw_object.extract_thumb()
            if (
                thumb is not None
                and hasattr(thumb, 'format')
                and thumb.format == _rawpy.ThumbFormat.JPEG
                and thumb.data
            ):
                with Image.open(io.BytesIO(thumb.data)) as preview:
                    exif = preview.info.get('exif')
                    if exif:
                        return exif
    except Exception:
        pass

    if not PIEXIF_AVAILABLE:
        return None

    try:
        exif_dict = piexif.load(input_path)
        cleaned = {}
        for ifd_name in exif_dict:
            ifd = exif_dict[ifd_name]
            if not isinstance(ifd, dict):
                cleaned[ifd_name] = ifd
                continue
            cleaned_ifd = {}
            for tag, value in ifd.items():
                try:
                    cleaned_ifd[tag] = value
                except Exception:
                    pass
            cleaned[ifd_name] = cleaned_ifd
        return piexif.dump(cleaned)
    except Exception:
        return None


def convert_photo(input_path, output_path, quality=95, max_size=None, 
                 max_file_size=None, format='JPEG', keep_metadata=True,
                 raw_params=None):
    """
    转换照片格式，支持压缩和尺寸调整
    
    参数:
        input_path: 输入文件路径
        output_path: 输出文件路径
        quality: JPEG/WEBP质量 (1-100)
        max_size: 最大尺寸 (width, height) 元组，保持宽高比
        max_file_size: 最大文件大小（字节）
        format: 输出格式
        keep_metadata: 是否保留元数据
        raw_params: RAW处理参数字典
    
    返回:
        (成功标志, 原始大小, 输出大小, 错误信息)
    """
    try:
        def prepare_frame(image):
            frame = image.copy()
            if frame.mode == 'RGBA' and format in ['JPEG', 'BMP']:
                background = Image.new('RGB', frame.size, (255, 255, 255))
                background.paste(frame, mask=frame.split()[3])
                frame = background
            elif frame.mode == 'P':
                frame = frame.convert('RGB')
            elif frame.mode == 'L' and format in ['JPEG']:
                frame = frame.convert('RGB')

            if max_size and (frame.width > max_size[0] or frame.height > max_size[1]):
                frame.thumbnail(max_size, Image.Resampling.LANCZOS)

            return frame

        # 获取原始文件大小
        original_size = os.path.getsize(input_path)
        
        # 获取文件扩展名
        ext = os.path.splitext(input_path)[1].lower()
        
        if ext in RAW_CONVERSION_EXTENSIONS and not RAWPY_AVAILABLE:
            return False, original_size, 0, "需要安装 rawpy 才能处理 RAW 格式"

        if ext in HEIF_EXTENSIONS and not HEIF_SUPPORT_AVAILABLE:
            return False, original_size, 0, "需要安装 pillow-heif 才能处理 HEIC/HEIF 格式"

        # 处理RAW格式
        if ext in RAW_CONVERSION_EXTENSIONS and RAWPY_AVAILABLE:
            # 使用rawpy处理RAW格式
            with rawpy.imread(input_path) as raw:
                # 获取相机型号
                camera_model = normalize_camera_model(
                    getattr(raw, 'camera_model', 'Unknown') if hasattr(raw, 'camera_model') else 'Unknown'
                )
                
                # 获取预设参数
                preset = get_camera_preset(camera_model)
                
                # 如果提供了自定义参数，更新预设
                if raw_params:
                    preset.update(raw_params)

                postprocess_settings = raw_params.get('postprocess_settings', {}) if raw_params else {}
                ui_settings = raw_params.get('ui_settings', {}) if raw_params else {}
                
                # 构建rawpy参数
                rawpy_params = {}
                
                # 白平衡参数
                rawpy_params['use_camera_wb'] = preset.get('use_camera_wb', True)
                rawpy_params['use_auto_wb'] = preset.get('use_auto_wb', False)
                rawpy_params['no_auto_bright'] = preset.get('no_auto_bright', False)
                
                # 如果有自定义白平衡
                if 'user_wb' in preset:
                    rawpy_params['user_wb'] = preset['user_wb']
                
                # 伽马和亮度
                rawpy_params['gamma'] = preset.get('gamma', (2.222, 4.5))
                rawpy_params['bright'] = preset.get('bright', 1.0)
                rawpy_params['exp_shift'] = preset.get('exp_shift', 1.0)
                rawpy_params['exp_preserve_highlights'] = preset.get('exp_preserve_highlights', 0.0)
                
                # 去马赛克算法
                demosaic_algo = preset.get('demosaic_algorithm', 'AHD')
                if demosaic_algo == 'AHD':
                    rawpy_params['demosaic_algorithm'] = rawpy.DemosaicAlgorithm.AHD
                elif demosaic_algo == 'VNG':
                    rawpy_params['demosaic_algorithm'] = rawpy.DemosaicAlgorithm.VNG
                elif demosaic_algo == 'PPG':
                    rawpy_params['demosaic_algorithm'] = rawpy.DemosaicAlgorithm.PPG
                elif demosaic_algo == 'LINEAR':
                    rawpy_params['demosaic_algorithm'] = rawpy.DemosaicAlgorithm.LINEAR
                
                # 降噪
                fbdd = preset.get('fbdd_noise_reduction', 'Full')
                if fbdd == 'Off':
                    rawpy_params['fbdd_noise_reduction'] = rawpy.FBDDNoiseReductionMode.Off
                elif fbdd == 'Light':
                    rawpy_params['fbdd_noise_reduction'] = rawpy.FBDDNoiseReductionMode.Light
                else:  # Full
                    rawpy_params['fbdd_noise_reduction'] = rawpy.FBDDNoiseReductionMode.Full
                
                # 其他参数
                rawpy_params['median_filter_passes'] = preset.get('median_filter_passes', 0)
                rawpy_params['half_size'] = preset.get('half_size', False)
                rawpy_params['four_color_rgb'] = preset.get('four_color_rgb', False)
                rawpy_params['highlight_mode'] = preset.get('highlight_mode', 0)
                
                # Fuji特殊处理
                if preset.get('use_fuji_rotate', False) and hasattr(rawpy, 'FujiRotate'):
                    rawpy_params['fuji_rotate'] = rawpy.FujiRotate.CAMERA
                
                # 输出参数
                output_settings = resolve_raw_output_settings(format, ui_settings)
                rawpy_params['output_color'] = output_settings['output_color']
                rawpy_params['output_bps'] = output_settings['output_bps']
                
                # 处理RAW
                rgb = raw.postprocess(**rawpy_params)
                img = Image.fromarray(rgb)
                img = apply_raw_postprocess_settings(img, postprocess_settings)

                # 从RAW提取嵌入的EXIF并附加到输出
                raw_exif_bytes = None
                if keep_metadata:
                    raw_exif_bytes = _extract_raw_exif(raw, input_path)
        else:
            # 打开图片
            img = Image.open(input_path)

            frame_count = getattr(img, 'n_frames', 1)
            if frame_count > 1:
                if format != 'TIFF':
                    return False, original_size, 0, "为避免丢失多帧内容，当前仅支持将多帧 GIF/TIFF 导出为 TIFF"

                frames = []
                for frame_index in range(frame_count):
                    img.seek(frame_index)
                    frames.append(prepare_frame(img))
                img = frames[0]
                extra_frames = frames[1:]
            else:
                img = prepare_frame(img)
                extra_frames = []

        # 记录调整后的尺寸（用于重命名等）
        if max_size and (img.width <= max_size[0] and img.height <= max_size[1]):
            size_info = f"{img.width}x{img.height}"
        
        # 准备保存参数
        save_kwargs = {}
        
        # 设置质量参数
        if format in ['JPEG', 'WEBP']:
            save_kwargs['quality'] = quality
            save_kwargs['optimize'] = True
        
        # 保留元数据
        exif_injected = False
        if keep_metadata:
            # RAW 转码路径：使用从 RAW 提取的 EXIF
            if 'raw_exif_bytes' in locals() and raw_exif_bytes and format in ('JPEG', 'WEBP', 'TIFF'):
                save_kwargs['exif'] = raw_exif_bytes
                exif_injected = True

            # 普通图片路径：从 Pillow 读取的 EXIF
            if not exif_injected and hasattr(img, 'info'):
                exif = img.info.get('exif')
                if exif:
                    save_kwargs['exif'] = exif
        
        # 如果设置了最大文件大小，需要迭代调整质量
        if max_file_size and format in ['JPEG', 'WEBP']:
            # 先尝试当前质量
            import io
            current_quality = quality
            
            while current_quality > 10:
                buffer = io.BytesIO()
                save_kwargs['quality'] = current_quality
                img.save(buffer, format=format, **save_kwargs)
                
                if buffer.tell() <= max_file_size:
                    # 大小满足要求，保存到文件
                    with open(output_path, 'wb') as f:
                        f.write(buffer.getvalue())
                    break
                
                # 降低质量继续尝试
                current_quality -= 5
            else:
                # 即使最低质量也无法满足要求
                save_kwargs['quality'] = 10
                img.save(output_path, format=format, **save_kwargs)
        else:
            # 直接保存
            if format == 'TIFF' and 'extra_frames' in locals() and extra_frames:
                img.save(output_path, format=format, save_all=True, append_images=extra_frames, **save_kwargs)
            else:
                img.save(output_path, format=format, **save_kwargs)
        
        # 获取输出文件大小
        output_size = os.path.getsize(output_path)
        
        return True, original_size, output_size, None
        
    except Exception as e:
        return False, 0, 0, str(e)

class PhotoConverter:
    """照片转换器"""
    
    # 支持的输入格式
    SUPPORTED_INPUT_FORMATS = COMMON_INPUT_EXTENSIONS | RAW_CONVERSION_EXTENSIONS | HEIF_EXTENSIONS
    
    # 支持的输出格式
    SUPPORTED_OUTPUT_FORMATS = {
        'JPEG': ['.jpg', '.jpeg'],
        'PNG': ['.png'],
        'WEBP': ['.webp'],
        'BMP': ['.bmp'],
        'TIFF': ['.tiff', '.tif']
    }
    
    def __init__(self):
        self.processed_files = []
        self.errors = []
        self.skipped_count = 0
        self.stop_flag = False

    @classmethod
    def get_available_input_formats(cls):
        """获取当前环境可实际处理的输入格式。"""
        formats = set(COMMON_INPUT_EXTENSIONS)
        if RAWPY_AVAILABLE:
            formats.update(RAW_CONVERSION_EXTENSIONS)
        if HEIF_SUPPORT_AVAILABLE:
            formats.update(HEIF_EXTENSIONS)
        return formats

    @staticmethod
    def _sanitize_output_name(name, fallback):
        """规范化输出文件名，移除路径和扩展名。"""
        candidate = os.path.basename(name).strip()
        if not candidate:
            return fallback

        stem, _ = os.path.splitext(candidate)
        return stem or fallback

    def _build_output_path(self, input_path, options):
        """生成不含冲突处理的目标路径。"""
        input_dir = os.path.dirname(input_path)
        input_name = os.path.splitext(os.path.basename(input_path))[0]
        output_dir = options.get('output_dir')
        if output_dir is None:
            output_dir = input_dir
        elif output_dir.startswith('subfolder:'):
            subfolder_name = output_dir[10:]
            output_dir = os.path.join(input_dir, subfolder_name)
            os.makedirs(output_dir, exist_ok=True)
        else:
            os.makedirs(output_dir, exist_ok=True)

        format_name = options.get('format', 'JPEG')
        ext = self.SUPPORTED_OUTPUT_FORMATS.get(format_name, ['.jpg'])[0]

        rename_overrides = options.get('rename_overrides', {})
        override_name = rename_overrides.get(input_path)
        if override_name:
            output_name = self._sanitize_output_name(override_name, input_name)
        else:
            rename_pattern = options.get('rename_pattern')
            if rename_pattern:
                output_name = rename_pattern.replace('{name}', input_name)

                now = datetime.now()
                output_name = output_name.replace('{date}', now.strftime('%Y%m%d'))
                output_name = output_name.replace('{time}', now.strftime('%H%M%S'))
                output_name = output_name.replace('{datetime}', now.strftime('%Y%m%d_%H%M%S'))
                output_name = output_name.replace('{format}', format_name.lower())
                output_name = output_name.replace('{FORMAT}', format_name.upper())
                output_name = output_name.replace('{ext}', ext[1:] if ext.startswith('.') else ext)

                if '{size}' in output_name:
                    max_width = options.get('max_width', 0)
                    max_height = options.get('max_height', 0)
                    if max_width or max_height:
                        size_info = f"{max_width or 'auto'}x{max_height or 'auto'}"
                    else:
                        size_info = 'original'
                    output_name = output_name.replace('{size}', size_info)

                if '{num' in output_name:
                    output_name = re.sub(
                        r'\{num(\d*)\}',
                        lambda match: str(options.get('file_index', 1)).zfill(
                            int(match.group(1)) if match.group(1) else 3
                        ),
                        output_name
                    )
            else:
                output_name = input_name

        output_name = self._sanitize_output_name(output_name, input_name)
        return os.path.join(output_dir, output_name + ext)

    def _resolve_conflict_path(self, output_path, options, reserved_paths=None):
        """根据冲突策略解析最终输出路径。"""
        reserved_paths = reserved_paths or set()
        conflict_action = options.get('conflict_action', '自动重命名')

        if output_path in reserved_paths:
            if conflict_action == '自动重命名':
                return self._make_unique_output_path(output_path, reserved_paths)
            if conflict_action == '跳过':
                return None
            return output_path

        if os.path.exists(output_path) and not options.get('overwrite', False):
            if conflict_action == '自动重命名':
                return self._make_unique_output_path(output_path, reserved_paths)
            if conflict_action == '跳过':
                return None

        return output_path

    def _make_unique_output_path(self, output_path, reserved_paths=None):
        """生成不会与现有文件或已规划路径冲突的输出路径。"""
        reserved_paths = reserved_paths or set()
        if output_path not in reserved_paths and not os.path.exists(output_path):
            return output_path

        directory = os.path.dirname(output_path)
        output_name, ext = os.path.splitext(os.path.basename(output_path))
        counter = 1
        while True:
            candidate = os.path.join(directory, f"{output_name}_{counter}{ext}")
            if candidate not in reserved_paths and not os.path.exists(candidate):
                return candidate
            counter += 1
    
    @staticmethod
    def convert(input_path, output_path, options=None):
        """
        转换单个文件
        
        参数:
            input_path: 输入文件路径
            output_path: 输出文件路径
            options: 转换选项字典
                - format: 输出格式
                - quality: 质量(1-100)
                - max_width: 最大宽度
                - max_height: 最大高度
                - max_file_size: 最大文件大小(KB)
                - keep_metadata: 是否保留元数据
                - raw_params: RAW处理参数
        
        返回:
            (成功标志, 原始大小, 输出大小, 错误信息)
        """
        if options is None:
            options = {}
        
        # 准备参数
        format = options.get('format', 'JPEG')
        quality = options.get('quality', 95)
        max_width = options.get('max_width')
        max_height = options.get('max_height')
        max_file_size = options.get('max_file_size')
        keep_metadata = options.get('keep_metadata', False)
        raw_params = options.get('raw_params')
        
        # 设置最大尺寸，允许只限制单边。
        max_size = None
        if max_width or max_height:
            max_size = (
                max_width if max_width else 10**9,
                max_height if max_height else 10**9
            )
        
        # 转换文件大小单位
        if max_file_size:
            max_file_size = max_file_size * 1024  # KB转换为字节
        
        # 调用转换函数
        if os.path.normcase(os.path.abspath(input_path)) == os.path.normcase(os.path.abspath(output_path)):
            return False, os.path.getsize(input_path), 0, "当前版本暂不支持原地覆盖转换，请保留原文件或修改输出位置/格式"

        return convert_photo(
            input_path, output_path, 
            quality=quality,
            max_size=max_size,
            max_file_size=max_file_size,
            format=format,
            keep_metadata=keep_metadata,
            raw_params=raw_params
        )
    
    def convert_photos(self, files, options, progress_callback=None, message_callback=None):
        """
        批量转换照片
        
        参数:
            files: 文件路径列表
            options: 转换选项
            progress_callback: 进度回调函数 (current, total)
            message_callback: 消息回调函数 (message)
        """
        self.processed_files = []
        self.errors = []
        self.skipped_count = 0
        self.stop_flag = False
        total = len(files)
        
        for i, file_path in enumerate(files):
            if self.stop_flag:
                break
                
            if progress_callback:
                # 计算进度百分比
                progress = int((i / total) * 100) if total > 0 else 0
                progress_callback(progress)
            
            try:
                # 添加文件序号
                options_with_index = options.copy()
                options_with_index['file_index'] = i + 1
                
                # 生成输出路径
                output_path = self._generate_output_path(file_path, options_with_index)
                
                # 如果返回None，表示跳过这个文件
                if output_path is None:
                    self.skipped_count += 1
                    if message_callback:
                        message_callback(f"跳过: {os.path.basename(file_path)} - 文件已存在")
                    continue
                
                # 转换文件
                success, original_size, output_size, error = self.convert(
                    file_path, output_path, options
                )
                
                if success:
                    if not options.get('keep_original', True):
                        input_path_norm = os.path.normcase(os.path.abspath(file_path))
                        output_path_norm = os.path.normcase(os.path.abspath(output_path))
                        if input_path_norm != output_path_norm and os.path.exists(file_path):
                            os.remove(file_path)

                    compression_rate = (1 - output_size / original_size) * 100 if original_size > 0 else 0
                    if message_callback:
                        message_callback(f"转换成功: {os.path.basename(file_path)} → {os.path.basename(output_path)} - 压缩率: {compression_rate:.1f}%")
                    self.processed_files.append({
                        'input': file_path,
                        'output': output_path,
                        'original_size': original_size,
                        'output_size': output_size,
                        'compression_rate': compression_rate
                    })
                else:
                    if message_callback:
                        message_callback(f"转换失败: {os.path.basename(file_path)} - {error}")
                    self.errors.append({
                        'file': file_path,
                        'error': error
                    })
                    
            except Exception as e:
                if message_callback:
                    message_callback(f"处理失败: {os.path.basename(file_path)} - {str(e)}")
                self.errors.append({
                    'file': file_path,
                    'error': str(e)
                })
        
        if progress_callback:
            # 完成时设置为100%
            progress_callback(100)
    
    def _generate_output_path(self, input_path, options):
        """生成输出文件路径"""
        resolved_output_paths = options.get('resolved_output_paths', {})
        if input_path in resolved_output_paths:
            return resolved_output_paths[input_path]

        output_path = self._build_output_path(input_path, options)
        return self._resolve_conflict_path(output_path, options)
    
    def stop(self):
        """停止转换"""
        self.stop_flag = True 