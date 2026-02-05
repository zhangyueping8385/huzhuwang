@echo off
setlocal enabledelayedexpansion

if "%PYTHON_BIN%"=="" set PYTHON_BIN=python
set APP_NAME=HuzhuAssistant

echo [1/4] install deps...
%PYTHON_BIN% -m pip install -U pip
%PYTHON_BIN% -m pip install -r requirements_gui.txt

echo [2/4] clean build dirs...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

echo [3/4] build .exe ...
%PYTHON_BIN% -m PyInstaller ^
  --noconfirm ^
  --windowed ^
  --name %APP_NAME% ^
  --add-data "config;config" ^
  run_gui.py

echo [4/4] done: dist\%APP_NAME%\%APP_NAME%.exe
endlocal

