@echo off
cd /d "%~dp0.."
title SKIDVEIL Studio
python Control\panel.py /
if errorlevel 1 pause
