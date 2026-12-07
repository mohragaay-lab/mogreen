@echo off
title Installing Mo Green
cd /d "%~dp0"
echo.
echo  ===== Installing Mo Green =====
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo  Python is not installed yet.
  echo  Your browser will open the Python download page.
  echo  Download it, run it, and TICK "Add python.exe to PATH" on the first screen.
  echo  Then double-click "Install Mo Green" again.
  start "" https://www.python.org/downloads/
  pause
  exit /b
)

echo  Step 1 of 3: getting the parts Mo Green needs (a few minutes)...
python -m pip install --upgrade pip --quiet
python -m pip install -r requirements.txt --quiet
if errorlevel 1 (
  echo.
  echo  Something went wrong while downloading. Check your internet and try again.
  echo  If it fails again, send Claude a photo of this window.
  pause
  exit /b
)

echo  Step 2 of 3: adding Mo Green to your Desktop...
for /f "delims=" %%i in ('python -c "import sys,os;print(os.path.join(os.path.dirname(sys.executable),'pythonw.exe'))"') do set PYW=%%i
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Mo Green.lnk'); $s.TargetPath='%PYW%'; $s.Arguments='\"%~dp0run.py\"'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0ui\icon.ico'; $s.Save()"

echo  Step 3 of 3: opening Mo Green...
start "" "%PYW%" "%~dp0run.py"
echo.
echo  Done! Next time, open Mo Green from the icon on your Desktop.
timeout /t 8
