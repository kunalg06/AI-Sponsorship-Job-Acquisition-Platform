@echo off
rem Double-click launcher: runs start.ps1 without needing to change PowerShell's policy.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1"
if errorlevel 1 pause
