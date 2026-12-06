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

echo Listening on %PORT% at 115200 baud. Press Ctrl+C to stop.
echo Press the ESP32 reset button if startup messages are missing.
"%PYTHON%" "%~dp0tools\listen_esp_log.py" --port "%PORT%"
if errorlevel 1 (
    echo Could not open the serial monitor. Check the port and close other programs using it.
    pause
    exit /b 1
)
