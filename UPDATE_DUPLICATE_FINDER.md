# 重复文件排查功能 — 更新文档

## 功能概述

新增"重复文件排查"工具，集成到主窗口按钮网格第三行（替换原"文档整理"占位按钮）。提供两种子模式：

1. **重复文件夹排查**：扫描多个路径下的所有文件，按校验码分组找出重复文件，再按文件夹对聚合统计，展示哪些文件夹之间共享了大量重复文件。
2. **指定文件查找**：给定一个参考文件，在多个搜索路径中查找所有校验码相同的文件。

两种模式共享多路径选择器、校验方式设置和结果交互操作，通过 Radio Button 切换。

## 新增/修改文件清单

| 文件 | 操作 | 说明 |
|------|------|------|
| `core/duplicate_detector.py` | 新增 | 核心扫描逻辑：校验码计算、重复文件分组、单文件查找、文件夹对聚合 |
| `gui/duplicate_finder_ui.py` | 新增 | 完整 GUI：模式切换、多路径选择器、进度条、结果展示 |
| `gui/main_window.py` | 修改 | 导入 `DuplicateFinderUI`，将第三行"文档整理"占位替换为"重复排查"按钮，添加 `open_duplicate_finder()` 方法 |
| `UPDATE_DUPLICATE_FINDER.md` | 新增 | 本文件 |

## 功能详细说明

### 多路径选择器
- 支持逐个添加目录路径
- 每条路径默认勾选"包含子目录"，可单独取消
- 提供"全部包含子目录"/"全部取消子目录"快捷操作
- 支持删除已添加的路径

### 校验方式
- 默认 MD5，下拉框可选：SHA-256、SHA-1、SHA-512、SHA3-256、BLAKE2b、BLAKE3
- 算法映射表复用 `core/photo_video_processor.py` 中的 `PhotoVideoProcessor.HASH_ALGORITHM_MAP`
- BLAKE3 未安装时自动降级为 SHA-256

### 模式一：重复文件夹排查
- 扫描结果以 QTreeWidget 呈现
- 顶层节点为文件夹对（文件夹A / 文件夹B / 共享文件数 / 共享总大小）
- 子节点为具体的重复文件（路径 / 文件名 / 大小 / 校验码前缀）
- 排序支持：按共享文件数降序、按共享总大小降序、按文件夹A名称、按文件夹B名称

### 模式二：指定文件查找
- 需选择一个参考文件
- 扫描结果以 QTreeWidget 呈现（平铺列表）
- 显示列：文件路径 / 文件名 / 大小 / 修改时间
- 排序支持：按文件路径、按文件大小降序、按修改时间降序

### 结果交互
- **单击**：选中行
- **双击**：在文件管理器中打开并定位到该文件（Windows: `explorer /select`，macOS: `open -R`）
- **右键**：弹出菜单，选项为"复制路径"和"在文件管理器中打开"
- 状态栏显示扫描统计信息（总文件数、重复组数、可节省空间等）

## 注意事项

1. **跨平台兼容**
   - 文件定位功能使用 `utils.platform_utils.open_file_location()`，已支持 Windows、macOS、Linux
   - 剪贴板操作使用 `utils.platform_utils.set_file_clipboard()`，支持多平台

2. **BLAKE3 降级**
   - BLAKE3 为可选依赖（见 `requirements-full.txt`）
   - 未安装时选择 BLAKE3 会自动降级为 SHA-256，不影响功能使用

3. **大数据量性能**
   - 校验码计算采用 4 线程并行处理
   - 空文件（0 字节）自动跳过
   - 校验码按 (路径, 大小, 修改时间, 算法) 缓存，重复扫描相同文件不会重复计算
   - 支持停止扫描操作

4. **对已有模块的影响**
   - 仅 import 引用 `photo_video_processor.HASH_ALGORITHM_MAP`，不修改任何已有模块的逻辑
   - `main_window.py` 的改动仅限于添加导入、替换占位按钮和新增方法，不影响现有功能
   - 不涉及任何 `requirements*.txt` 变更

5. **文件夹对聚合逻辑**
   - 文件夹对是双向的：文件夹A和文件夹B按字母序排列，避免重复计数
   - 同一目录内的重复文件也会被识别（文件夹A == 文件夹B 的情况）
   - 共享文件数和共享大小的计算排除了每组中最大的文件（保留最优副本）

## 开发者说明

### 复用的现有代码（只读引用）
- `core/photo_video_processor.py` → `HASH_ALGORITHM_MAP`
- `utils/platform_utils.py` → `open_file_location()`, `set_file_clipboard()`
- `gui/main_window.py` → `create_function_button()`, `open_xxx()` 注册模式
