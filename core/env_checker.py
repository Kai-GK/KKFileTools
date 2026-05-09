# -*- coding: utf-8 -*-
"""
环境检查模块
用于在程序启动时检查依赖库，并提供友好的安装指南
"""
import sys
import importlib.util
import json
import platform
import subprocess
from importlib import metadata

RUNTIME_PACKAGE_DEFINITIONS = [
    {
        "name": "PyQt6",
        "import_name": "PyQt6",
        "install_spec": "PyQt6>=6.0.0",
        "category": "base",
        "required": True,
        "description": "桌面图形界面框架",
    },
    {
        "name": "Pillow",
        "import_name": "PIL",
        "install_spec": "Pillow>=9.0.0",
        "category": "base",
        "required": True,
        "description": "图像读取与处理基础能力",
    },
    {
        "name": "imagehash",
        "import_name": "imagehash",
        "install_spec": "imagehash>=4.3.0",
        "category": "optional",
        "required": False,
        "description": "相似照片的感知哈希能力",
    },
    {
        "name": "rawpy",
        "import_name": "rawpy",
        "install_spec": "rawpy>=0.18.0",
        "category": "optional",
        "required": False,
        "description": "RAW 照片读取与转码",
    },
    {
        "name": "pillow-heif",
        "import_name": "pillow_heif",
        "install_spec": "pillow-heif",
        "category": "optional",
        "required": False,
        "description": "HEIC/HEIF 的完整读取与元数据支持",
    },
    {
        "name": "send2trash",
        "import_name": "send2trash",
        "install_spec": "send2trash",
        "category": "optional",
        "required": False,
        "description": "把文件移到系统回收站/废纸篓",
    },
]

DEVELOPMENT_PACKAGE_DEFINITIONS = [
    {
        "name": "pytest",
        "import_name": "pytest",
        "install_spec": "pytest>=7.0.0",
        "category": "dev",
        "required": False,
        "description": "项目测试运行器",
    },
    {
        "name": "black",
        "import_name": "black",
        "install_spec": "black>=22.0.0",
        "category": "dev",
        "required": False,
        "description": "代码格式化工具",
    },
    {
        "name": "flake8",
        "import_name": "flake8",
        "install_spec": "flake8>=4.0.0",
        "category": "dev",
        "required": False,
        "description": "静态检查工具",
    },
]

REQUIRED_PACKAGES = [
    (package["name"], package["import_name"])
    for package in RUNTIME_PACKAGE_DEFINITIONS
    if package["required"]
]

OPTIONAL_PACKAGES = [
    (package["name"], package["import_name"])
    for package in RUNTIME_PACKAGE_DEFINITIONS
    if not package["required"]
]

def check_package(import_name):
    """检查包是否可导入"""
    return importlib.util.find_spec(import_name) is not None

def get_install_command(packages):
    """获取安装命令"""
    pip_cmd = "pip install"
    
    # 针对国内用户，建议使用镜像源
    mirror = " -i https://pypi.tuna.tsinghua.edu.cn/simple"
    
    pkg_str = " ".join(packages)
    return f"{pip_cmd} {pkg_str}{mirror}"


def get_installable_packages():
    """获取安装器可展示的全部模块定义。"""
    return RUNTIME_PACKAGE_DEFINITIONS + DEVELOPMENT_PACKAGE_DEFINITIONS


def get_install_specs(package_names):
    """根据模块名获取安装参数。"""
    package_map = {
        package["name"]: package["install_spec"]
        for package in get_installable_packages()
    }
    return [package_map[name] for name in package_names if name in package_map]


def get_base_package_names():
    """获取基础运行模块名。"""
    return [
        package["name"]
        for package in RUNTIME_PACKAGE_DEFINITIONS
        if package["category"] == "base"
    ]


def get_runtime_package_names():
    """获取完整运行功能模块名。"""
    return [package["name"] for package in RUNTIME_PACKAGE_DEFINITIONS]


def get_development_package_names():
    """获取开发工具模块名。"""
    return [package["name"] for package in DEVELOPMENT_PACKAGE_DEFINITIONS]


def get_package_install_status(package):
    """获取单个模块的安装状态。"""
    return check_package(package["import_name"])


def normalize_package_name(name):
    """统一包名键，方便比较 pip 输出。"""
    return name.strip().lower().replace("_", "-")


def get_installed_package_version(distribution_name):
    """获取已安装分发包版本。"""
    try:
        return metadata.version(distribution_name)
    except metadata.PackageNotFoundError:
        return None


def get_outdated_packages(timeout_seconds=30):
    """获取可更新模块信息。"""
    command = [
        sys.executable,
        "-m",
        "pip",
        "list",
        "--outdated",
        "--format=json",
        "--disable-pip-version-check",
    ]

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout_seconds,
            check=True,
        )
        payload = json.loads(result.stdout or "[]")
    except Exception as error:
        return {}, str(error)

    outdated_map = {}
    for item in payload:
        package_name = item.get("name", "")
        if not package_name:
            continue
        outdated_map[normalize_package_name(package_name)] = {
            "current_version": item.get("version"),
            "latest_version": item.get("latest_version"),
        }
    return outdated_map, None


def get_package_status_snapshot(include_outdated=True):
    """获取安装状态快照。"""
    outdated_map = {}
    outdated_error = None
    if include_outdated:
        outdated_map, outdated_error = get_outdated_packages()
    snapshot = {}

    for package in get_installable_packages():
        normalized_name = normalize_package_name(package["name"])
        installed_version = get_installed_package_version(package["name"])
        outdated_info = outdated_map.get(normalized_name)

        snapshot[package["name"]] = {
            "installed": installed_version is not None,
            "installed_version": installed_version,
            "outdated": outdated_info is not None,
            "latest_version": outdated_info.get("latest_version") if outdated_info else None,
            "outdated_check_error": outdated_error,
        }

    return snapshot, outdated_error

def check_environment():
    """
    检查环境
    返回: (是否通过, 缺失的必须包列表, 缺失的可选包列表)
    """
    missing_required = []
    missing_optional = []
    
    for pkg_name, import_name in REQUIRED_PACKAGES:
        if not check_package(import_name):
            missing_required.append(pkg_name)
            
    for pkg_name, import_name in OPTIONAL_PACKAGES:
        if not check_package(import_name):
            missing_optional.append(pkg_name)
            
    return len(missing_required) == 0, missing_required, missing_optional

def print_install_guide(missing_required, missing_optional):
    """打印安装指南"""
    print("\n" + "="*60)
    print("  环境检查报告")
    print("="*60)
    
    if missing_required:
        print("\n[!] 错误：缺少核心依赖库，程序无法运行。")
        print(f"    缺失: {', '.join(missing_required)}")
    
    if missing_optional:
        print("\n[i] 提示：缺少部分可选功能库（不影响主程序运行）。")
        print(f"    缺失: {', '.join(missing_optional)}")
        if "rawpy" in missing_optional:
            print("    * rawpy: 用于处理 RAW 格式照片")
        if "imagehash" in missing_optional:
            print("    * imagehash: 用于查找相似图片")
        if "pillow-heif" in missing_optional:
            print("    * pillow-heif: 用于 HEIC/HEIF 的完整读取与元数据支持")
        if "send2trash" in missing_optional:
            print("    * send2trash: 用于把文件移到系统回收站/废纸篓")

    print("\n" + "-"*60)
    print("  如何安装")
    print("-"*60)
    
    all_missing = missing_required + missing_optional
    cmd = get_install_command(all_missing)
    
    print("\n请复制以下命令并在终端中运行：\n")
    print(f"  {cmd}")
    print("\n" + "="*60 + "\n")

    # 如果是 Windows，提示如何打开终端
    if platform.system() == "Windows":
        print("提示：")
        print("1. 按 Win + R 键")
        print("2. 输入 cmd 并回车")
        print("3. 粘贴上述命令并回车")
        print("="*60 + "\n")

if __name__ == "__main__":
    passed, req, opt = check_environment()
    if passed:
        print("环境检查通过！所有核心依赖已安装。")
        if opt:
            print(f"提示：可选库 {opt} 未安装。")
    else:
        print_install_guide(req, opt)
        sys.exit(1)

