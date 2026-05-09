# -*- coding: utf-8 -*-
"""
正则表达式生成工具核心逻辑
"""
import re

class RegexBuilder:
    """正则表达式构建器"""
    
    # 常用预设模式
    PRESETS = {
        "Email邮箱": r"[\w\.-]+@[\w\.-]+\.\w+",
        "中国手机号": r"1[3-9]\d{9}",
        "固话(带区号)": r"\(?0\d{2,3}\)?[- ]?\d{7,8}",
        "身份证号(18位)": r"\d{17}[\dXx]",
        "日期(YYYY-MM-DD)": r"\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])",
        "时间(HH:MM:SS)": r"(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d",
        "IPv4地址": r"(?:(?:25[0-5]|2[0-4]\d|[01]?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|[01]?\d?\d)",
        "URL网址": r"https?://[\w\.-]+(?:\.[\w\.-]+)+[/\w\.-]*",
        "中文字符": r"[\u4e00-\u9fa5]+",
        "空白行": r"^\s*$",
        "HTML标签": r"<[^>]+>",
    }
    
    # 字符类型映射
    CHAR_TYPES = {
        "any": ".",           # 任意字符
        "digit": r"\d",       # 数字
        "letter": r"[a-zA-Z]",# 字母
        "word": r"\w",        # 单词字符(含数字下划线)
        "space": r"\s",       # 空白符
        "non_digit": r"\D",   # 非数字
        "chinese": r"[\u4e00-\u9fa5]" # 单个中文字
    }

    @staticmethod
    def build_part(type_key, custom_text="", quantifier="1", min_num=0, max_num=0):
        """
        构建单个正则部分
        
        Args:
            type_key: 类型 (text, digit, any, etc.)
            custom_text: 自定义文本 (当type_key='text'或'exclude'时使用)
            quantifier: 量词类型 (1, 0+, 1+, 0-1, custom)
            min_num: 自定义数量最小值
            max_num: 自定义数量最大值
        """
        part = ""
        
        # 1. 确定基础字符
        if type_key == "text":
            # 转义特殊字符
            part = re.escape(custom_text)
        elif type_key == "set":
            # 自定义字符集 [abc]
            part = f"[{re.escape(custom_text)}]"
        elif type_key == "exclude":
            # 排除字符集 [^abc]
            part = f"[^{re.escape(custom_text)}]"
        elif type_key in RegexBuilder.CHAR_TYPES:
            part = RegexBuilder.CHAR_TYPES[type_key]
        else:
            return ""

        # 2. 应用量词
        if quantifier == "1":
            pass # 默认就是1次
        elif quantifier == "0+":
            part = f"(?:{part})*" if len(part) > 1 and not part.startswith('[') and not part.startswith('\\') else f"{part}*"
        elif quantifier == "1+":
            part = f"(?:{part})+" if len(part) > 1 and not part.startswith('[') and not part.startswith('\\') else f"{part}+"
        elif quantifier == "0-1":
            part = f"(?:{part})?" if len(part) > 1 and not part.startswith('[') and not part.startswith('\\') else f"{part}?"
        elif quantifier == "custom":
            if min_num == max_num:
                suffix = f"{{{min_num}}}"
            elif max_num == 0: # 0代表无限
                suffix = f"{{{min_num},}}"
            else:
                suffix = f"{{{min_num},{max_num}}}"
            
            part = f"(?:{part}){suffix}" if len(part) > 1 and not part.startswith('[') and not part.startswith('\\') else f"{part}{suffix}"
            
        return part

    @staticmethod
    def test_regex(pattern, text, flags=0):
        """测试正则"""
        if not pattern or not text:
            return []
        try:
            return list(re.finditer(pattern, text, flags))
        except re.error:
            return []

