@echo off
chcp 65001 >nul
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo 未检测到 Python，请先安装 Python 3.9 及以上版本并勾选 "Add to PATH"。
  pause
  exit /b 1
)

echo [1/2] 安装构建依赖 ...
python -m pip install --disable-pip-version-check -q -r requirements-dev.txt
if errorlevel 1 (
  echo 依赖安装失败，请检查网络后重试。
  pause
  exit /b 1
)

echo [2/2] 打包中（约 1 分钟）...
python -m PyInstaller --noconfirm --clean --onedir --windowed --name "AI Task Search Tool" ^
  --icon "%~dp0app.ico" --collect-all zstandard ^
  --exclude-module tkinter ^
  --exclude-module PySide6.QtNetwork ^
  --exclude-module PySide6.QtQml ^
  --exclude-module PySide6.QtQuick ^
  --distpath dist --workpath build --specpath build desktop_entry.py
if errorlevel 1 (
  echo 打包失败。
  pause
  exit /b 1
)

rem 纯 Widgets 界面用不到 20MB 的软件 OpenGL 渲染库，删掉以减小体积
if exist "dist\AI Task Search Tool\_internal\PySide6\opengl32sw.dll" del /f /q "dist\AI Task Search Tool\_internal\PySide6\opengl32sw.dll"

echo.
echo 打包完成: dist\AI Task Search Tool\AI Task Search Tool.exe
echo 整个 "AI Task Search Tool" 文件夹拷到任意 Windows 10/11 x64 电脑即可直接运行。
pause
