@echo off
rem Check and install the Pico SDK, Arm GCC, picotool, CMake and Ninja
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1"
pause
