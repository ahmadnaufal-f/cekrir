@echo off
setlocal

rem Change COM10 if your ESP32 uses another port, or pass the port as an argument.
set "PORT=COM10"
if not "%~1"=="" set "PORT=%~1"
set "PLATFORMIO=%USERPROFILE%\.platformio\penv\Scripts\platformio.exe"

if not exist "%PLATFORMIO%" (
    echo PlatformIO was not found: %PLATFORMIO%
    echo Install PlatformIO, then try again.
    pause
    exit /b 1
)

if not exist "%~dp0include\wifi_camera_config.h" (
    echo Wi-Fi settings are missing. Detection and capture will run, but pictures will not be uploaded.
    echo To enable uploads, configure include\wifi_camera_config.h as described in README.md.
)

echo Building and uploading the final camera and sensor firmware to %PORT%...
echo This replaces the firmware currently on the board.
echo Keep the ESP32 connected until the upload finishes.
echo.
"%PLATFORMIO%" run --project-dir "%~dp0." --environment esp32_s3_cam_wifi_camera --target upload --upload-port "%PORT%"
if errorlevel 1 (
    echo.
    echo Build or upload failed. Check the messages above, the USB cable and the COM port.
    echo Close any serial monitor before trying again.
    pause
    exit /b 1
)

echo.
echo Upload complete. Open the serial monitor at 115200 baud to see the logs.
pause
