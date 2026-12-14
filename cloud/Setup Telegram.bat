@echo off
title Mo Green - switch on Telegram alerts
powershell -NoProfile -ExecutionPolicy Bypass -Command "$f = Join-Path $env:TEMP 'mg-setup-telegram.ps1'; Invoke-WebRequest 'https://raw.githubusercontent.com/mohragaay-lab/mogreen/main/cloud/setup-telegram.ps1' -OutFile $f -UseBasicParsing; & $f"
