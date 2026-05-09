# -*- coding: utf-8 -*-
"""
空文件夹清理核心模块
"""
import os
import shutil
from pathlib import Path


SAFETY_LEVELS = {
    "empty": {
        "label": "完全空",
        "summary": "文件夹内没有任何内容，或已经没有需要说明的残留项。",
        "sort_order": 0,
    },
    "high": {
        "label": "高安全",
        "summary": "多为缓存、缩略图或调试转储，通常删除后只会被重新生成。",
        "sort_order": 1,
    },
    "medium": {
        "label": "中安全",
        "summary": "多为侧车文件、显示设置或诊断文件，删除后一般不影响原始内容，但会损失附加信息。",
        "sort_order": 2,
    },
    "caution": {
        "label": "谨慎",
        "summary": "多为配置、工程占位或媒体结构元数据，不建议默认忽略。",
        "sort_order": 3,
    },
    "unknown": {
        "label": "低置信度",
        "summary": "用途未完全确认，不建议默认忽略，除非你明确知道来源。",
        "sort_order": 4,
    },
}

STRATEGY_PRESETS = {
    "conservative": {
        "label": "保守",
        "description": "只默认勾选高安全项。",
        "levels": {"high"},
    },
    "balanced": {
        "label": "中等",
        "description": "默认勾选高安全与中安全项，兼顾清理效率与稳妥性。",
        "levels": {"high", "medium"},
    },
    "aggressive": {
        "label": "激进",
        "description": "额外包含谨慎项，但仍不会默认勾选低置信度类型。",
        "levels": {"high", "medium", "caution"},
    },
}

CLEANUP_RULES = (
    {
        "id": "thumbs.db",
        "label": "thumbs.db",
        "match_type": "name",
        "pattern": "thumbs.db",
        "item_type": "file",
        "category": "缩略图缓存",
        "safety": "high",
        "purpose": "Windows 资源管理器生成的缩略图缓存文件。",
        "impact": "删除后缩略图会自动重建，首次浏览可能稍慢。",
    },
    {
        "id": "desktop.ini",
        "label": "desktop.ini",
        "match_type": "name",
        "pattern": "desktop.ini",
        "item_type": "file",
        "category": "系统元数据",
        "safety": "high",
        "purpose": "Windows 文件夹显示设置与图标配置。",
        "impact": "删除后会丢失该文件夹的个性化显示设置，系统会按默认方式重新生成。",
    },
    {
        "id": ".ds_store",
        "label": ".DS_Store",
        "match_type": "name",
        "pattern": ".ds_store",
        "item_type": "file",
        "category": "系统元数据",
        "safety": "high",
        "purpose": "macOS Finder 保存的目录显示状态文件。",
        "impact": "删除后 Finder 视图设置会重置，通常会自动重新生成。",
    },
    {
        "id": ".localized",
        "label": ".localized",
        "match_type": "name",
        "pattern": ".localized",
        "item_type": "file",
        "category": "系统元数据",
        "safety": "high",
        "purpose": "macOS 用于目录本地化显示的标记文件。",
        "impact": "删除后通常只影响显示名称本地化，不影响实际内容。",
    },
    {
        "id": ".spotlight-v100",
        "label": ".Spotlight-V100",
        "match_type": "name",
        "pattern": ".spotlight-v100",
        "item_type": "dir",
        "category": "系统元数据",
        "safety": "high",
        "purpose": "macOS 在磁盘上创建的 Spotlight 索引目录。",
        "impact": "删除后系统可能重新建立索引，短时间内搜索性能可能受影响。",
    },
    {
        "id": ".trashes",
        "label": ".Trashes",
        "match_type": "name",
        "pattern": ".trashes",
        "item_type": "dir",
        "category": "系统元数据",
        "safety": "high",
        "purpose": "macOS 外部磁盘常见的回收站目录。",
        "impact": "删除后通常只会清掉该磁盘上的回收站占位目录，系统可再次创建。",
    },
    {
        "id": ".fseventsd",
        "label": ".fseventsd",
        "match_type": "name",
        "pattern": ".fseventsd",
        "item_type": "dir",
        "category": "系统元数据",
        "safety": "high",
        "purpose": "macOS 文件系统事件跟踪目录。",
        "impact": "删除后系统会重新生成，短时间内事件记录会丢失。",
    },
    {
        "id": ".temporaryitems",
        "label": ".TemporaryItems",
        "match_type": "name",
        "pattern": ".temporaryitems",
        "item_type": "dir",
        "category": "临时缓存",
        "safety": "high",
        "purpose": "macOS 临时文件目录。",
        "impact": "删除后只会清掉临时占位内容，系统需要时会重建。",
    },
    {
        "id": ".trash-1000",
        "label": ".Trash-1000",
        "match_type": "name",
        "pattern": ".trash-1000",
        "item_type": "dir",
        "category": "系统元数据",
        "safety": "high",
        "purpose": "Linux 常见的用户回收站目录。",
        "impact": "删除后只影响该回收站目录，系统或桌面环境可重新创建。",
    },
    {
        "id": ".cache",
        "label": ".cache",
        "match_type": "name",
        "pattern": ".cache",
        "item_type": "both",
        "category": "临时缓存",
        "safety": "high",
        "purpose": "应用程序缓存目录或缓存标记文件。",
        "impact": "删除后缓存会重新生成，首次访问相关内容可能稍慢。",
    },
    {
        "id": ".tmp",
        "label": "*.tmp",
        "match_type": "extension",
        "pattern": ".tmp",
        "item_type": "file",
        "category": "临时缓存",
        "safety": "high",
        "purpose": "通用临时文件。",
        "impact": "删除后通常不会影响正式数据，但若正被某程序使用，相关操作可能失败。",
    },
    {
        "id": ".temp",
        "label": "*.temp",
        "match_type": "extension",
        "pattern": ".temp",
        "item_type": "file",
        "category": "临时缓存",
        "safety": "high",
        "purpose": "通用临时文件或中间产物。",
        "impact": "删除后通常不会影响正式数据，但正在运行的程序可能需要重新生成。",
    },
    {
        "id": ".thumbnail",
        "label": "*.thumbnail",
        "match_type": "extension",
        "pattern": ".thumbnail",
        "item_type": "file",
        "category": "缩略图缓存",
        "safety": "high",
        "purpose": "常见于 Android 或图库软件生成的缩略图缓存文件。",
        "impact": "删除后缩略图会重新生成，首次浏览媒体时可能稍慢。",
    },
    {
        "id": ".hprof",
        "label": "*.hprof",
        "match_type": "extension",
        "pattern": ".hprof",
        "item_type": "file",
        "category": "调试转储",
        "safety": "high",
        "purpose": "Java/Android 生成的堆转储文件，用于分析内存问题。",
        "impact": "删除后不会影响程序运行，但会失去内存泄漏排查材料。",
    },
    {
        "id": ".download",
        "label": "*.download",
        "match_type": "extension",
        "pattern": ".download",
        "item_type": "file",
        "category": "下载临时文件",
        "safety": "high",
        "purpose": "浏览器或下载器生成的未完成下载占位文件。",
        "impact": "删除后不会影响已完成文件，但未完成下载的进度或临时内容会丢失。",
    },
    {
        "id": ".crdownload",
        "label": "*.crdownload",
        "match_type": "extension",
        "pattern": ".crdownload",
        "item_type": "file",
        "category": "下载临时文件",
        "safety": "high",
        "purpose": "Chrome / Chromium 常见的未完成下载临时文件。",
        "impact": "删除后通常只会丢失未完成下载的缓存内容，需要时可重新下载。",
    },
    {
        "id": ".downloading",
        "label": "*.downloading",
        "match_type": "extension",
        "pattern": ".downloading",
        "item_type": "file",
        "category": "下载临时文件",
        "safety": "high",
        "purpose": "部分浏览器、同步器或下载工具使用的进行中下载临时文件。",
        "impact": "删除后不会影响已完成文件，但进行中的下载任务可能需要重新开始。",
    },
    {
        "id": ".dtapart",
        "label": "*.dtapart",
        "match_type": "extension",
        "pattern": ".dtapart",
        "item_type": "file",
        "category": "下载临时文件",
        "safety": "high",
        "purpose": "下载工具常见的分段下载临时文件或断点续传数据。",
        "impact": "删除后原正式文件不受影响，但相关下载的续传数据会丢失。",
    },
    {
        "id": ".log",
        "label": "*.log",
        "match_type": "extension",
        "pattern": ".log",
        "item_type": "file",
        "category": "日志与诊断",
        "safety": "medium",
        "purpose": "程序运行日志或调试输出。",
        "impact": "删除后不会影响原始数据，但会失去排错线索；若程序正在写入，可能会重新生成。",
    },
    {
        "id": ".directory",
        "label": ".directory",
        "match_type": "name",
        "pattern": ".directory",
        "item_type": "file",
        "category": "系统元数据",
        "safety": "medium",
        "purpose": "Linux/KDE 用于记录目录显示设置的文件。",
        "impact": "删除后通常只会重置显示偏好，不影响实际内容。",
    },
    {
        "id": ".volumeicon.icns",
        "label": ".VolumeIcon.icns",
        "match_type": "name",
        "pattern": ".volumeicon.icns",
        "item_type": "file",
        "category": "系统元数据",
        "safety": "medium",
        "purpose": "macOS 卷图标文件。",
        "impact": "删除后自定义磁盘图标会丢失，系统会恢复默认图标。",
    },
    {
        "id": ".aae",
        "label": "*.aae",
        "match_type": "extension",
        "pattern": ".aae",
        "item_type": "file",
        "category": "Apple 侧车文件",
        "safety": "medium",
        "purpose": "Apple Photos 保存图片/视频编辑记录的侧车文件。",
        "impact": "删除后原始媒体仍在，但通过 Photos 做过的无损编辑信息会丢失。",
    },
    {
        "id": ".lnk",
        "label": "*.lnk",
        "match_type": "extension",
        "pattern": ".lnk",
        "item_type": "file",
        "category": "快捷方式与引用",
        "safety": "medium",
        "purpose": "Windows 快捷方式文件，指向文件、文件夹、磁盘或程序。",
        "impact": "删除后不会影响原始目标内容，但会失去跳转入口；可疑来源的快捷方式还可能具有安全风险。",
    },
    {
        "id": ".url",
        "label": "*.url",
        "match_type": "extension",
        "pattern": ".url",
        "item_type": "file",
        "category": "快捷方式与引用",
        "safety": "medium",
        "purpose": "Windows Internet Shortcut 文件，保存网页地址并用于快速打开网站。",
        "impact": "删除后不会影响网站本身，但会失去该网页快捷入口。",
    },
    {
        "id": "folder.jpg",
        "label": "folder.jpg",
        "match_type": "name",
        "pattern": "folder.jpg",
        "item_type": "file",
        "category": "封面与展示",
        "safety": "caution",
        "purpose": "常见于音乐或相册目录的封面图。",
        "impact": "删除后不会影响媒体本体，但会失去封面显示或目录缩略图效果。",
    },
    {
        "id": "albumart.jpg",
        "label": "albumart.jpg",
        "match_type": "name",
        "pattern": "albumart.jpg",
        "item_type": "file",
        "category": "封面与展示",
        "safety": "caution",
        "purpose": "专辑封面图文件。",
        "impact": "删除后封面展示会消失，但音视频本体通常仍可播放。",
    },
    {
        "id": ".gitignore",
        "label": ".gitignore",
        "match_type": "name",
        "pattern": ".gitignore",
        "item_type": "file",
        "category": "版本控制",
        "safety": "caution",
        "purpose": "Git 忽略规则文件。",
        "impact": "删除后会影响版本控制忽略规则，可能导致项目状态变化。",
    },
    {
        "id": ".gitkeep",
        "label": ".gitkeep",
        "match_type": "name",
        "pattern": ".gitkeep",
        "item_type": "file",
        "category": "版本控制",
        "safety": "caution",
        "purpose": "用于保留空目录的占位文件。",
        "impact": "删除后可能让目录不再被版本控制保留。",
    },
    {
        "id": ".git",
        "label": ".git",
        "match_type": "name",
        "pattern": ".git",
        "item_type": "dir",
        "category": "版本控制",
        "safety": "caution",
        "purpose": "Git 仓库元数据目录。",
        "impact": "删除后仓库历史与配置会损坏或丢失，不建议忽略。",
    },
    {
        "id": ".svn",
        "label": ".svn",
        "match_type": "name",
        "pattern": ".svn",
        "item_type": "dir",
        "category": "版本控制",
        "safety": "caution",
        "purpose": "Subversion 仓库元数据目录。",
        "impact": "删除后会影响工作副本管理。",
    },
    {
        "id": ".hg",
        "label": ".hg",
        "match_type": "name",
        "pattern": ".hg",
        "item_type": "dir",
        "category": "版本控制",
        "safety": "caution",
        "purpose": "Mercurial 仓库元数据目录。",
        "impact": "删除后会损坏仓库状态。",
    },
    {
        "id": ".bzr",
        "label": ".bzr",
        "match_type": "name",
        "pattern": ".bzr",
        "item_type": "dir",
        "category": "版本控制",
        "safety": "caution",
        "purpose": "Bazaar 仓库元数据目录。",
        "impact": "删除后会损坏仓库状态。",
    },
    {
        "id": ".vscode",
        "label": ".vscode",
        "match_type": "name",
        "pattern": ".vscode",
        "item_type": "dir",
        "category": "工程配置",
        "safety": "caution",
        "purpose": "VS Code 工作区配置目录。",
        "impact": "删除后会丢失项目级编辑器配置与调试设置。",
    },
    {
        "id": ".idea",
        "label": ".idea",
        "match_type": "name",
        "pattern": ".idea",
        "item_type": "dir",
        "category": "工程配置",
        "safety": "caution",
        "purpose": "JetBrains IDE 项目配置目录。",
        "impact": "删除后会丢失项目级 IDE 配置。",
    },
    {
        "id": ".vs",
        "label": ".vs",
        "match_type": "name",
        "pattern": ".vs",
        "item_type": "dir",
        "category": "工程配置",
        "safety": "caution",
        "purpose": "Visual Studio 项目元数据目录。",
        "impact": "删除后会重置部分 IDE 缓存与用户设置。",
    },
    {
        "id": ".project",
        "label": ".project",
        "match_type": "name",
        "pattern": ".project",
        "item_type": "file",
        "category": "工程配置",
        "safety": "caution",
        "purpose": "Eclipse 项目描述文件。",
        "impact": "删除后 IDE 可能无法识别该项目。",
    },
    {
        "id": ".classpath",
        "label": ".classpath",
        "match_type": "name",
        "pattern": ".classpath",
        "item_type": "file",
        "category": "工程配置",
        "safety": "caution",
        "purpose": "Eclipse Java 项目类路径配置。",
        "impact": "删除后项目依赖路径配置会丢失。",
    },
    {
        "id": ".settings",
        "label": ".settings",
        "match_type": "name",
        "pattern": ".settings",
        "item_type": "dir",
        "category": "工程配置",
        "safety": "caution",
        "purpose": "Eclipse 项目设置目录。",
        "impact": "删除后项目设置会重置。",
    },
    {
        "id": ".metadata",
        "label": ".metadata",
        "match_type": "name",
        "pattern": ".metadata",
        "item_type": "dir",
        "category": "工程配置",
        "safety": "caution",
        "purpose": "Eclipse 工作区元数据目录。",
        "impact": "删除后会影响工作区状态与配置。",
    },
    {
        "id": ".nbproject",
        "label": ".nbproject",
        "match_type": "name",
        "pattern": ".nbproject",
        "item_type": "dir",
        "category": "工程配置",
        "safety": "caution",
        "purpose": "NetBeans 项目配置目录。",
        "impact": "删除后项目配置会丢失。",
    },
    {
        "id": ".plist",
        "label": "*.plist",
        "match_type": "extension",
        "pattern": ".plist",
        "item_type": "file",
        "category": "Apple 配置",
        "safety": "caution",
        "purpose": "macOS/iOS 常见的属性列表配置文件。",
        "impact": "删除后应用偏好、配置或设备描述信息可能重置或丢失。",
    },
    {
        "id": ".cfg",
        "label": "*.cfg",
        "match_type": "extension",
        "pattern": ".cfg",
        "item_type": "file",
        "category": "配置与安装描述",
        "safety": "caution",
        "purpose": "应用程序或工具常见的配置文件，通常保存可读文本设置。",
        "impact": "删除后程序可能恢复默认设置，严重时会导致特定功能失效或无法按预期运行。",
    },
    {
        "id": ".ini",
        "label": "*.ini",
        "match_type": "extension",
        "pattern": ".ini",
        "item_type": "file",
        "category": "配置与安装描述",
        "safety": "caution",
        "purpose": "Windows 及各类应用常见的初始化配置文件。",
        "impact": "删除后软件或组件的自定义设置可能丢失，一些程序会回退到默认配置。",
    },
    {
        "id": ".inf",
        "label": "*.inf",
        "match_type": "extension",
        "pattern": ".inf",
        "item_type": "file",
        "category": "配置与安装描述",
        "safety": "caution",
        "purpose": "Windows 驱动或安装流程常见的信息描述文件。",
        "impact": "删除后驱动安装、设备识别或某些部署流程可能受影响。",
    },
    {
        "id": ".prop",
        "label": "*.prop",
        "match_type": "extension",
        "pattern": ".prop",
        "item_type": "file",
        "category": "配置与安装描述",
        "safety": "caution",
        "purpose": "常见于 Java/Android 或其他软件的属性配置文件。",
        "impact": "删除后相关程序的属性设置可能丢失，行为可能发生变化。",
    },
    {
        "id": ".cpi",
        "label": "*.cpi",
        "match_type": "extension",
        "pattern": ".cpi",
        "item_type": "file",
        "category": "AVCHD 元数据",
        "safety": "caution",
        "purpose": "AVCHD 摄像机的片段信息文件，记录录制时间、格式与剪辑元数据。",
        "impact": "删除后原始视频流通常仍在，但回放、导入或剪辑识别可能受影响。",
    },
    {
        "id": ".bdm",
        "label": "*.bdm",
        "match_type": "extension",
        "pattern": ".bdm",
        "item_type": "file",
        "category": "AVCHD/蓝光元数据",
        "safety": "caution",
        "purpose": "AVCHD/蓝光结构中的信息文件。",
        "impact": "删除后媒体结构完整性可能受影响，播放器或剪辑软件可能无法正确识别。",
    },
    {
        "id": ".mpl",
        "label": "*.mpl",
        "match_type": "extension",
        "pattern": ".mpl",
        "item_type": "file",
        "category": "AVCHD 播放列表",
        "safety": "caution",
        "purpose": "AVCHD/蓝光播放列表文件，用于定义片段顺序和播放关系。",
        "impact": "删除后原始流文件可能仍在，但播放列表和导入顺序会丢失。",
    },
    {
        "id": ".cue",
        "label": "*.cue",
        "match_type": "extension",
        "pattern": ".cue",
        "item_type": "file",
        "category": "光盘与播放清单",
        "safety": "caution",
        "purpose": "Cue sheet 描述文件，用于记录 CD/DVD 轨道布局并引用实际音频或镜像数据。",
        "impact": "删除后原始音频或镜像文件通常仍在，但分轨、标题或刻录布局信息会丢失。",
    },
    {
        "id": ".ccd",
        "label": "*.ccd",
        "match_type": "extension",
        "pattern": ".ccd",
        "item_type": "file",
        "category": "光盘与播放清单",
        "safety": "caution",
        "purpose": "CloneCD 控制描述文件，用于描述镜像布局，常与 `.img`、`.sub` 配套出现。",
        "impact": "删除后镜像数据本体通常还在，但刻录或还原时可能失去布局与控制信息。",
    },
    {
        "id": ".m3u8",
        "label": "*.m3u8",
        "match_type": "extension",
        "pattern": ".m3u8",
        "item_type": "file",
        "category": "光盘与播放清单",
        "safety": "caution",
        "purpose": "UTF-8 播放列表或 HLS 流媒体清单文件，用于组织媒体分片或播放顺序。",
        "impact": "删除后原始分片或媒体文件可能仍在，但播放入口、顺序或流媒体定位会丢失。",
    },
    {
        "id": ".htaccess",
        "label": ".htaccess",
        "match_type": "name",
        "pattern": ".htaccess",
        "item_type": "file",
        "category": "网站配置",
        "safety": "caution",
        "purpose": "Apache 常见目录级配置文件。",
        "impact": "删除后站点重写、权限或缓存策略可能失效。",
    },
    {
        "id": ".htpasswd",
        "label": ".htpasswd",
        "match_type": "name",
        "pattern": ".htpasswd",
        "item_type": "file",
        "category": "网站配置",
        "safety": "caution",
        "purpose": "Apache 常见密码文件。",
        "impact": "删除后目录访问控制可能失效。",
    },
    {
        "id": "web.config",
        "label": "web.config",
        "match_type": "name",
        "pattern": "web.config",
        "item_type": "file",
        "category": "网站配置",
        "safety": "caution",
        "purpose": "IIS / ASP.NET 常见站点配置文件。",
        "impact": "删除后站点配置、重写规则或权限控制可能失效。",
    },
    {
        "id": ".sr0",
        "label": "*.sr0",
        "match_type": "extension",
        "pattern": ".sr0",
        "item_type": "file",
        "category": "诊断文件",
        "safety": "unknown",
        "purpose": "常见于 SecuROM 生成的诊断分析文件，多用于技术支持。",
        "impact": "通常不影响原始程序数据，但用途较专门，删除前建议确认是否还需要提交给支持方。",
    },
    {
        "id": ".sub",
        "label": "*.sub",
        "match_type": "extension",
        "pattern": ".sub",
        "item_type": "file",
        "category": "低置信度类型",
        "safety": "unknown",
        "purpose": "该扩展名常见于字幕文件，也可能作为光盘镜像的子通道描述，具体用途依来源而异。",
        "impact": "删除前应确认来源；可能导致字幕丢失，或影响镜像还原与刻录完整性。",
    },
    {
        "id": ".records",
        "label": "*.records",
        "match_type": "extension",
        "pattern": ".records",
        "item_type": "file",
        "category": "低置信度类型",
        "safety": "unknown",
        "purpose": "在不同应用中可表示记录集、导出清单或程序状态文件，缺乏统一规范。",
        "impact": "用途不稳定，删除前建议先确认来源，避免丢失程序记录、索引或导出结果。",
    },
    {
        "id": ".mp4_128x96",
        "label": "*.mp4_128x96",
        "match_type": "extension",
        "pattern": ".mp4_128x96",
        "item_type": "file",
        "category": "低置信度类型",
        "safety": "unknown",
        "purpose": "常见于部分设备同步、转码或分享流程生成的低分辨率派生视频命名扩展。",
        "impact": "删除后通常不会影响原始高分辨率素材，但可能丢失用于预览、同步或兼容播放的派生版本。",
    },
    {
        "id": ".ctg",
        "label": "*.ctg",
        "match_type": "extension",
        "pattern": ".ctg",
        "item_type": "file",
        "category": "低置信度类型",
        "safety": "unknown",
        "purpose": "该扩展名在不同软件中的含义差异较大，当前项目未找到足够稳定的用途依据。",
        "impact": "用途不明时不建议默认忽略，避免误删目录中的真实业务文件。",
    },
)

RULES_BY_ID = {rule["id"]: rule for rule in CLEANUP_RULES}
RULES_BY_PRESET = {
    preset_id: {
        rule["id"]
        for rule in CLEANUP_RULES
        if rule["safety"] in preset["levels"]
    }
    for preset_id, preset in STRATEGY_PRESETS.items()
}


class EmptyFolderCleaner:
    """空文件夹清理器"""

    SAFETY_LEVELS = SAFETY_LEVELS
    STRATEGY_PRESETS = STRATEGY_PRESETS
    CLEANUP_RULES = CLEANUP_RULES
    SYSTEM_FILES = set(RULES_BY_ID.keys())
    DEFAULT_STRATEGY = "balanced"
    DEFAULT_MAX_REPEAT_ROUNDS = 10

    def __init__(self):
        self.deleted_folders = []
        self.moved_folders = []
        self.errors = []
        self.stop_flag = False

    def get_cleanup_rules(self):
        """获取带排序信息的清理规则。"""
        return [
            {**rule, "safety_meta": self.SAFETY_LEVELS[rule["safety"]]}
            for rule in sorted(
                self.CLEANUP_RULES,
                key=lambda rule: (
                    self.SAFETY_LEVELS[rule["safety"]]["sort_order"],
                    rule["category"],
                    rule["label"].lower(),
                ),
            )
        ]

    def get_strategy_rule_ids(self, strategy):
        """获取某个策略默认选中的规则 ID。"""
        return set(RULES_BY_PRESET.get(strategy, RULES_BY_PRESET[self.DEFAULT_STRATEGY]))

    def get_strategy_presets(self):
        """获取可选策略预设。"""
        return self.STRATEGY_PRESETS

    def get_system_files_list(self):
        """兼容旧接口：返回全部规则 ID。"""
        return [rule["id"] for rule in self.get_cleanup_rules()]

    def build_rule_tooltip(self, rule_id):
        """为规则生成 tooltip。"""
        rule = RULES_BY_ID[rule_id]
        safety_meta = self.SAFETY_LEVELS[rule["safety"]]
        default_presets = [
            preset["label"]
            for preset_id, preset in self.STRATEGY_PRESETS.items()
            if rule_id in RULES_BY_PRESET[preset_id]
        ]
        default_text = "、".join(default_presets) if default_presets else "默认不勾选"
        return "\n".join(
            [
                f"用途：{rule['purpose']}",
                f"安全性：{safety_meta['label']}。{safety_meta['summary']}",
                f"后果：{rule['impact']}",
                f"默认策略：{default_text}",
            ]
        )

    def build_folder_tooltip(self, folder_info):
        """为扫描结果树生成 tooltip。"""
        lines = [
            f"完整路径：{folder_info['path']}",
            f"相对路径：{folder_info.get('relative_path', folder_info['name'])}",
        ]

        if folder_info["type"] == "empty":
            safety_meta = self.SAFETY_LEVELS[folder_info.get("safety_level", "empty")]
            lines.append(f"判定类型：空文件夹")
            lines.append(f"安全分组：{safety_meta['label']}")
            if folder_info.get("ignored_matches"):
                lines.append("判定依据：以下内容已按当前规则被忽略：")
                for match in folder_info["ignored_matches"]:
                    lines.append(
                        f"- {match['item_name']} -> {match['rule_label']}（{match['safety_label']}）"
                    )
            else:
                lines.append("判定依据：该目录当前完全为空。")
        elif folder_info["type"] == "partial":
            safety_meta = self.SAFETY_LEVELS[folder_info.get("safety_level", "medium")]
            lines.append("判定类型：非空文件夹（仅清理命中的文件）")
            lines.append(f"安全分组：{safety_meta['label']}")
            lines.append(f"目录总大小：{folder_info['size']} 字节")
            lines.append(f"可清理大小：{folder_info.get('matched_file_size', 0)} 字节")
            lines.append(f"将清理的文件数：{folder_info.get('matched_file_count', 0)}")
            if folder_info.get("ignored_matches"):
                lines.append("将被清理的命中文件：")
                for match in folder_info["ignored_matches"][:8]:
                    lines.append(
                        f"- {match['item_name']} -> {match['rule_label']}（{match['safety_label']}）"
                    )
        else:
            lines.append("判定类型：小文件夹（建议人工确认后再移动）")
            lines.append(f"当前大小：{folder_info['size']} 字节")
            lines.append(f"包含项目数：{folder_info.get('item_count', len(folder_info.get('items', [])))}")
            if folder_info.get("ignored_matches"):
                lines.append("其中以下项目若按当前规则忽略，会降低人工确认成本：")
                for match in folder_info["ignored_matches"][:6]:
                    lines.append(
                        f"- {match['item_name']} -> {match['rule_label']}（{match['safety_label']}）"
                    )

        return "\n".join(lines)

    def scan_empty_folders(self, root_path, options, progress_callback=None, message_callback=None):
        """
        扫描空文件夹
        options: {
            'ignore_system_files': bool,
            'system_files': list,
            'size_threshold': int,
            'move_small_folders': bool,
            'pending_folder': str,
            'source_root': str,
        }
        """
        self.stop_flag = False
        self.errors = []
        result = {
            'empty_folders': [],
            'small_folders': [],
            'partial_folders': [],
            'total_scanned': 0,
            'total_size_saved': 0,
        }

        try:
            all_folders = []
            for root, dirs, files in os.walk(root_path, topdown=False):
                if self.stop_flag:
                    break
                for dir_name in dirs:
                    all_folders.append(os.path.join(root, dir_name))

            result['total_scanned'] = len(all_folders)

            if message_callback:
                message_callback(f"找到 {len(all_folders)} 个文件夹，开始分析...")

            for i, folder_path in enumerate(all_folders):
                if self.stop_flag:
                    break

                if progress_callback and all_folders:
                    progress = int((i + 1) / len(all_folders) * 100)
                    progress_callback(progress)

                folder_info = self._analyze_folder(folder_path, options)
                if not folder_info:
                    continue

                if folder_info['type'] == 'empty':
                    result['empty_folders'].append(folder_info)
                    result['total_size_saved'] += folder_info['size']
                elif folder_info['type'] == 'partial':
                    result['partial_folders'].append(folder_info)
                elif folder_info['type'] == 'small':
                    result['small_folders'].append(folder_info)

            result['empty_folders'].sort(
                key=lambda folder: (
                    folder.get('safety_sort_key', self.SAFETY_LEVELS['empty']['sort_order']),
                    folder.get('relative_path', folder['name']).lower(),
                )
            )
            result['small_folders'].sort(
                key=lambda folder: folder.get('relative_path', folder['name']).lower()
            )
            result['partial_folders'].sort(
                key=lambda folder: (
                    folder.get('safety_sort_key', self.SAFETY_LEVELS['medium']['sort_order']),
                    folder.get('relative_path', folder['name']).lower(),
                )
            )

            if message_callback:
                message_callback(f"扫描完成，找到 {len(result['empty_folders'])} 个空文件夹")

        except Exception as error:
            if message_callback:
                message_callback(f"扫描出错: {str(error)}")

        return result

    def _match_cleanup_rule(self, item_name, item_path, options=None):
        """按文件名或扩展名匹配清理规则。"""
        options = options or {}
        ignore_extension_case = options.get('ignore_extension_case', True)
        item_lower = item_name.lower()
        item_ext = os.path.splitext(item_name)[1]
        item_ext_lower = item_ext.lower()
        is_dir = os.path.isdir(item_path)

        for rule in self.CLEANUP_RULES:
            item_type = rule["item_type"]
            if item_type == "file" and is_dir:
                continue
            if item_type == "dir" and not is_dir:
                continue

            if rule["match_type"] == "name" and item_lower == rule["pattern"]:
                return rule
            if rule["match_type"] == "extension" and not is_dir:
                if ignore_extension_case and item_ext_lower == rule["pattern"]:
                    return rule
                if not ignore_extension_case and item_ext == rule["pattern"]:
                    return rule

        return None

    def _build_match_info(self, item_name, item_path, rule):
        """构建命中规则的说明信息。"""
        safety_meta = self.SAFETY_LEVELS[rule["safety"]]
        return {
            "item_name": item_name,
            "item_path": item_path,
            "is_dir": os.path.isdir(item_path),
            "rule_id": rule["id"],
            "rule_label": rule["label"],
            "category": rule["category"],
            "safety_level": rule["safety"],
            "safety_label": safety_meta["label"],
            "purpose": rule["purpose"],
            "impact": rule["impact"],
            "size": 0 if os.path.isdir(item_path) else os.path.getsize(item_path),
        }

    def _get_folder_safety_level(self, ignored_matches):
        """根据被忽略内容推导空文件夹的安全等级。"""
        if not ignored_matches:
            return "empty"
        return max(
            (match["safety_level"] for match in ignored_matches),
            key=lambda level: self.SAFETY_LEVELS[level]["sort_order"],
        )

    def _summarize_ignored_matches(self, ignored_matches):
        """生成忽略项摘要。"""
        if not ignored_matches:
            return "完全空"

        grouped = {}
        for match in ignored_matches:
            grouped.setdefault(match["rule_label"], 0)
            grouped[match["rule_label"]] += 1

        parts = []
        for label, count in sorted(grouped.items()):
            parts.append(f"{label} x {count}" if count > 1 else label)
        return "、".join(parts)

    def _filter_cleanable_file_matches(self, ignored_matches):
        """只保留可直接清理的命中文件。"""
        return [match for match in ignored_matches if not match.get("is_dir")]

    def _analyze_folder(self, folder_path, options):
        """分析文件夹。"""
        try:
            source_root = options.get('source_root', '')
            items = sorted(os.listdir(folder_path))
            ignored_matches = []

            if options.get('ignore_system_files', False):
                selected_rule_ids = {
                    rule_id.lower() for rule_id in options.get('system_files', self.SYSTEM_FILES)
                }
                filtered_items = []
                for item in items:
                    item_path = os.path.join(folder_path, item)
                    rule = self._match_cleanup_rule(item, item_path, options)
                    if not rule or rule["id"].lower() not in selected_rule_ids:
                        filtered_items.append(item)
                        continue
                    ignored_matches.append(self._build_match_info(item, item_path, rule))
            else:
                filtered_items = items

            folder_size = self._get_folder_size(folder_path)
            relative_path = self._get_relative_folder_path(folder_path, source_root)

            if not filtered_items:
                safety_level = self._get_folder_safety_level(ignored_matches)
                return {
                    'path': folder_path,
                    'name': os.path.basename(folder_path),
                    'type': 'empty',
                    'size': folder_size,
                    'items': items,
                    'filtered_items': filtered_items,
                    'ignored_matches': ignored_matches,
                    'ignored_summary': self._summarize_ignored_matches(ignored_matches),
                    'relative_path': relative_path,
                    'safety_level': safety_level,
                    'safety_label': self.SAFETY_LEVELS[safety_level]['label'],
                    'safety_sort_key': self.SAFETY_LEVELS[safety_level]['sort_order'],
                }

            clean_matching_files = options.get('clean_matching_files_in_nonempty', False)
            cleanable_file_matches = self._filter_cleanable_file_matches(ignored_matches)
            if clean_matching_files and filtered_items and cleanable_file_matches:
                safety_level = self._get_folder_safety_level(cleanable_file_matches)
                matched_size = sum(match.get('size', 0) for match in cleanable_file_matches)
                return {
                    'path': folder_path,
                    'name': os.path.basename(folder_path),
                    'type': 'partial',
                    'size': folder_size,
                    'items': items,
                    'filtered_items': filtered_items,
                    'ignored_matches': cleanable_file_matches,
                    'ignored_summary': self._summarize_ignored_matches(cleanable_file_matches),
                    'relative_path': relative_path,
                    'safety_level': safety_level,
                    'safety_label': self.SAFETY_LEVELS[safety_level]['label'],
                    'safety_sort_key': self.SAFETY_LEVELS[safety_level]['sort_order'],
                    'matched_file_count': len(cleanable_file_matches),
                    'matched_file_size': matched_size,
                }

            if options.get('move_small_folders', False):
                size_threshold = options.get('size_threshold', 1024 * 1024)
                if folder_size < size_threshold:
                    return {
                        'path': folder_path,
                        'name': os.path.basename(folder_path),
                        'type': 'small',
                        'size': folder_size,
                        'items': items,
                        'filtered_items': filtered_items,
                        'ignored_matches': ignored_matches,
                        'item_count': len(items),
                        'relative_path': relative_path,
                    }

        except Exception as error:
            self.errors.append(f"分析文件夹失败 {folder_path}: {str(error)}")

        return None

    def _get_folder_size(self, folder_path):
        """获取文件夹大小。"""
        total_size = 0
        try:
            for dirpath, dirnames, filenames in os.walk(folder_path):
                for filename in filenames:
                    filepath = os.path.join(dirpath, filename)
                    try:
                        total_size += os.path.getsize(filepath)
                    except OSError:
                        pass
        except OSError:
            pass
        return total_size

    def _get_relative_folder_path(self, folder_path, source_root):
        """获取相对于扫描根目录的路径。"""
        if not source_root:
            return os.path.basename(folder_path)

        try:
            relative_path = os.path.relpath(folder_path, source_root)
            if relative_path.startswith('..'):
                return os.path.basename(folder_path)
            return relative_path
        except ValueError:
            return os.path.basename(folder_path)

    def _path_depth(self, folder_path):
        """计算路径深度，便于先删深层目录。"""
        return len(Path(os.path.normpath(folder_path)).parts)

    def _sort_folder_infos_for_cleanup(self, folder_infos):
        """清理时优先处理更深的路径。"""
        return sorted(
            folder_infos,
            key=lambda folder: (
                -self._path_depth(folder['path']),
                folder.get('relative_path', folder['name']).lower(),
            ),
        )

    def clean_folders(self, empty_folders, small_folders, options, progress_callback=None, message_callback=None, partial_folders=None):
        """执行单轮清理。"""
        partial_folders = list(partial_folders or [])
        result = {
            'deleted': 0,
            'moved': 0,
            'cleaned_files': 0,
            'failed': 0,
            'freed_space': 0,
            'affected_parent_paths': [],
        }

        empty_folders = self._sort_folder_infos_for_cleanup(empty_folders)
        small_folders = self._sort_folder_infos_for_cleanup(small_folders)
        partial_folders = self._sort_folder_infos_for_cleanup(partial_folders)
        total_folders = len(empty_folders) + len(small_folders) + len(partial_folders)
        processed = 0

        for folder_info in empty_folders:
            if self.stop_flag:
                break

            try:
                shutil.rmtree(folder_info['path'])
                self.deleted_folders.append(folder_info['path'])
                result['deleted'] += 1
                result['freed_space'] += folder_info['size']
                result['affected_parent_paths'].append(os.path.dirname(folder_info['path']))
                if message_callback:
                    message_callback(f"已删除: {folder_info['name']}")
            except Exception as error:
                result['failed'] += 1
                self.errors.append(f"删除失败 {folder_info['path']}: {str(error)}")

            processed += 1
            if progress_callback and total_folders:
                progress = int(processed / total_folders * 100)
                progress_callback(progress)

        for folder_info in partial_folders:
            if self.stop_flag:
                break

            cleaned_count = 0
            try:
                for match in folder_info.get('ignored_matches', []):
                    if self.stop_flag:
                        break
                    file_path = match['item_path']
                    if not os.path.isfile(file_path):
                        continue
                    try:
                        os.remove(file_path)
                        cleaned_count += 1
                        result['freed_space'] += match.get('size', 0)
                    except Exception as error:
                        result['failed'] += 1
                        self.errors.append(f"删除匹配文件失败 {file_path}: {str(error)}")

                if cleaned_count:
                    result['cleaned_files'] += cleaned_count
                    result['affected_parent_paths'].append(folder_info['path'])
                    if message_callback:
                        message_callback(f"已清理命中文件: {folder_info['name']}（{cleaned_count} 个）")
            except Exception as error:
                result['failed'] += 1
                self.errors.append(f"清理匹配文件失败 {folder_info['path']}: {str(error)}")

            processed += 1
            if progress_callback and total_folders:
                progress = int(processed / total_folders * 100)
                progress_callback(progress)

        if options.get('move_small_folders', False) and small_folders:
            pending_folder = options.get('pending_folder', '')
            if pending_folder:
                os.makedirs(pending_folder, exist_ok=True)

                for folder_info in small_folders:
                    if self.stop_flag:
                        break

                    try:
                        rel_path = folder_info.get('relative_path')
                        if not rel_path:
                            rel_path = self._get_relative_folder_path(
                                folder_info['path'],
                                options.get('source_root', '')
                            )
                        target_path = os.path.join(pending_folder, rel_path)

                        os.makedirs(os.path.dirname(target_path), exist_ok=True)
                        shutil.move(folder_info['path'], target_path)
                        self.moved_folders.append({
                            'from': folder_info['path'],
                            'to': target_path,
                        })
                        result['moved'] += 1
                        result['affected_parent_paths'].append(os.path.dirname(folder_info['path']))

                        if message_callback:
                            message_callback(f"已移动: {folder_info['name']}")
                    except Exception as error:
                        result['failed'] += 1
                        self.errors.append(f"移动失败 {folder_info['path']}: {str(error)}")

                    processed += 1
                    if progress_callback and total_folders:
                        progress = int(processed / total_folders * 100)
                        progress_callback(progress)

        return result

    def _find_newly_empty_parent_folders(self, candidate_paths, options):
        """从受影响的父目录中找出新变空的目录。"""
        source_root = os.path.normpath(options.get('source_root', ''))
        followup_options = {
            **options,
            'move_small_folders': False,
        }

        unique_candidates = []
        seen = set()
        for path in candidate_paths:
            if not path:
                continue
            normalized = os.path.normpath(path)
            if source_root and normalized == source_root:
                continue
            if normalized in seen or not os.path.isdir(normalized):
                continue
            seen.add(normalized)
            unique_candidates.append(normalized)

        followup = []
        for folder_path in sorted(unique_candidates, key=lambda path: -self._path_depth(path)):
            folder_info = self._analyze_folder(folder_path, followup_options)
            if folder_info and folder_info['type'] == 'empty':
                followup.append(folder_info)

        return self._sort_folder_infos_for_cleanup(followup)

    def clean_until_stable(self, empty_folders, small_folders, options, progress_callback=None, message_callback=None, partial_folders=None):
        """多轮清理，直到没有新的空父目录产生或达到上限。"""
        self.stop_flag = False
        self.deleted_folders = []
        self.moved_folders = []
        self.errors = []
        partial_folders = list(partial_folders or [])

        max_rounds = max(1, int(options.get('max_repeat_rounds', self.DEFAULT_MAX_REPEAT_ROUNDS)))
        auto_repeat = options.get('auto_repeat_cleanup', True)

        aggregate = {
            'deleted': 0,
            'moved': 0,
            'cleaned_files': 0,
            'failed': 0,
            'freed_space': 0,
            'rounds': 0,
            'followup_deleted': 0,
            'stabilized': True,
        }

        current_empty = list(empty_folders)
        current_small = list(small_folders)
        current_partial = list(partial_folders)

        for round_index in range(1, max_rounds + 1):
            if self.stop_flag:
                aggregate['stabilized'] = False
                break
            if not current_empty and not current_small and not current_partial:
                break

            if message_callback:
                if round_index == 1:
                    message_callback("开始执行清理...")
                else:
                    message_callback(f"第 {round_index} 轮：继续清理新变空的父目录...")

            round_result = self.clean_folders(
                current_empty,
                current_small,
                options,
                progress_callback=progress_callback,
                message_callback=message_callback,
                partial_folders=current_partial,
            )

            aggregate['deleted'] += round_result['deleted']
            aggregate['moved'] += round_result['moved']
            aggregate['cleaned_files'] += round_result['cleaned_files']
            aggregate['failed'] += round_result['failed']
            aggregate['freed_space'] += round_result['freed_space']
            aggregate['rounds'] = round_index
            if round_index > 1:
                aggregate['followup_deleted'] += round_result['deleted']

            if not auto_repeat:
                break

            current_small = []
            current_partial = []
            current_empty = self._find_newly_empty_parent_folders(
                round_result.get('affected_parent_paths', []),
                options,
            )
            if not current_empty:
                break

        if auto_repeat and aggregate['rounds'] == max_rounds and current_empty:
            aggregate['stabilized'] = False
            if message_callback:
                message_callback(
                    f"已达到自动多轮清理上限（{max_rounds} 轮），建议重新扫描确认剩余目录。"
                )

        return aggregate

    def stop_cleaning(self):
        """停止清理。"""
        self.stop_flag = True