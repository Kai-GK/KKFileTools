# -*- coding: utf-8 -*-
"""
文件统计处理器核心模块
"""
import os
from pathlib import Path
from datetime import datetime
from collections import defaultdict
from PIL import Image
from PIL.ExifTags import TAGS
import warnings
from utils.image_compat import HEIF_EXTENSIONS, HEIF_SUPPORT_AVAILABLE
from utils.platform_utils import get_file_creation_time

# 配置PIL以处理大图片
Image.MAX_IMAGE_PIXELS = 500000000  # 将限制提高到5亿像素
warnings.filterwarnings('ignore', category=Image.DecompressionBombWarning)
# 忽略其他PIL警告
warnings.filterwarnings('ignore', message='Truncated File Read')
warnings.filterwarnings('ignore', message='Image appears to be a malformed MPO file')

class FileStatisticsProcessor:
    """文件统计处理器"""
    
    # 文件类型映射
    FILE_TYPE_MAPPING = {
        # 图片
        '.jpg': '图片文件',
        '.jpeg': '图片文件',
        '.png': '图片文件',
        '.gif': '动态图片',
        '.bmp': '位图文件',
        '.tiff': '图片文件',
        '.raw': 'RAW图片',
        '.heic': 'HEIC图片',
        '.heif': 'HEIF图片',
        '.webp': 'WebP图片',
        '.ico': '图标文件',
        '.svg': '矢量图',
        
        # 视频
        '.mp4': '视频文件',
        '.avi': '视频文件',
        '.mov': '视频文件',
        '.wmv': '视频文件',
        '.flv': '视频文件',
        '.mkv': '视频文件',
        '.m4v': '视频文件',
        '.mpg': '视频文件',
        '.mpeg': '视频文件',
        '.3gp': '视频文件',
        '.rmvb': '视频文件',
        '.rm': '视频文件',
        
        # 音频
        '.mp3': '音频文件',
        '.wav': '音频文件',
        '.flac': '无损音频',
        '.aac': '音频文件',
        '.ogg': '音频文件',
        '.wma': '音频文件',
        '.m4a': '音频文件',
        '.ape': '无损音频',
        
        # 文档
        '.doc': 'Word文档',
        '.docx': 'Word文档',
        '.xls': 'Excel表格',
        '.xlsx': 'Excel表格',
        '.ppt': 'PPT演示文稿',
        '.pptx': 'PPT演示文稿',
        '.pdf': 'PDF文档',
        '.txt': '文本文件',
        '.rtf': 'RTF文档',
        '.odt': 'OpenDocument文本',
        '.ods': 'OpenDocument表格',
        '.odp': 'OpenDocument演示文稿',
        
        # 压缩文件
        '.zip': '压缩文件',
        '.rar': '压缩文件',
        '.7z': '7-Zip压缩文件',
        '.tar': 'TAR归档文件',
        '.gz': 'GZ压缩文件',
        '.bz2': 'BZ2压缩文件',
        
        # 程序文件
        '.exe': '可执行文件',
        '.msi': '安装程序',
        '.app': 'Mac应用程序',
        '.deb': 'Debian软件包',
        '.rpm': 'RPM软件包',
        '.dmg': 'Mac磁盘映像',
        '.iso': '光盘映像',
        
        # 代码文件
        '.py': 'Python源代码',
        '.js': 'JavaScript代码',
        '.java': 'Java源代码',
        '.cpp': 'C++源代码',
        '.c': 'C源代码',
        '.cs': 'C#源代码',
        '.html': 'HTML网页',
        '.css': 'CSS样式表',
        '.php': 'PHP代码',
        '.rb': 'Ruby代码',
        '.go': 'Go源代码',
        '.rs': 'Rust源代码',
        '.swift': 'Swift源代码',
        '.kt': 'Kotlin源代码',
        '.ts': 'TypeScript代码',
        '.vue': 'Vue组件',
        '.jsx': 'React组件',
        '.json': 'JSON数据',
        '.xml': 'XML文件',
        '.yaml': 'YAML配置',
        '.yml': 'YAML配置',
        '.ini': '配置文件',
        '.cfg': '配置文件',
        '.conf': '配置文件',
        '.sh': 'Shell脚本',
        '.bat': '批处理文件',
        '.ps1': 'PowerShell脚本',
        
        # 数据文件
        '.sql': 'SQL文件',
        '.db': '数据库文件',
        '.sqlite': 'SQLite数据库',
        '.csv': 'CSV数据文件',
        '.log': '日志文件',
        
        # 其他
        '.md': 'Markdown文档',
        '.gitignore': 'Git忽略文件',
        '.env': '环境变量文件',
    }
    
    # 支持获取拍摄时间的图片格式
    IMAGE_EXTENSIONS_WITH_EXIF = {'.jpg', '.jpeg', '.tiff', '.raw', '.heic', '.heif'}
    
    def __init__(self):
        self.file_count = 0
        self.total_size = 0
        
    def scan_directory(self, directory, progress_callback=None, message_callback=None):
        """扫描目录"""
        result = defaultdict(list)
        self.file_count = 0
        self.total_size = 0
        
        # 先计算总文件数（添加容错处理）
        if message_callback:
            message_callback("正在计算文件数量...")
        
        total_files = 0
        try:
            # 使用容错方式计算文件数
            for _ in self._safe_rglob(directory):
                try:
                    if _.is_file():
                        total_files += 1
                except (OSError, PermissionError):
                    # 忽略无法访问的文件
                    pass
        except Exception as e:
            if message_callback:
                message_callback(f"计算文件数时出现错误，继续扫描: {str(e)}")
        
        if total_files == 0:
            if message_callback:
                message_callback("未找到任何文件")
            return dict(result)
            
        if message_callback:
            message_callback(f"找到 {total_files} 个文件，开始扫描...")
            
        # 扫描文件（添加容错处理）
        scanned_count = 0
        try:
            for path in self._safe_rglob(directory):
                try:
                    if path.is_file():
                        try:
                            file_info = self.get_file_info(path)
                            ext = file_info['ext'].lower()
                            result[ext].append(file_info)
                            self.file_count += 1
                            self.total_size += file_info['size']
                            scanned_count += 1
                            
                            # 更新进度
                            if progress_callback and total_files > 0:
                                progress = int(scanned_count / total_files * 100)
                                progress_callback(min(progress, 100))
                                
                            # 每100个文件更新一次状态
                            if message_callback and scanned_count % 100 == 0:
                                message_callback(f"已扫描 {scanned_count}/{total_files} 个文件...")
                                
                        except Exception as e:
                            # 忽略无法访问的文件
                            pass
                except (OSError, PermissionError):
                    # 忽略无法判断是否为文件的路径
                    pass
        except Exception as e:
            if message_callback:
                message_callback(f"扫描过程中出现错误，已扫描 {scanned_count} 个文件: {str(e)}")
                    
        if message_callback:
            message_callback(f"扫描完成，共 {self.file_count} 个文件")
            
        return dict(result)
    
    def _safe_rglob(self, directory):
        """安全的递归遍历文件，添加容错处理"""
        try:
            path = Path(directory)
            # 使用 try-except 包装每个路径的访问
            for p in path.rglob('*'):
                try:
                    # 尝试访问路径，如果失败则跳过
                    p.exists()
                    yield p
                except (OSError, PermissionError, FileNotFoundError):
                    # 跳过无法访问的路径（如断开的符号链接）
                    continue
        except Exception:
            # 如果 rglob 本身失败，返回空迭代器
            return
        
    def get_file_info(self, file_path):
        """获取文件信息"""
        stat = file_path.stat()
        
        file_info = {
            'path': str(file_path),
            'name': file_path.name,
            'ext': file_path.suffix or '(无扩展名)',
            'size': stat.st_size,
            'modified_time': datetime.fromtimestamp(stat.st_mtime),
            'created_time': get_file_creation_time(str(file_path), stat),
            'taken_time': None
        }
        
        # 尝试获取图片拍摄时间
        if file_info['ext'].lower() in self.IMAGE_EXTENSIONS_WITH_EXIF:
            taken_time = self.get_image_taken_time(file_path)
            if taken_time:
                file_info['taken_time'] = taken_time
                
        return file_info
        
    def get_image_taken_time(self, file_path):
        """获取图片拍摄时间"""
        try:
            ext = file_path.suffix.lower()
            if ext in HEIF_EXTENSIONS and not HEIF_SUPPORT_AVAILABLE:
                return None

            image = Image.open(file_path)
            exifdata = image.getexif()
            
            if exifdata:
                preferred_tags = ["DateTimeOriginal", "DateTimeDigitized", "DateTime"]
                for preferred_tag in preferred_tags:
                    for tag_id in exifdata:
                        tag = TAGS.get(tag_id, tag_id)
                        if tag != preferred_tag:
                            continue

                        data = exifdata.get(tag_id)
                        if not data:
                            continue

                        try:
                            return datetime.strptime(str(data), "%Y:%m:%d %H:%M:%S")
                        except Exception:
                            continue
        except:
            pass
            
        return None
        
    def get_file_type_description(self, ext):
        """获取文件类型描述"""
        ext_lower = ext.lower()
        return self.FILE_TYPE_MAPPING.get(ext_lower, self._get_generic_type(ext_lower))
        
    def _get_generic_type(self, ext):
        """获取通用文件类型"""
        if not ext or ext == '(无扩展名)':
            return '无扩展名文件'
            
        # 根据扩展名前缀判断
        ext = ext.lstrip('.')
        
        if ext.startswith('~') or ext.endswith('~'):
            return '临时文件'
        elif ext.endswith('_bak') or ext.endswith('.bak'):
            return '备份文件'
        elif ext.isdigit():
            return '数字扩展名文件'
        else:
            return f'{ext.upper()}文件' 