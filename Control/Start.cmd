@echo off
cd /d "%~dp0.."
title SKIDVEIL Studio
python Control\panel.py /control
if errorlevel 1 pause
