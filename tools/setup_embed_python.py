# -*- coding: utf-8 -*-
"""
准备打包用的嵌入式 Python 环境，输出到 `install/python/`。

参考来源：MaaTOT 项目的 tools/ci/setup_embed_python.py
https://github.com/Coxwtwo/MaaTOT/blob/main/tools/ci/setup_embed_python.py

Windows 使用 python.org 官方的 embeddable zip，macOS 使用 python-build-standalone，
随后使用 get-pip.py 为嵌入式 Python 安装 pip。
"""

import os
import platform
import shutil
import stat
import subprocess
import sys
import tarfile
import urllib.error
import urllib.request
import zipfile

sys.stdout.reconfigure(encoding="utf-8")

# --- 配置 ---
PYTHON_VERSION_TARGET = "3.12.10"
# 仅 macOS (python-build-standalone) 使用，需要与 PYTHON_VERSION_TARGET 兼容
PYTHON_BUILD_STANDALONE_RELEASE_TAG = "20250409"

DEST_DIR = os.path.join("install", "python")


def download_file(url: str, dest_path: str) -> None:
    print(f"正在下载: {url}")
    print(f"到: {dest_path}")
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    try:
        with urllib.request.urlopen(url) as response, open(dest_path, "wb") as out_file:
            shutil.copyfileobj(response, out_file)
        print("下载完成。")
    except urllib.error.HTTPError as e:
        print(f"HTTP 错误 {e.code}: {e.reason} (URL: {url})")
        raise
    except urllib.error.URLError as e:
        print(f"URL 错误: {e.reason} (URL: {url})")
        raise
    except Exception as e:
        print(f"下载过程中发生意外错误: {e}")
        raise


def extract_zip(zip_path: str, dest_dir: str) -> None:
    print(f"正在解压 ZIP: {zip_path} 到 {dest_dir}")
    with zipfile.ZipFile(zip_path, "r") as zip_ref:
        zip_ref.extractall(dest_dir)
    print("ZIP 解压完成。")


def extract_tar(tar_path: str, dest_dir: str) -> None:
    print(f"正在解压 TAR: {tar_path} 到 {dest_dir}")
    try:
        with tarfile.open(tar_path, "r:*") as tar_ref:
            tar_ref.extractall(path=dest_dir)
        print("TAR 解压完成。")
    except tarfile.ReadError as e:
        print(f"Tarfile 读取错误: {e}。文件可能已损坏或不是有效的 TAR 归档。")
        raise


def get_python_executable_path(base_dir: str, os_type: str):
    """获取已安装 Python 环境中的可执行文件路径"""
    if os_type == "Windows":
        return os.path.join(base_dir, "python.exe")
    elif os_type == "Darwin":
        py3_path = os.path.join(base_dir, "bin", "python3")
        py_path = os.path.join(base_dir, "bin", "python")
        if os.path.exists(py3_path):
            return py3_path
        if os.path.exists(py_path):
            return py_path
    return None


def ensure_pip(python_executable: str, python_install_dir: str) -> bool:
    """安装 pip"""
    if not python_executable or not os.path.exists(python_executable):
        print("错误: Python 可执行文件未找到，无法安装 pip。")
        return False

    get_pip_url = "https://bootstrap.pypa.io/get-pip.py"
    get_pip_script_path = os.path.join(python_install_dir, "get-pip.py")

    print(f"正在下载 get-pip.py 从 {get_pip_url}")
    try:
        download_file(get_pip_url, get_pip_script_path)
    except Exception as e:
        print(f"下载 get-pip.py 失败: {e}")
        return False

    print("正在使用 get-pip.py 安装 pip...")
    try:
        subprocess.run(
            [python_executable, get_pip_script_path, "--no-warn-script-location"],
            check=True,
        )
        print("pip 安装成功。")
        return True
    except (subprocess.CalledProcessError, OSError) as e:
        print(f"pip 安装失败: {e}")
        return False
    finally:
        if os.path.exists(get_pip_script_path):
            os.remove(get_pip_script_path)


def _mark_executable(bin_dir: str) -> None:
    if not os.path.isdir(bin_dir):
        return
    for item_name in os.listdir(bin_dir):
        item_path = os.path.join(bin_dir, item_name)
        if os.path.isfile(item_path) and not os.access(item_path, os.X_OK):
            try:
                current_mode = os.stat(item_path).st_mode
                os.chmod(
                    item_path,
                    current_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH,
                )
            except OSError as e:
                print(f"  为 {item_name} 设置执行权限失败: {e}")


def main() -> int:
    os_type = platform.system()
    os_arch = platform.machine()

    print(f"操作系统: {os_type}, 架构: {os_arch}")
    print(f"目标 Python 版本: {PYTHON_VERSION_TARGET}")
    print(f"目标安装目录: {DEST_DIR}")

    python_exe_check = get_python_executable_path(DEST_DIR, os_type)
    if python_exe_check and os.path.exists(python_exe_check):
        print(f"Python 似乎已存在于 {DEST_DIR} (找到: {python_exe_check})。")
        if ensure_pip(python_exe_check, DEST_DIR):
            print("Python 和 pip 已配置。跳过安装。")
            return 0
        print("Python 存在但 pip 配置失败。请检查。")
        return 1

    if os.path.exists(DEST_DIR):
        print(f"目标目录 {DEST_DIR} 已存在但 Python 未完全配置，将尝试清理并重新安装。")
        try:
            shutil.rmtree(DEST_DIR)
        except OSError as e:
            print(f"清理目录 {DEST_DIR} 失败: {e}。请手动删除后重试。")
            return 1

    os.makedirs(DEST_DIR, exist_ok=True)
    print(f"已创建目录: {DEST_DIR}")

    if os_type == "Windows":
        # 在 Windows ARM64 环境中，platform.machine() 可能错误返回 AMD64
        processor_identifier = os.environ.get("PROCESSOR_IDENTIFIER", "")
        if "ARMv8" in processor_identifier or "ARM64" in processor_identifier:
            print(f"检测到ARM64处理器: {processor_identifier}")
            os_arch = "ARM64"

        arch_mapping = {
            "AMD64": "amd64",
            "x86_64": "amd64",
            "ARM64": "arm64",
            "aarch64": "arm64",
        }
        win_arch_suffix = arch_mapping.get(os_arch, os_arch.lower())
        if win_arch_suffix not in ["amd64", "arm64"]:
            print(f"错误: 不支持的Windows架构: {os_arch} -> {win_arch_suffix}")
            return 1

        print(f"使用Windows架构: {os_arch} -> {win_arch_suffix}")

        download_url = (
            f"https://www.python.org/ftp/python/{PYTHON_VERSION_TARGET}/"
            f"python-{PYTHON_VERSION_TARGET}-embed-{win_arch_suffix}.zip"
        )
        zip_filename = f"python-{PYTHON_VERSION_TARGET}-embed-{win_arch_suffix}.zip"
        zip_filepath = os.path.join(DEST_DIR, zip_filename)

        try:
            download_file(download_url, zip_filepath)
            extract_zip(zip_filepath, DEST_DIR)
        finally:
            if os.path.exists(zip_filepath):
                os.remove(zip_filepath)

        # 修改 ._pth 文件，允许 import site 并将 site-packages 加入 sys.path
        version_nodots = PYTHON_VERSION_TARGET.replace(".", "")[:3]
        pth_file_path = os.path.join(DEST_DIR, f"python{version_nodots}._pth")
        if not os.path.exists(pth_file_path):
            found_pth_files = [
                f
                for f in os.listdir(DEST_DIR)
                if f.startswith("python") and f.endswith("._pth")
            ]
            if not found_pth_files:
                print(f"错误: 未在 {DEST_DIR} 中找到 ._pth 文件。")
                return 1
            pth_file_path = os.path.join(DEST_DIR, found_pth_files[0])

        print(f"正在修改 ._pth 文件: {pth_file_path}")
        with open(pth_file_path, "r+", encoding="utf-8") as f:
            content = f.read()
            content = content.replace("#import site", "import site")
            content = content.replace("# import site", "import site")
            required_paths = [".", "Lib", "Lib\\site-packages", "DLLs"]
            lines = content.splitlines()
            for p_path in required_paths:
                if p_path not in lines:
                    content += f"\n{p_path}"
            f.seek(0)
            f.write(content)
            f.truncate()
        print("._pth 文件修改完成。")

    elif os_type == "Darwin":
        arch_mapping = {"x86_64": "x86_64", "arm64": "aarch64", "aarch64": "aarch64"}
        pbs_arch = arch_mapping.get(os_arch, os_arch)
        if pbs_arch not in ["x86_64", "aarch64"]:
            print(f"错误: 不支持的 macOS 架构: {os_arch} -> {pbs_arch}")
            return 1

        pbs_filename = (
            f"cpython-{PYTHON_VERSION_TARGET}+{PYTHON_BUILD_STANDALONE_RELEASE_TAG}-"
            f"{pbs_arch}-apple-darwin-install_only.tar.gz"
        )
        download_url = (
            "https://github.com/indygreg/python-build-standalone/releases/download/"
            f"{PYTHON_BUILD_STANDALONE_RELEASE_TAG}/{pbs_filename}"
        )
        tar_filepath = os.path.join(DEST_DIR, pbs_filename)
        temp_extract_dir = os.path.join(DEST_DIR, "_temp_extract")
        try:
            download_file(download_url, tar_filepath)
            os.makedirs(temp_extract_dir, exist_ok=True)
            extract_tar(tar_filepath, temp_extract_dir)
            extracted_python_root = os.path.join(temp_extract_dir, "python")
            if not os.path.isdir(extracted_python_root):
                print(f"错误: 解压后未找到预期的 'python' 子目录于 {temp_extract_dir}")
                return 1
            for item_name in os.listdir(extracted_python_root):
                shutil.move(
                    os.path.join(extracted_python_root, item_name),
                    os.path.join(DEST_DIR, item_name),
                )
        finally:
            if os.path.exists(temp_extract_dir):
                shutil.rmtree(temp_extract_dir)
            if os.path.exists(tar_filepath):
                os.remove(tar_filepath)

        _mark_executable(os.path.join(DEST_DIR, "bin"))
    else:
        print(f"错误: 不支持的操作系统: {os_type}")
        return 1

    python_executable_final_path = get_python_executable_path(DEST_DIR, os_type)
    if not python_executable_final_path or not os.path.exists(python_executable_final_path):
        print("错误: Python 可执行文件在安装后未找到。")
        return 1

    print(f"Python 环境已初步设置在: {DEST_DIR}")
    print(f"Python 可执行文件: {python_executable_final_path}")

    if not ensure_pip(python_executable_final_path, DEST_DIR):
        print("嵌入式 Python 环境安装完成，但 pip 配置失败。")
        return 1

    print("嵌入式 Python 环境安装和 pip 配置完成。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
