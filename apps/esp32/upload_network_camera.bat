@echo off
setlocal
set "PORT=COM10"
if not "%~1"=="" set "PORT=%~1"
set "PLATFORMIO=%USERPROFILE%\.platformio\penv\Scripts\platformio.exe"
if not exist "%PLATFORMIO%" (
    echo PlatformIO was not found: %PLATFORMIO%
    pause
    exit /b 1
)
if not exist "%~dp0include\network_camera_config.h" (
    echo Copy include\network_camera_config.example.h to network_camera_config.h and configure it first.
    pause
    exit /b 1
)
echo Uploading network camera firmware to %PORT%. This replaces the firmware on the board.
"%PLATFORMIO%" run --project-dir "%~dp0." --environment esp32_s3_cam_network --target upload --upload-port "%PORT%"
if errorlevel 1 (
    echo Build or upload failed. Close the serial monitor and check the output.
    pause
    exit /b 1
)
echo Upload complete.
pause
