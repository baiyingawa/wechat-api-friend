@echo off
chcp 65001 >nul
title 微信API好友
echo.
echo ════════════════════════════════════════════
echo   微信API好友 — WeChat API Friend
echo   微信 iLink Bot ←→ 任意 AI API
echo ════════════════════════════════════════════
echo.
cd /d "%~dp0"
python main.py %*
pause
