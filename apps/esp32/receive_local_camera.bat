@echo off
setlocal
set "PORT=COM10"
if not "%~1"=="" set "PORT=%~1"
set "PYTHON=%USERPROFILE%\.platformio\penv\Scripts\python.exe"
if not exist "%PYTHON%" (
    echo PlatformIO Python was not found: %PYTHON%
    pause
    exit /b 1
)
"%PYTHON%" "%~dp0tools\receive_local_camera.py" --port "%PORT%"
if errorlevel 1 echo Receiver failed. Check the output and close any other program using %PORT%.
pause
