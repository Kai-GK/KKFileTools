# -*- coding: utf-8 -*-
"""
Everything 搜索语法工具模块
"""

class EverythingUtils:
    """Everything 搜索工具类"""
    
    # 常用预设场景
    PRESETS = {
        "文件清理": {
            "大文件 (>100MB)": "size:>100mb",
            "超大文件 (>1GB)": "size:>1gb",
            "空文件夹": "folder: empty:",
            "空文件": "file: size:0",
            "重复文件 (同名)": "dupe:",
            "重复文件 (同大小)": "sizedupe:",
        },
        "工作文档": {
            "最近修改 (本周)": "dm:thisweek",
            "最近修改 (今天)": "dm:today",
            "办公文档 (Word/Excel/PPT/PDF)": "ext:doc;docx;xls;xlsx;ppt;pptx;pdf",
            "最近的文档": "ext:doc;docx;xls;xlsx;ppt;pptx;pdf dm:thisweek",
        },
        "媒体娱乐": {
            "所有图片": "pic:",
            "所有视频": "video:",
            "所有音频": "audio:",
            "高清视频 (>1GB)": "video: size:>1gb",
            "2024年拍摄的照片": "pic: dr:2024",
        },
        "开发相关": {
            "Python 源代码": "ext:py",
            "可执行程序": "exe:",
            "压缩包": "zip:",
            "最近修改的代码": "ext:py;js;java;cpp;h;html;css dm:today",
            "排除 .git 目录": "!path:.git",
        }
    }

    # 逻辑关系
    LOGIC_MAP = {
        "并且 (空格)": " ",
        "或者 (|)": " | ",
        "排除 (!)": " !",
    }

    # 筛选类型定义
    TYPES = {
        "文件名": {
            "ops": ["包含", "完全匹配", "开头是", "结尾是", "正则匹配"],
            "prefix": "" 
        },
        "文件类型": {
            "ops": ["是"],
            "values": {
                "文件 (file)": "file:",
                "文件夹 (folder)": "folder:",
                "图片 (pic)": "pic:",
                "音频 (audio)": "audio:",
                "视频 (video)": "video:",
                "文档 (doc)": "doc:",
                "可执行 (exe)": "exe:",
                "压缩包 (zip)": "zip:"
            }
        },
        "扩展名": {
            "ops": ["是 (例如: jpg;png)"],
            "prefix": "ext:"
        },
        "文件大小": {
            "ops": ["大于", "小于", "等于", "介于 (10mb-100mb)"],
            "prefix": "size:"
        },
        "修改时间": {
            "ops": ["是", "之前 (<)", "之后 (>)", "介于"],
            "prefix": "dm:",
            "values": ["today", "yesterday", "thisweek", "lastweek", "thismonth", "lastmonth", "thisyear", "lastyear"]
        },
        "创建时间": {
            "ops": ["是", "之前 (<)", "之后 (>)", "介于"],
            "prefix": "dc:",
            "values": ["today", "yesterday", "thisweek", "lastweek", "thismonth", "lastmonth", "thisyear", "lastyear"]
        },
        "路径": {
            "ops": ["包含", "开头是"],
            "prefix": "path:"
        },
        "文件属性": {
            "ops": ["包含"],
            "prefix": "attrib:",
            "values": ["H (隐藏)", "R (只读)", "S (系统)"]
        },
        "高级": {
            "ops": ["是"],
            "values": {
                "空内容 (empty)": "empty:",
                "重复文件名 (dupe)": "dupe:",
                "重复大小 (sizedupe)": "sizedupe:",
                "只搜文件名 (nopath)": "nopath:"
            }
        }
    }

