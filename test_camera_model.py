# -*- coding: utf-8 -*-
"""
测试相机型号识别
"""
import sys
import os

try:
    import rawpy
    print("rawpy已安装")
except ImportError:
    print("错误：rawpy未安装")
    print("请运行: python -m pip install rawpy")
    sys.exit(1)

from core.photo_converter import get_camera_preset


def inspect_dng_camera_model(file_path):
    """测试DNG文件的相机型号识别"""
    print(f"\n测试文件: {file_path}")
    print("-" * 50)
    
    if not os.path.exists(file_path):
        print("错误：文件不存在")
        return
    
    try:
        with rawpy.imread(file_path) as raw:
            # 获取相机信息
            camera_model = None
            camera_make = None
            
            if hasattr(raw, 'camera_model'):
                camera_model = raw.camera_model
                if isinstance(camera_model, list) and camera_model:
                    camera_model = camera_model[0]
                print(f"相机型号: {camera_model}")
            
            if hasattr(raw, 'camera_make'):
                camera_make = raw.camera_make
                if isinstance(camera_make, list) and camera_make:
                    camera_make = camera_make[0]
                print(f"相机制造商: {camera_make}")
            
            # 获取并显示预设参数
            if camera_model:
                preset = get_camera_preset(camera_model)
                print(f"\n使用的预设参数:")
                print(f"  亮度: {preset.get('bright', 1.0)}")
                print(f"  曝光补偿: {preset.get('exp_shift', 1.0)}")
                print(f"  伽马: {preset.get('gamma', (2.222, 4.5))}")
                print(f"  白平衡: {'相机白平衡' if preset.get('use_camera_wb') else '自动白平衡'}")
                print(f"  降噪: {preset.get('fbdd_noise_reduction', 'Full')}")
            
    except Exception as e:
        print(f"读取失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    if len(sys.argv) > 1:
        file_path = sys.argv[1]
    else:
        # 查找当前目录下的第一个DNG文件
        file_path = None
        for file in os.listdir('.'):
            if file.lower().endswith('.dng'):
                file_path = file
                break
        
        if not file_path:
            print("请提供DNG文件路径作为参数")
            print("用法: python test_camera_model.py <dng文件路径>")
            sys.exit(1)
    
    inspect_dng_camera_model(file_path)