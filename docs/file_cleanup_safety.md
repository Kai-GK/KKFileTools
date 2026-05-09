# 空文件夹清理类型安全说明

这份说明文档对应 `空文件夹清理` 模块里的“文件类型安全分级”。

它的目标不是告诉你“所有这类文件都应该删”，而是帮助你判断：

- 这类文件通常是做什么的
- 如果某个目录里只剩这类文件，是否适合把它视为“可清理”
- 删除后最常见的后果是什么

## 安全等级说明

- `高安全`：多为缓存、缩略图或调试转储，删除后通常只会自动重建。
- `中安全`：多为侧车文件、显示设置或诊断文件，删除后一般不影响原始内容，但会损失附加信息。
- `谨慎`：多为配置、工程占位或媒体结构元数据，不建议默认忽略。
- `低置信度`：用途未完全确认，不建议默认忽略，除非你明确知道来源。

## 默认策略

- `保守`：只默认勾选 `高安全`
- `中等`：默认勾选 `高安全 + 中安全`
- `激进`：默认勾选 `高安全 + 中安全 + 谨慎`
- `低置信度` 类型不会在任何预设里默认勾选，只能手动勾选

## 常见类型与删除后果

| 类型/扩展 | 常见来源 | 默认等级 | 删除后果 | 建议 |
| --- | --- | --- | --- | --- |
| `thumbs.db` | Windows 缩略图缓存 | 高安全 | 缩略图会重建，首次浏览可能稍慢 | 可默认忽略 |
| `desktop.ini` | Windows 文件夹显示设置 | 高安全 | 个性化显示设置会重置 | 可默认忽略 |
| `.DS_Store` | macOS Finder 显示设置 | 高安全 | Finder 目录视图设置会重置 | 可默认忽略 |
| `.localized` | macOS 目录本地化标记 | 高安全 | 目录本地化显示可能恢复默认 | 可默认忽略 |
| `.Spotlight-V100` / `.Trashes` / `.fseventsd` / `.TemporaryItems` / `.Trash-1000` | macOS / Linux 系统元数据目录 | 高安全 | 系统可能重新建立索引、回收站或临时目录 | 可默认忽略 |
| `.cache` / `*.tmp` / `*.temp` | 应用缓存、临时文件 | 高安全 | 程序需要时会重新生成 | 可默认忽略 |
| `*.thumbnail` | Android / 图库缩略图缓存 | 高安全 | 缩略图会重新生成，首次浏览可能稍慢 | 可默认忽略 |
| `*.hprof` | Java / Android 堆转储 | 高安全 | 不影响程序运行，但会丢失内存分析材料 | 可默认忽略 |
| `*.download` / `*.crdownload` / `*.downloading` / `*.dtapart` | 浏览器、下载器或同步工具的未完成下载文件 | 高安全 | 已完成文件不受影响，但未完成下载的缓存或续传进度会丢失 | 通常可忽略 |
| `*.log` | 运行日志、诊断日志 | 中安全 | 不影响原始内容，但会失去排错线索 | 一般可忽略 |
| `.directory` | Linux / KDE 目录显示设置 | 中安全 | 目录显示偏好会重置 | 一般可忽略 |
| `.VolumeIcon.icns` | macOS 自定义卷图标 | 中安全 | 自定义磁盘图标会丢失 | 一般可忽略 |
| `*.aae` | Apple Photos 编辑侧车 | 中安全 | 原图仍在，但编辑记录会丢失 | 仅在确认不需要编辑历史时忽略 |
| `*.lnk` / `*.url` | Windows 文件/文件夹快捷方式、网页快捷方式 | 中安全 | 不影响目标内容，但会失去跳转入口 | 一般可忽略 |
| `folder.jpg` / `albumart.jpg` | 音乐/相册封面图 | 谨慎 | 封面显示会丢失 | 不建议默认忽略 |
| `.gitignore` / `.gitkeep` | 版本控制占位与规则文件 | 谨慎 | 可能影响仓库忽略规则或空目录保留 | 不建议默认忽略 |
| `.git` / `.svn` / `.hg` / `.bzr` | 版本控制元数据目录 | 谨慎 | 可能直接损坏仓库状态 | 不建议默认忽略 |
| `.vscode` / `.idea` / `.vs` / `.project` / `.classpath` / `.settings` / `.metadata` / `.nbproject` | IDE / 工程配置 | 谨慎 | 项目配置与工作区状态可能丢失 | 不建议默认忽略 |
| `*.plist` | macOS / iOS 配置文件 | 谨慎 | 应用偏好、设备描述或配置可能重置 | 不建议默认忽略 |
| `*.cfg` / `*.ini` / `*.inf` / `*.prop` | 应用配置、安装描述、属性文件 | 谨慎 | 程序可能恢复默认设置，安装、驱动或部分功能可能异常 | 不建议默认忽略 |
| `*.cpi` | AVCHD 片段信息文件 | 谨慎 | 原始视频流通常仍在，但导入、回放或剪辑识别可能受影响 | 不建议默认忽略 |
| `*.bdm` | AVCHD / 蓝光结构信息文件 | 谨慎 | 播放或剪辑软件可能无法正确识别媒体结构 | 不建议默认忽略 |
| `*.mpl` | AVCHD / 蓝光播放列表 | 谨慎 | 播放列表、顺序或关联信息可能丢失 | 不建议默认忽略 |
| `*.cue` / `*.ccd` / `*.m3u8` | Cue sheet、CloneCD 描述文件、流媒体/播放清单 | 谨慎 | 原始音频、镜像或媒体分片可能仍在，但布局、播放顺序或入口信息会丢失 | 不建议默认忽略 |
| `.htaccess` / `.htpasswd` / `web.config` | 网站配置文件 | 谨慎 | 站点权限、重写或配置可能失效 | 不建议默认忽略 |
| `*.sub` | 字幕文件或 CloneCD 子通道描述 | 低置信度 | 可能丢失字幕，或影响镜像刻录/还原完整性 | 默认不勾选，建议手动确认 |
| `*.records` | 记录集、导出清单或程序状态文件 | 低置信度 | 用途差异较大，可能丢失程序记录或索引 | 默认不勾选，建议手动确认 |
| `*.mp4_128x96` | 部分设备同步/转码流程生成的低分辨率派生视频 | 低置信度 | 可能只会丢失派生预览版，也可能删除你仍需要的兼容版本 | 默认不勾选，建议手动确认 |
| `*.sr0` | SecuROM 诊断文件 | 低置信度 | 多数情况下像是支持用诊断材料，但来源较专门 | 默认不勾选，建议手动确认 |
| `*.ctg` | 多软件复用的低置信度扩展 | 低置信度 | 用途不稳定，误判风险高 | 默认不勾选，建议手动确认 |

## 对截图里其他常见类型的建议

以下类型经常出现在统计结果里，但**不应**被当作“空文件夹清理”的默认可删垃圾项：

- `*.zip` / `*.rar`：压缩包，本体数据
- `*.db`：数据库或应用数据
- `*.xml`：配置、清单或数据交换文件
- `*.pdf` / `*.xlsx` / `*.xls` / `*.txt` / `*.html`：文档与业务文件
- `*.apk` / `*.obb`：Android 安装包或资源包
- `*.bin` / `*.dat` / `*.img`：用途跨度很大，不能默认视为垃圾
- `*.prproj` / `*.sav` / `*.lsav`：工程与存档主文件，不应按“空文件夹残留”思路处理

这些类型即使在截图中看起来“数量多、占空间”，也更适合：

- 在 `文件统计` 中先看来源目录
- 手动判断是否为缓存或安装残留
- 确认不需要后再单独删除

## 多轮清理说明

空文件夹清理里新增了“自动继续清理新变空的父文件夹”：

- 第一轮删除或移动选中的目录
- 如果父目录因此变空，会继续做下一轮
- 默认最多执行 `10` 轮，防止无限递归

这个机制主要解决的是：

- 某个目录一开始不空
- 但子目录删完后，它自己变成了新的空目录
- 这种情况单轮扫描无法一次清完

## 外部参考

以下判断结合了项目内现有逻辑与公开资料：

- `plist`：[macReports - What is a plist file?](https://macreports.com/plist-file-what-is-it-what-does-it-do/)
- `AAE`：[PCRisk - What are AAE Files and is It Safe to Delete Them?](https://www.pcrisk.com/blog/mac/12517-what-are-aae-files-and-is-it-safe-to-delete-them)
- `CPI`：[Wiki FileFormat - CPI File Format](https://wiki.fileformat.com/video/cpi/)
- `BDMV / BDM`：[Wiki FileFormat - BDMV File Format](https://wiki.fileformat.com/video/bdmv/)
- `HPROF`：[OpenText - HPROF Files: What are they and are they Safe to Delete?](https://community.opentext.com/portfolio/zenworks-suite/w/tips/46916/knowledge-document-hprof-files---what-are-they-and-are-they-safe-to-delete)
- `.thumbnail`：[Android thumbnail cache discussion](https://android.stackexchange.com/questions/150237/thumbnail-file)
- `MPL`：[AVCHD playlist file overview](https://file-extensions.com/docs/mpl)
- `LNK`：[Microsoft Learn - Shell Links](https://learn.microsoft.com/en-us/windows/win32/shell/links)
- `DOWNLOAD`：[Filext - Opening DOWNLOAD Files](https://filext.com/file-extension/DOWNLOAD)
- `CUE`：[Cue sheet (computing)](https://en.wikipedia.org/wiki/Cue_sheet_(computing))
- `CCD`：[GNU ccd2cue](https://www.gnu.org/software/ccd2cue/README.html)
- `CFG`：[Wiki FileFormat - CFG](https://wiki.fileformat.com/system/cfg/)

对于 `CTG`、`SR0` 这类低置信度类型，文档与界面都会明确提示“默认不勾选”，避免误伤。
