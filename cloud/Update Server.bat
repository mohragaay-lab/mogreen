@echo off
title Mo Green - update the server
powershell -NoProfile -ExecutionPolicy Bypass -Command "$f = Join-Path $env:TEMP 'mg-update-server.ps1'; Invoke-WebRequest 'https://raw.githubusercontent.com/mohragaay-lab/mogreen/main/cloud/update-server.ps1' -OutFile $f -UseBasicParsing; & $f"
