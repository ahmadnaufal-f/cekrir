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
echo Building and uploading local USB camera firmware to %PORT%.
echo This replaces the firmware currently on the board.
echo Close the serial monitor or image receiver before uploading.
"%PLATFORMIO%" run --project-dir "%~dp0." --environment esp32_s3_cam_local --target upload --upload-port "%PORT%"
if errorlevel 1 (
    echo Build or upload failed. Check the output, USB cable and COM port.
    pause
    exit /b 1
)
echo Upload complete. Run receive_local_camera.bat to save pictures.
pause
