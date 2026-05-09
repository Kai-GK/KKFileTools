# -*- coding: utf-8 -*-
"""
相似照片处理核心模块
"""
import os
import hashlib
from pathlib import Path
from PIL import Image
from datetime import datetime
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from utils.file_operations import TRASH_SUPPORT_AVAILABLE, move_to_staging, send_path_to_trash
from utils.image_compat import HEIF_EXTENSIONS, HEIF_SUPPORT_AVAILABLE

# 尝试导入imagehash
try:
    import imagehash
    IMAGEHASH_AVAILABLE = True
except ImportError:
    IMAGEHASH_AVAILABLE = False
    print("警告: imagehash库未安装，相似照片查找功能将受限")

class SimilarPhotoProcessor:
    """相似照片处理器"""
    
    # 支持的图片格式
    SUPPORTED_FORMATS = {
        '.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.tif', 
        '.webp', '.ico', '.heic', '.heif'
    }
    
    def __init__(self):
        self.image_cache = {}  # 缓存已计算的哈希值
        self.stop_flag = False
        
    def scan_for_similar_photos(self, folder_path, similarity_threshold=95, 
                               progress_callback=None, message_callback=None):
        """
        扫描文件夹查找相似照片
        similarity_threshold: 相似度阈值（0-100）
        """
        self.stop_flag = False
        results = {
            'groups': [],  # 相似照片组
            'total_scanned': 0,
            'total_groups': 0,
            'potential_space_saved': 0
        }
        
        try:
            # 第一步：收集所有图片文件
            if message_callback:
                message_callback("正在收集图片文件...")
                
            all_images = self._collect_images(folder_path)
            results['total_scanned'] = len(all_images)
            
            if len(all_images) < 2:
                if message_callback:
                    message_callback("图片数量不足，无需比较")
                return results
                
            # 第二步：计算所有图片的哈希值
            if message_callback:
                message_callback(f"正在分析 {len(all_images)} 张图片...")
                
            image_hashes = self._calculate_hashes_parallel(
                all_images, progress_callback, message_callback
            )
            
            if self.stop_flag:
                return results
                
            # 第三步：查找相似图片组
            if message_callback:
                message_callback("正在查找相似照片...")
                
            similar_groups = self._find_similar_groups(
                image_hashes, similarity_threshold
            )
            
            # 第四步：整理结果
            for group in similar_groups:
                if len(group) > 1:
                    group_info = self._create_group_info(group)
                    results['groups'].append(group_info)
                    # 计算可节省空间（保留一张，删除其他）
                    results['potential_space_saved'] += group_info['duplicate_size']
                    
            results['total_groups'] = len(results['groups'])
            
            if message_callback:
                message_callback(f"找到 {results['total_groups']} 组相似照片")
                
        except Exception as e:
            if message_callback:
                message_callback(f"扫描出错: {str(e)}")
                
        return results
        
    def _collect_images(self, folder_path):
        """收集文件夹中的所有图片"""
        images = []
        
        for root, dirs, files in os.walk(folder_path):
            for file in files:
                if self.stop_flag:
                    break
                    
                ext = os.path.splitext(file)[1].lower()
                if ext in self.SUPPORTED_FORMATS:
                    file_path = os.path.join(root, file)
                    try:
                        stat = os.stat(file_path)
                        images.append({
                            'path': file_path,
                            'name': file,
                            'size': stat.st_size,
                            'modified': datetime.fromtimestamp(stat.st_mtime)
                        })
                    except:
                        pass
                        
        return images
        
    def _calculate_hashes_parallel(self, images, progress_callback, message_callback):
        """并行计算图片哈希值"""
        image_hashes = {}
        completed = 0
        
        # 使用线程池并行处理
        with ThreadPoolExecutor(max_workers=4) as executor:
            # 提交所有任务
            future_to_image = {
                executor.submit(self._calculate_image_hashes, img): img 
                for img in images
            }
            
            # 处理完成的任务
            for future in as_completed(future_to_image):
                if self.stop_flag:
                    executor.shutdown(wait=False)
                    break
                    
                image = future_to_image[future]
                try:
                    hashes = future.result()
                    if hashes:
                        image_hashes[image['path']] = {
                            'info': image,
                            'hashes': hashes
                        }
                except Exception as e:
                    if message_callback:
                        message_callback(f"处理失败: {image['name']} - {str(e)}")
                        
                completed += 1
                if progress_callback:
                    progress = int(completed / len(images) * 100)
                    progress_callback(progress)
                    
        return image_hashes
        
    def _calculate_image_hashes(self, image_info):
        """计算单张图片的多种哈希值"""
        try:
            # 检查缓存
            path = image_info['path']
            if path in self.image_cache:
                return self.image_cache[path]
                
            # 计算MD5（始终可用）
            md5_hash = self._calculate_file_md5(path)

            # HEIC/HEIF 在未安装解码插件时，回退到仅基于文件内容的判断。
            ext = os.path.splitext(path)[1].lower()
            if ext in HEIF_EXTENSIONS and not HEIF_SUPPORT_AVAILABLE:
                hashes = {
                    'md5': md5_hash,
                    'perceptual_available': False
                }
                self.image_cache[path] = hashes
                return hashes
            
            # 如果imagehash不可用，只返回MD5
            if not IMAGEHASH_AVAILABLE:
                hashes = {
                    'md5': md5_hash,
                    'perceptual_available': False
                }
                self.image_cache[path] = hashes
                return hashes
                
            # 打开图片
            img = Image.open(path)
            
            # 如果是RGBA，转换为RGB
            if img.mode == 'RGBA':
                background = Image.new('RGB', img.size, (255, 255, 255))
                background.paste(img, mask=img.split()[3])
                img = background
            elif img.mode not in ['RGB', 'L']:
                img = img.convert('RGB')
                
            # 计算多种哈希值以提高准确性
            hashes = {
                'ahash': str(imagehash.average_hash(img)),
                'phash': str(imagehash.phash(img)),
                'dhash': str(imagehash.dhash(img)),
                'whash': str(imagehash.whash(img)),
                'md5': md5_hash,
                'perceptual_available': True
            }
            
            # 缓存结果
            self.image_cache[path] = hashes
            
            return hashes
            
        except Exception as e:
            return None
            
    def _calculate_file_md5(self, file_path):
        """计算文件MD5"""
        hash_md5 = hashlib.md5()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_md5.update(chunk)
        return hash_md5.hexdigest()
        
    def _find_similar_groups(self, image_hashes, threshold):
        """查找相似图片组"""
        groups = []
        processed = set()
        
        # 将路径列表转换为列表以便索引访问
        paths = list(image_hashes.keys())
        
        for i, path1 in enumerate(paths):
            if path1 in processed:
                continue
                
            group = [image_hashes[path1]]
            processed.add(path1)
            
            # 与后面的图片比较
            for j in range(i + 1, len(paths)):
                path2 = paths[j]
                if path2 in processed:
                    continue
                    
                # 计算相似度
                similarity = self._calculate_similarity(
                    image_hashes[path1]['hashes'],
                    image_hashes[path2]['hashes']
                )
                
                if similarity >= threshold:
                    group.append(image_hashes[path2])
                    processed.add(path2)
                    
            if len(group) > 1:
                groups.append(group)
                
        return groups
        
    def _calculate_similarity(self, hashes1, hashes2):
        """计算两张图片的相似度"""
        if not hashes1 or not hashes2:
            return 0
            
        # 如果MD5相同，直接返回100%
        if hashes1['md5'] == hashes2['md5']:
            return 100
            
        # 无可用感知哈希时，只能判断是否完全相同。
        if not IMAGEHASH_AVAILABLE:
            return 0

        if not hashes1.get('perceptual_available') or not hashes2.get('perceptual_available'):
            return 0  # 不相同则返回0
            
        # 计算各种哈希的相似度
        similarities = []
        
        for hash_type in ['ahash', 'phash', 'dhash', 'whash']:
            if hash_type in hashes1 and hash_type in hashes2:
                hash1 = imagehash.hex_to_hash(hashes1[hash_type])
                hash2 = imagehash.hex_to_hash(hashes2[hash_type])
                # 计算汉明距离并转换为相似度百分比
                distance = hash1 - hash2
                similarity = (1 - distance / len(hash1.hash) ** 2) * 100
                similarities.append(similarity)
                
        # 返回平均相似度
        return sum(similarities) / len(similarities) if similarities else 0
        
    def _create_group_info(self, group):
        """创建相似组信息"""
        # 按文件大小降序排序
        sorted_group = sorted(group, key=lambda x: x['info']['size'], reverse=True)
        
        # 计算组信息
        total_size = sum(item['info']['size'] for item in sorted_group)
        duplicate_size = total_size - sorted_group[0]['info']['size']
        
        return {
            'images': [item['info'] for item in sorted_group],
            'total_size': total_size,
            'duplicate_size': duplicate_size,
            'count': len(sorted_group),
            'best_quality': sorted_group[0]['info']  # 假设最大的质量最好
        }
        
    def stop_scanning(self):
        """停止扫描"""
        self.stop_flag = True

    def _get_delete_action_label(self, delete_mode):
        """获取删除模式对应的用户可读文案。"""
        labels = {
            'trash': '移到系统回收站',
            'quarantine': '移动到待删除目录',
            'permanent': '永久删除',
        }
        return labels.get(delete_mode, '处理')

    def delete_images(self, images, delete_mode='trash', quarantine_dir=None,
                     preserve_relative=False, base_dir=None):
        """处理指定图片列表。"""
        deleted_files = []
        moved_files = []
        failed_files = []
        freed_space = 0

        for image in images:
            image_path = image['path']
            try:
                if delete_mode == 'trash':
                    send_path_to_trash(image_path)
                    moved_target = None
                elif delete_mode == 'quarantine':
                    if not quarantine_dir:
                        raise ValueError("未设置待删除目录")
                    moved_target = move_to_staging(
                        image_path,
                        quarantine_dir,
                        relative_root=base_dir,
                        preserve_relative=preserve_relative,
                    )
                elif delete_mode == 'permanent':
                    os.remove(image_path)
                    moved_target = None
                else:
                    raise ValueError(f"不支持的删除模式: {delete_mode}")

                deleted_files.append(image_path)
                freed_space += image['size']
                if moved_target:
                    moved_files.append({
                        'source': image_path,
                        'target': moved_target,
                    })
            except Exception as error:
                failed_files.append({
                    'path': image_path,
                    'name': image.get('name', os.path.basename(image_path)),
                    'error': str(error),
                })

        return {
            'deleted_count': len(deleted_files),
            'failed_count': len(failed_files),
            'freed_space': freed_space,
            'deleted_files': deleted_files,
            'failed_files': failed_files,
            'moved_files': moved_files,
            'action_label': self._get_delete_action_label(delete_mode),
            'trash_support_available': TRASH_SUPPORT_AVAILABLE,
        }
        
    def delete_duplicates(self, groups, keep_strategy='largest', delete_mode='trash',
                         quarantine_dir=None, preserve_relative=False, base_dir=None):
        """
        删除重复照片
        keep_strategy: 保留策略 'largest'|'oldest'|'newest'
        """
        duplicate_images = []
        
        for group in groups:
            images = group['images']
            
            # 根据策略选择要保留的文件
            if keep_strategy == 'largest':
                keep_image = max(images, key=lambda x: x['size'])
            elif keep_strategy == 'oldest':
                keep_image = min(images, key=lambda x: x['modified'])
            elif keep_strategy == 'newest':
                keep_image = max(images, key=lambda x: x['modified'])
            else:
                keep_image = images[0]
                
            # 删除其他文件
            for image in images:
                if image['path'] != keep_image['path']:
                    duplicate_images.append(image)

        return self.delete_images(
            duplicate_images,
            delete_mode=delete_mode,
            quarantine_dir=quarantine_dir,
            preserve_relative=preserve_relative,
            base_dir=base_dir,
        )