@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem 优先直接启动已打包好的免安装桌面版（不依赖 Python）
if exist "release\AI Task Search Tool\AI Task Search Tool.exe" (
  start "" "release\AI Task Search Tool\AI Task Search Tool.exe"
  exit /b 0
)

where python >nul 2>nul
if errorlevel 1 (
  echo 未检测到 Python，请直接使用 release\AI Task Search Tool\AI Task Search Tool.exe（免安装版）。
  pause
  exit /b 1
)
if not exist "vendor\zstandard" (
  echo 首次运行：正在安装可选依赖 zstandard ...
  python agent_task_finder.py --install-deps
)
python -c "import PySide6" >nul 2>nul
if errorlevel 1 (
  echo 正在安装桌面界面依赖 PySide6-Essentials ...
  python -m pip install --disable-pip-version-check -q PySide6-Essentials
)
start "" pythonw agent_task_finder.py --gui
