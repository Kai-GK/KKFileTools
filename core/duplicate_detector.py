# -*- coding: utf-8 -*-
"""
重复文件排查核心模块

提供两种扫描模式：
1. scan_duplicate_files —— 扫描多个路径，按校验码分组找出重复文件
2. scan_single_file    —— 给定参考文件，在多个路径中查找相同校验码的文件

校验算法复用 photo_video_processor.PhotoVideoProcessor.HASH_ALGORITHM_MAP。
BLAKE3 不可用时自动降级为 SHA-256。
"""

import os
import hashlib
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

from core.photo_video_processor import PhotoVideoProcessor

# 引用已有的算法映射表，避免重复定义
HASH_ALGORITHM_MAP = PhotoVideoProcessor.HASH_ALGORITHM_MAP

# 默认算法（界面下拉框默认值）
DEFAULT_ALGORITHM = "MD5"

# BLAKE3 可用性检测
try:
    import blake3 as _blake3_module  # noqa: F401
    BLAKE3_AVAILABLE = True
except ImportError:
    BLAKE3_AVAILABLE = False


def _resolve_algorithm(algorithm_name: str) -> str:
    """
    将 UI 展示名转为 hashlib 构造器名称。
    BLAKE3 不可用时自动降级为 SHA-256。
    """
    digest_name = HASH_ALGORITHM_MAP.get(algorithm_name, algorithm_name.lower())
    if digest_name == "blake3" and not BLAKE3_AVAILABLE:
        return "sha256"
    return digest_name


def calculate_file_hash(file_path: str, algorithm_name: str = DEFAULT_ALGORITHM,
                        chunk_size: int = 65536) -> str:
    """
    计算单个文件的校验码。

    Args:
        file_path: 文件路径
        algorithm_name: 算法展示名（如 "MD5"、"SHA-256"）
        chunk_size: 读取块大小，默认 64KB

    Returns:
        十六进制校验码字符串
    """
    digest_name = _resolve_algorithm(algorithm_name)

    if digest_name == "blake3":
        # BLAKE3 使用独立库
        import blake3
        hasher = blake3.blake3()
    else:
        hasher = hashlib.new(digest_name)

    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(chunk_size), b""):
            hasher.update(chunk)

    return hasher.hexdigest()


class DuplicateDetector:
    """重复文件检测器"""

    def __init__(self):
        self.stop_flag = False
        # 缓存键: (绝对路径, 文件大小, 修改时间ns, 算法名) → 校验码
        self._hash_cache: dict[tuple, str] = {}

    def stop(self):
        """停止当前扫描。"""
        self.stop_flag = True

    def reset(self):
        """重置停止标志和缓存。"""
        self.stop_flag = False
        self._hash_cache.clear()

    # ------------------------------------------------------------------
    # 模式一：扫描重复文件
    # ------------------------------------------------------------------
    def scan_duplicate_files(self, paths: list[str], recursive_flags: list[bool],
                             algorithm_name: str = DEFAULT_ALGORITHM,
                             collect_progress_callback=None,
                             hash_progress_callback=None,
                             message_callback=None,
                             file_filter=None,
                             match_extension: bool = False) -> dict:
        """
        扫描多个路径，找出所有重复文件并按校验码分组。

        Args:
            paths: 要扫描的目录列表
            recursive_flags: 与 paths 对应的是否包含子目录标志
            algorithm_name: 校验算法名
            collect_progress_callback: 收集阶段进度(int 0-100)
            hash_progress_callback: 校验码阶段进度(int 0-100)
            message_callback: message(str)
            file_filter: 可选的过滤函数 file_filter(file_path) → bool
            match_extension: True 时扩展名不同的文件直接跳过（不计算校验码）

        Returns:
            dict: {
                'groups': {hash_value: [file_info, ...]},  # 仅包含 count > 1
                'total_files': int,
                'total_groups': int,
                'duplicate_count': int,
                'duplicate_size': int,
            }
        """
        self.reset()
        result = {
            'groups': {},
            'total_files': 0,
            'total_groups': 0,
            'duplicate_count': 0,
            'duplicate_size': 0,
        }

        try:
            # 第一步：收集所有文件
            if message_callback:
                message_callback("正在收集文件...")
            all_files = self._collect_files(paths, recursive_flags, file_filter,
                                           message_callback=message_callback,
                                           progress_callback=collect_progress_callback)
            result['total_files'] = len(all_files)

            if len(all_files) < 2:
                if message_callback:
                    message_callback("文件数量不足，无需比较")
                return result

            # 第二步：按大小分组预筛 — 唯一大小的文件不可能重复
            size_groups = self._group_by_size(all_files)
            candidates = self._filter_candidates(size_groups, match_extension)
            skipped = len(all_files) - len(candidates)
            if message_callback:
                message_callback(
                    f"预筛完成: {len(all_files)} 个文件中 {skipped} 个已排除，"
                    f"需计算校验码 {len(candidates)} 个"
                )

            if len(candidates) < 2:
                if message_callback:
                    message_callback("没有可能重复的文件")
                return result

            # 第三步：只对候选文件并行计算校验码
            if message_callback:
                message_callback(f"正在计算 {len(candidates)} 个文件的校验码...")
            file_hashes = self._compute_hashes_parallel(
                candidates, algorithm_name, hash_progress_callback, message_callback
            )

            if self.stop_flag:
                return result

            # 第三步：按校验码分组
            if message_callback:
                message_callback("正在分组重复文件...")
            hash_groups: dict[str, list] = {}
            for file_path, file_hash in file_hashes.items():
                hash_groups.setdefault(file_hash, []).append(
                    all_files[file_path]
                )

            # 仅保留 count > 1 的组
            for h, group in hash_groups.items():
                if len(group) > 1:
                    result['groups'][h] = group
                    group_size = sum(f['size'] for f in group)
                    largest = max(f['size'] for f in group)
                    result['duplicate_size'] += group_size - largest
                    result['duplicate_count'] += len(group) - 1

            result['total_groups'] = len(result['groups'])

            if message_callback:
                message_callback(
                    f"扫描完成：共 {result['total_files']} 个文件，"
                    f"{result['total_groups']} 组重复"
                )

        except Exception as e:
            if message_callback:
                message_callback(f"扫描出错: {str(e)}")

        return result

    # ------------------------------------------------------------------
    # 模式二：指定文件查找
    # ------------------------------------------------------------------
    def scan_single_file(self, target_file: str, paths: list[str],
                         recursive_flags: list[bool],
                         algorithm_name: str = DEFAULT_ALGORITHM,
                         collect_progress_callback=None,
                         hash_progress_callback=None,
                         message_callback=None,
                         match_extension: bool = False) -> dict:
        """
        在多个路径中查找与指定文件校验码相同的所有文件。

        Args:
            target_file: 参考文件路径
            paths: 搜索目录列表
            recursive_flags: 与 paths 对应的是否包含子目录标志
            algorithm_name: 校验算法名
            collect_progress_callback: 收集阶段进度(int 0-100)
            hash_progress_callback: 校验码阶段进度(int 0-100)
            message_callback: message(str)
            match_extension: True 时扩展名不同的文件直接跳过

        Returns:
            dict: {
                'target_hash': str,
                'matches': [file_info, ...],  # 包含目标文件本身
                'total_scanned': int,
            }
        """
        self.reset()
        result = {
            'target_hash': '',
            'matches': [],
            'total_scanned': 0,
        }

        try:
            # 计算参考文件校验码
            if message_callback:
                message_callback("正在计算参考文件校验码...")
            target_stat = os.stat(target_file)
            target_hash = self._get_hash_cached(
                target_file, algorithm_name, target_stat
            )
            result['target_hash'] = target_hash
            target_size = target_stat.st_size
            target_ext = os.path.splitext(target_file)[1].lower()

            # 收集搜索路径中的文件
            if message_callback:
                message_callback("正在收集搜索文件...")
            all_files = self._collect_files(paths, recursive_flags,
                                           message_callback=message_callback,
                                           progress_callback=collect_progress_callback)
            # 排除目标文件本身
            target_abs = os.path.abspath(target_file)
            all_files.pop(target_abs, None)

            result['total_scanned'] = len(all_files)

            if not all_files:
                if message_callback:
                    message_callback("搜索路径中没有找到文件")
                return result

            # 预筛：只保留大小相同（可能重复）的文件
            candidates = {}
            for file_path, info in all_files.items():
                if info['size'] != target_size:
                    continue
                if match_extension:
                    file_ext = os.path.splitext(info['name'])[1].lower()
                    if file_ext != target_ext:
                        continue
                candidates[file_path] = info

            skipped = len(all_files) - len(candidates)
            if message_callback:
                message_callback(
                    f"预筛完成: {len(all_files)} 个文件中 {skipped} 个已排除，"
                    f"需比对 {len(candidates)} 个"
                )

            if not candidates:
                if message_callback:
                    message_callback("没有可能重复的文件")
                return result

            # 逐文件计算校验码并比较（只对候选文件）
            total = len(candidates)
            if message_callback:
                message_callback(f"正在比对 {total} 个候选文件...")
            completed = 0
            for file_path, info in candidates.items():
                if self.stop_flag:
                    break
                file_hash = self._get_hash_cached(
                    file_path, algorithm_name, info.get('stat')
                )
                if file_hash == target_hash:
                    result['matches'].append(info)
                completed += 1
                if hash_progress_callback:
                    hash_progress_callback(int(completed / total * 100))
                if message_callback:
                    message_callback(
                        f"正在比对: {info['name']} ({completed}/{total})，剩余 {total - completed} 个文件"
                    )

            if message_callback:
                message_callback(
                    f"比对完成，找到 {len(result['matches'])} 个相同文件"
                )

        except Exception as e:
            if message_callback:
                message_callback(f"查找出错: {str(e)}")

        return result

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------
    @staticmethod
    def _group_by_size(all_files: dict[str, dict]) -> dict[int, list[tuple[str, dict]]]:
        """按文件大小分组，仅保留同大小文件数 >= 2 的组。"""
        size_map: dict[int, list] = {}
        for fpath, info in all_files.items():
            size_map.setdefault(info['size'], []).append((fpath, info))
        return {sz: items for sz, items in size_map.items() if len(items) >= 2}

    @staticmethod
    def _filter_candidates(size_groups: dict[int, list],
                           match_extension: bool) -> dict[str, dict]:
        """从大小分组中提取候选文件字典。若 match_extension=True，同组内扩展名不同的文件会被剔除。"""
        candidates: dict[str, dict] = {}
        for _sz, items in size_groups.items():
            if match_extension:
                # 按扩展名分组，只保留同扩展名且 >= 2 的子组
                ext_map: dict[str, list] = {}
                for fpath, info in items:
                    ext = os.path.splitext(info['name'])[1].lower()
                    ext_map.setdefault(ext, []).append((fpath, info))
                for ext_items in ext_map.values():
                    if len(ext_items) >= 2:
                        for fpath, info in ext_items:
                            candidates[fpath] = info
            else:
                for fpath, info in items:
                    candidates[fpath] = info
        return candidates

    def _collect_files(self, paths: list[str], recursive_flags: list[bool],
                       file_filter=None, message_callback=None,
                       progress_callback=None) -> dict[str, dict]:
        """
        收集指定路径下的所有文件信息。

        progress_callback 会在收集完成时回调 100，中间通过 message_callback 实时更新。
        """
        """
        收集指定路径下的所有文件信息。

        Returns:
            {绝对路径: {path, name, size, modified, stat}}
        """
        all_files: dict[str, dict] = {}
        last_report = 0  # 上次汇报时的文件数
        report_interval = 50  # 每收集多少个文件汇报一次

        for root_path, recursive in zip(paths, recursive_flags):
            if self.stop_flag:
                break
            root_path = os.path.abspath(root_path)
            if not os.path.isdir(root_path):
                continue
            if message_callback:
                short_path = root_path if len(root_path) < 50 else '...' + root_path[-47:]
                message_callback(f"正在收集文件: {short_path} (已找到 {len(all_files)} 个)")

            if recursive:
                walker = os.walk(root_path)
            else:
                # 非递归：只遍历顶层
                try:
                    entries = os.listdir(root_path)
                except OSError:
                    continue
                walker = [(root_path, [], entries)]

            for dirpath, _dirnames, filenames in walker:
                if self.stop_flag:
                    break
                for fname in filenames:
                    if self.stop_flag:
                        break
                    fpath = os.path.join(dirpath, fname)
                    if file_filter and not file_filter(fpath):
                        continue
                    try:
                        st = os.stat(fpath)
                        if st.st_size == 0:
                            continue  # 跳过空文件
                        all_files[os.path.abspath(fpath)] = {
                            'path': fpath,
                            'name': fname,
                            'size': st.st_size,
                            'modified': datetime.fromtimestamp(st.st_mtime),
                            'stat': st,
                        }
                    except OSError:
                        continue

                    # 定期汇报进度，避免界面长时间无更新
                    count = len(all_files)
                    if count - last_report >= report_interval:
                        last_report = count
                        if message_callback:
                            short_path = dirpath if len(dirpath) < 40 else '...' + dirpath[-37:]
                            message_callback(
                                f"正在收集文件: {short_path} (已找到 {count} 个)"
                            )

        # 收集完毕
        if message_callback:
            message_callback(f"文件收集完成，共 {len(all_files)} 个")
        if progress_callback:
            progress_callback(100)

        return all_files

    def _compute_hashes_parallel(self, files: dict[str, dict],
                                 algorithm_name: str,
                                 progress_callback,
                                 message_callback) -> dict[str, str]:
        """
        并行计算所有文件的校验码。

        Returns:
            {绝对路径: hash_value}
        """
        results: dict[str, str] = {}
        completed = 0
        total = len(files)

        def _worker(file_path, info):
            return file_path, self._get_hash_cached(
                file_path, algorithm_name, info.get('stat')
            )

        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = {
                executor.submit(_worker, fp, info): fp
                for fp, info in files.items()
            }
            for future in as_completed(futures):
                if self.stop_flag:
                    executor.shutdown(wait=False)
                    break
                try:
                    file_path, file_hash = future.result()
                    results[file_path] = file_hash
                except Exception as e:
                    if message_callback:
                        failed = futures[future]
                        message_callback(f"计算失败: {os.path.basename(failed)} - {e}")
                completed += 1
                if progress_callback:
                    progress_callback(int(completed / total * 100))
                if message_callback:
                    current_name = os.path.basename(futures[future])
                    message_callback(
                        f"正在计算校验码: {current_name} ({completed}/{total})，剩余 {total - completed} 个文件"
                    )

        return results

    def _get_hash_cached(self, file_path: str, algorithm_name: str,
                         stat_result=None) -> str:
        """
        获取文件校验码，带缓存。缓存键包含 (路径, 大小, 修改时间ns, 算法)。
        """
        if stat_result is None:
            try:
                stat_result = os.stat(file_path)
            except OSError:
                return calculate_file_hash(file_path, algorithm_name)

        abs_path = os.path.abspath(file_path)
        cache_key = (
            abs_path,
            stat_result.st_size,
            stat_result.st_mtime_ns,
            algorithm_name,
        )

        cached = self._hash_cache.get(cache_key)
        if cached is not None:
            return cached

        file_hash = calculate_file_hash(file_path, algorithm_name)
        self._hash_cache[cache_key] = file_hash
        return file_hash

    # ------------------------------------------------------------------
    # 文件夹对聚合（模式一专用）
    # ------------------------------------------------------------------
    @staticmethod
    def aggregate_folder_pairs(groups: dict[str, list]) -> list[dict]:
        """
        将校验码分组聚合为文件夹对统计。

        Args:
            groups: {hash_value: [file_info, ...]}

        Returns:
            list[dict]: [
                {
                    'folder_a': str,
                    'folder_b': str,
                    'shared_count': int,
                    'shared_size': int,
                    'files': [
                        {'hash': str, 'group': [file_info, ...]},
                        ...
                    ]
                },
                ...
            ]
        """
        # {(folder_a, folder_b): {'shared_count', 'shared_size', 'files'}}
        pair_stats: dict[tuple, dict] = {}

        for hash_val, file_list in groups.items():
            if len(file_list) < 2:
                continue
            # 每对文件夹之间建立关联
            folders = list(set(
                os.path.dirname(os.path.abspath(f['path'])) for f in file_list
            ))
            # 同一目录内的重复也计入
            for i in range(len(folders)):
                for j in range(i + 1, len(folders)):
                    fa, fb = sorted([folders[i], folders[j]])
                    key = (fa, fb)
                    if key not in pair_stats:
                        pair_stats[key] = {
                            'folder_a': fa,
                            'folder_b': fb,
                            'shared_count': 0,
                            'shared_size': 0,
                            'files': [],
                        }
                    # 该组中来自这两个文件夹的文件
                    group_files = [
                        f for f in file_list
                        if os.path.dirname(os.path.abspath(f['path'])) in (fa, fb)
                    ]
                    if len(group_files) >= 2:
                        pair_stats[key]['shared_count'] += len(group_files) - 1
                        group_size = sum(f['size'] for f in group_files)
                        largest = max(f['size'] for f in group_files)
                        pair_stats[key]['shared_size'] += group_size - largest
                        pair_stats[key]['files'].append({
                            'hash': hash_val,
                            'group': group_files,
                        })

        # 按共享文件数降序排列
        pairs = sorted(
            pair_stats.values(),
            key=lambda x: x['shared_count'],
            reverse=True,
        )
        return pairs
