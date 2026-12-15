@echo off
set "SCRIPT_PATH=%~dp0setup.ps1"
powershell -Command "Start-Process powershell -ArgumentList '-ExecutionPolicy Bypass -NoExit -File ''%SCRIPT_PATH%''' -Verb RunAs"
