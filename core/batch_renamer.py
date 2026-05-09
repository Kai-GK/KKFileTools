# -*- coding: utf-8 -*-
"""
批量重命名核心模块
"""
import os
import re
from pathlib import Path
from datetime import datetime
from collections import Counter
import uuid
from utils.platform_utils import get_file_creation_time

class BatchRenamer:
    """批量重命名处理器"""
    
    def __init__(self):
        self.renamed_files = []
        self.errors = []
        self.stop_flag = False
        
    def preview_rename(self, files, rules):
        """
        预览重命名结果
        files: 文件路径列表
        rules: 重命名规则
        返回: [(原始路径, 新路径, 是否冲突), ...]
        """
        preview_results = []
        
        for i, file_path in enumerate(files):
            if self.stop_flag:
                break
                
            try:
                # 获取新文件名
                new_name = self._apply_rules(file_path, rules, i)
                
                # 获取目录和扩展名
                directory = os.path.dirname(file_path)
                _, ext = os.path.splitext(file_path)
                
                # 保持扩展名（除非规则中包含扩展名）
                if not new_name.endswith(ext) and rules.get('keep_extension', True):
                    new_name += ext
                    
                # 构建完整路径
                new_path = os.path.join(directory, new_name)
                
                preview_results.append({
                    'original': file_path,
                    'new': new_path,
                    'new_name': new_name
                })
                
            except Exception as e:
                preview_results.append({
                    'original': file_path,
                    'new': file_path,
                    'conflict': False,
                    'error': str(e)
                })
                
        valid_results = [
            item for item in preview_results
            if 'error' not in item and item['original'] != item['new']
        ]
        original_keys = {
            self._path_key(item['original'])
            for item in valid_results
        }
        target_counts = Counter(
            self._path_key(item['new'])
            for item in valid_results
        )

        for item in preview_results:
            if 'error' in item or item['original'] == item['new']:
                item['conflict'] = False
                item['conflict_reason'] = None
                continue

            new_key = self._path_key(item['new'])
            external_conflict = (
                os.path.exists(item['new']) and
                new_key not in original_keys
            )
            duplicate_target = target_counts[new_key] > 1

            item['conflict'] = external_conflict or duplicate_target
            if duplicate_target:
                item['conflict_reason'] = 'duplicate_target'
            elif external_conflict:
                item['conflict_reason'] = 'existing_target'
            else:
                item['conflict_reason'] = None

        return preview_results
        
    def _apply_rules(self, file_path, rules, index):
        """应用重命名规则"""
        # 获取原始文件名（不含扩展名）
        base_name = os.path.splitext(os.path.basename(file_path))[0]
        ext = os.path.splitext(file_path)[1]
        
        # 初始名称
        new_name = base_name
        
        # 1. 查找替换
        if rules.get('find_replace', {}).get('enabled', False):
            find_text = rules['find_replace'].get('find', '')
            replace_text = rules['find_replace'].get('replace', '')
            
            if rules['find_replace'].get('use_regex', False):
                # 正则表达式替换
                try:
                    new_name = re.sub(find_text, replace_text, new_name)
                except:
                    pass
            else:
                # 普通文本替换
                if rules['find_replace'].get('case_sensitive', True):
                    new_name = new_name.replace(find_text, replace_text)
                else:
                    # 不区分大小写
                    pattern = re.compile(re.escape(find_text), re.IGNORECASE)
                    new_name = pattern.sub(replace_text, new_name)
                    
        # 2. 添加前缀
        if rules.get('prefix', {}).get('enabled', False):
            prefix = rules['prefix'].get('text', '')
            new_name = prefix + new_name
            
        # 3. 添加后缀
        if rules.get('suffix', {}).get('enabled', False):
            suffix = rules['suffix'].get('text', '')
            new_name = new_name + suffix
            
        # 4. 插入文本
        if rules.get('insert', {}).get('enabled', False):
            text = rules['insert'].get('text', '')
            position = rules['insert'].get('position', 0)
            if 0 <= position <= len(new_name):
                new_name = new_name[:position] + text + new_name[position:]
                
        # 5. 删除字符
        if rules.get('remove', {}).get('enabled', False):
            start = rules['remove'].get('start', 0)
            count = rules['remove'].get('count', 0)
            if 0 <= start < len(new_name) and count > 0:
                new_name = new_name[:start] + new_name[start + count:]
                
        # 6. 序号
        if rules.get('sequence', {}).get('enabled', False):
            seq_format = rules['sequence'].get('format', '{num}')
            start_num = rules['sequence'].get('start', 1)
            step = rules['sequence'].get('step', 1)
            padding = rules['sequence'].get('padding', 0)
            
            num = start_num + (index * step)
            if padding > 0:
                num_str = str(num).zfill(padding)
            else:
                num_str = str(num)
                
            # 替换占位符
            seq_text = seq_format.replace('{num}', num_str)
            
            # 确定序号位置
            position = rules['sequence'].get('position', 'suffix')
            if position == 'prefix':
                new_name = seq_text + new_name
            elif position == 'suffix':
                new_name = new_name + seq_text
            elif position == 'replace':
                new_name = seq_text
                
        # 7. 日期时间
        if rules.get('datetime', {}).get('enabled', False):
            dt_format = rules['datetime'].get('format', '%Y%m%d')
            dt_type = rules['datetime'].get('type', 'modified')  # modified/created/current
            
            if dt_type == 'modified':
                dt = datetime.fromtimestamp(os.path.getmtime(file_path))
            elif dt_type == 'created':
                dt = get_file_creation_time(file_path)
            else:  # current
                dt = datetime.now()
                
            dt_text = dt.strftime(dt_format)
            
            position = rules['datetime'].get('position', 'suffix')
            if position == 'prefix':
                new_name = dt_text + new_name
            elif position == 'suffix':
                new_name = new_name + dt_text
            elif position == 'replace':
                new_name = dt_text
                
        # 8. 大小写转换
        if rules.get('case', {}).get('enabled', False):
            case_type = rules['case'].get('type', 'lower')
            if case_type == 'lower':
                new_name = new_name.lower()
            elif case_type == 'upper':
                new_name = new_name.upper()
            elif case_type == 'title':
                new_name = new_name.title()
            elif case_type == 'sentence':
                new_name = new_name[0].upper() + new_name[1:].lower() if new_name else ''
                
        # 9. 清理文件名
        if rules.get('clean', {}).get('enabled', False):
            # 移除特殊字符
            if rules['clean'].get('remove_special', False):
                new_name = re.sub(r'[^\w\s\-_.]', '', new_name)
                
            # 替换空格
            if rules['clean'].get('replace_spaces', False):
                space_char = rules['clean'].get('space_replacement', '_')
                new_name = new_name.replace(' ', space_char)
                
            # 移除多余空格
            if rules['clean'].get('trim_spaces', False):
                new_name = ' '.join(new_name.split())
                
        return new_name
        
    def execute_rename(self, preview_results, handle_conflicts='skip', progress_callback=None, message_callback=None):
        """
        执行重命名
        preview_results: 预览结果
        handle_conflicts: 冲突处理方式 'skip'|'auto_rename'|'overwrite'
        """
        self.renamed_files = []
        self.errors = []

        result = {
            'success': 0,
            'failed': 0,
            'skipped': 0
        }
        
        operations = self._build_operation_plan(
            preview_results,
            handle_conflicts,
            result,
            message_callback
        )

        if not operations:
            if progress_callback:
                progress_callback(100)
            return result

        backups = []
        staged = []
        finalized = []

        try:
            overwrite_targets = {}
            for operation in operations:
                target_key = self._path_key(operation['new'])
                if operation.get('overwrite_external'):
                    overwrite_targets[target_key] = operation['new']

            for target_path in overwrite_targets.values():
                backup_path = self._create_temp_path(target_path, 'backup')
                os.rename(target_path, backup_path)
                backups.append({
                    'path': target_path,
                    'backup': backup_path
                })

            for index, operation in enumerate(operations):
                temp_path = self._create_temp_path(operation['original'], 'staged')
                os.rename(operation['original'], temp_path)
                operation['temp'] = temp_path
                staged.append(operation)
                if progress_callback:
                    progress = int((index + 1) / (len(operations) * 2) * 100)
                    progress_callback(progress)

            for index, operation in enumerate(operations):
                os.rename(operation['temp'], operation['new'])
                finalized.append(operation)
                self.renamed_files.append({
                    'from': operation['original'],
                    'to': operation['new']
                })
                result['success'] += 1

                if message_callback:
                    message_callback(
                        f"重命名成功: {os.path.basename(operation['original'])} → {os.path.basename(operation['new'])}"
                    )

                if progress_callback:
                    progress = int((len(operations) + index + 1) / (len(operations) * 2) * 100)
                    progress_callback(progress)

            for backup in backups:
                if os.path.exists(backup['backup']):
                    os.remove(backup['backup'])
        except Exception as e:
            self._rollback_transaction(finalized, staged, backups)
            self.renamed_files.clear()
            result['failed'] += len(operations)
            self.errors.append(f"批量重命名事务失败: {str(e)}")
            if message_callback:
                message_callback(f"批量重命名失败，已回滚: {str(e)}")

        return result

    def _path_key(self, path):
        """用于比较路径是否相同的标准键。"""
        return os.path.normcase(os.path.abspath(path))

    def _create_temp_path(self, path, prefix):
        """在同目录下创建唯一的临时占位路径。"""
        directory = os.path.dirname(path)
        filename = os.path.basename(path)
        return os.path.join(directory, f".filetools_{prefix}_{uuid.uuid4().hex}_{filename}")

    def _build_operation_plan(self, preview_results, handle_conflicts, result, message_callback):
        """根据冲突策略生成实际执行计划。"""
        operations = []
        valid_items = [
            item for item in preview_results
            if 'error' not in item and item['original'] != item['new']
        ]
        original_keys = {self._path_key(item['original']) for item in valid_items}
        target_counts = Counter(self._path_key(item['new']) for item in valid_items)
        reserved_targets = set()

        for item in preview_results:
            if 'error' in item:
                result['failed'] += 1
                continue

            original = item['original']
            new = item['new']
            if original == new:
                result['skipped'] += 1
                continue

            new_key = self._path_key(new)
            duplicate_target = target_counts[new_key] > 1
            external_conflict = os.path.exists(new) and new_key not in original_keys

            if duplicate_target and handle_conflicts != 'auto_rename':
                result['failed'] += 1
                if message_callback:
                    message_callback(f"目标名称重复，无法安全重命名: {os.path.basename(original)}")
                continue

            if (duplicate_target or external_conflict) and handle_conflicts == 'skip':
                result['skipped'] += 1
                if message_callback:
                    message_callback(f"跳过（目标冲突）: {os.path.basename(original)}")
                continue

            overwrite_external = False
            if duplicate_target or external_conflict:
                if handle_conflicts == 'auto_rename':
                    new = self._get_unique_path(
                        new,
                        reserved_keys=reserved_targets,
                        protected_keys=original_keys
                    )
                    new_key = self._path_key(new)
                elif external_conflict and handle_conflicts == 'overwrite':
                    overwrite_external = True

            if new_key in reserved_targets:
                if handle_conflicts == 'auto_rename':
                    new = self._get_unique_path(
                        new,
                        reserved_keys=reserved_targets,
                        protected_keys=original_keys
                    )
                    new_key = self._path_key(new)
                else:
                    result['failed'] += 1
                    if message_callback:
                        message_callback(f"目标名称重复，无法安全重命名: {os.path.basename(original)}")
                    continue

            reserved_targets.add(new_key)
            operations.append({
                'original': original,
                'new': new,
                'overwrite_external': overwrite_external
            })

        return operations

    def _rollback_transaction(self, finalized, staged, backups):
        """尽最大努力回滚重命名事务。"""
        for operation in reversed(finalized):
            try:
                if os.path.exists(operation['new']):
                    os.rename(operation['new'], operation['original'])
            except Exception as error:
                self.errors.append(f"回滚失败 {operation['new']} -> {operation['original']}: {error}")

        finalized_lookup = {id(operation) for operation in finalized}
        for operation in reversed(staged):
            if id(operation) in finalized_lookup:
                continue
            try:
                if os.path.exists(operation.get('temp', '')):
                    os.rename(operation['temp'], operation['original'])
            except Exception as error:
                self.errors.append(f"回滚失败 {operation.get('temp')} -> {operation['original']}: {error}")

        for backup in reversed(backups):
            try:
                if os.path.exists(backup['backup']) and not os.path.exists(backup['path']):
                    os.rename(backup['backup'], backup['path'])
            except Exception as error:
                self.errors.append(f"恢复覆盖备份失败 {backup['backup']} -> {backup['path']}: {error}")

    def _get_unique_path(self, path, reserved_keys=None, protected_keys=None):
        """获取唯一路径"""
        reserved_keys = reserved_keys or set()
        protected_keys = protected_keys or set()
        path_key = self._path_key(path)
        if path_key not in reserved_keys and (not os.path.exists(path) or path_key in protected_keys):
            return path
            
        directory = os.path.dirname(path)
        name, ext = os.path.splitext(os.path.basename(path))
        
        counter = 1
        while True:
            new_name = f"{name}_{counter}{ext}"
            new_path = os.path.join(directory, new_name)
            new_key = self._path_key(new_path)
            if new_key not in reserved_keys and (not os.path.exists(new_path) or new_key in protected_keys):
                return new_path
            counter += 1
            
    def undo_rename(self):
        """撤销重命名"""
        undone = 0
        failed = 0
        
        # 反向遍历，按相反顺序撤销
        for item in reversed(self.renamed_files):
            try:
                os.rename(item['to'], item['from'])
                undone += 1
            except:
                failed += 1
                
        self.renamed_files.clear()
        return undone, failed
        
    def stop_renaming(self):
        """停止重命名"""
        self.stop_flag = True 