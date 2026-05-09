# -*- coding: utf-8 -*-
"""
测试相机预设功能
"""

from core.photo_converter import CAMERA_PRESETS, get_camera_preset

def test_camera_presets():
    """测试相机预设功能"""
    print("相机预设列表：")
    print("-" * 60)
    
    # 按品牌分组显示
    brands = {}
    for preset_name in CAMERA_PRESETS:
        if preset_name not in ["Default"]:
            # 提取品牌
            parts = preset_name.split()
            if parts:
                brand = parts[0]
                if brand not in brands:
                    brands[brand] = []
                brands[brand].append(preset_name)
    
    # 显示各品牌预设
    for brand in sorted(brands.keys()):
        print(f"\n{brand}:")
        for preset in sorted(brands[brand]):
            print(f"  - {preset}")
    
    print("\n" + "-" * 60)
    
    # 测试预设获取
    test_models = [
        "Apple iPhone 15 Pro Max",
        "iPhone 15 Pro Max",  # 不同格式
        "Canon EOS 5D Mark IV",
        "Unknown Camera",
        None
    ]
    
    print("\n测试相机型号匹配：")
    print("-" * 60)
    
    # 先检查Default预设的内容
    print("\nDefault预设内容:")
    default_preset = CAMERA_PRESETS["Default"]
    for k, v in default_preset.items():
        print(f"  {k}: {v}")
    
    for model in test_models:
        preset = get_camera_preset(model)
        # 找到匹配的预设名称
        preset_name = "Default"
        matches = []
        for name, data in CAMERA_PRESETS.items():
            # 使用字典比较而不是对象比较
            if all(preset.get(k) == v for k, v in data.items()):
                matches.append(name)
                if preset_name == "Default":  # 保留第一个匹配
                    preset_name = name
        
        print(f"\n相机型号: {model or 'None'}")
        print(f"匹配预设: {preset_name}")
        if len(matches) > 1:
            print(f"  (多个匹配: {', '.join(matches)})")
        print(f"  - 亮度: {preset.get('bright', 1.0)}")
        print(f"  - 曝光补偿: {preset.get('exp_shift', 1.0)}")
        print(f"  - 伽马: {preset.get('gamma', (2.222, 4.5))}")

if __name__ == "__main__":
    test_camera_presets() 