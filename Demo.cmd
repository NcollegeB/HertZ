@echo off
setlocal
pushd "%~dp0"
wsl.exe -- make -j4
if errorlevel 1 goto failed
wsl.exe -- make demo
if errorlevel 1 goto failed
echo.
echo Finished rendering demo.wav
popd
pause
exit /b 0
:failed
popd
echo The demo requires Ubuntu under WSL with make, g++, and Open MPI.
pause
exit /b 1
