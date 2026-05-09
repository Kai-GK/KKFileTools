@echo off
setlocal
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1

cd /d "%~dp0"
echo ========================================
echo    文件整理工具 - 调试模式
echo ========================================
echo.

REM Prefer the Python Launcher if available
where py >nul 2>&1
if %errorlevel%==0 (
  py -3 main.py
  goto :after_run
)

REM Fallback to python in PATH
where python >nul 2>&1
if %errorlevel%==0 (
  python main.py
  goto :after_run
)

echo [ERROR] 未找到 Python。请安装 Python 并勾选 Add to PATH，或安装 Python Launcher (py)。

:after_run
echo.
echo ----------------------------------------
echo 程序已退出。如有错误信息请查看上方。
echo ----------------------------------------
pause
