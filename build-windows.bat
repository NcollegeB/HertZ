@echo off
setlocal EnableExtensions

rem Usage: double-click, or run "build-windows.bat [debug]" from a terminal.
rem Requires Visual Studio 2022 (or its Build Tools) with the "Desktop development with C++"
rem workload, plus CMake 3.22+. Ninja comes with that workload.

set "PROJECT_DIR=%~dp0"
if "%PROJECT_DIR:~-1%"=="\" set "PROJECT_DIR=%PROJECT_DIR:~0,-1%"
set "PRESET=windows-release"
set "CONFIG=Release"
if /i "%~1"=="debug" (
    set "PRESET=windows-debug"
    set "CONFIG=Debug"
)

rem Load the MSVC x64 compiler environment unless it is already loaded.
where cl >nul 2>nul
if errorlevel 1 (
    set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
    if not exist "%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" goto :no_vs
    set "VSDIR="
    for /f "usebackq delims=" %%i in (`"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VSDIR=%%i"
    if not defined VSDIR goto :no_vs
    call "%%VSDIR%%\VC\Auxiliary\Build\vcvars64.bat" >nul
    if errorlevel 1 goto :no_vs
)

where cmake >nul 2>nul || goto :no_cmake
where ninja >nul 2>nul || goto :no_ninja

pushd "%PROJECT_DIR%"
echo Configuring %CONFIG% build...
cmake --preset %PRESET% || goto :failed
echo Building HertZ (this takes a while the first time while JUCE downloads and compiles)...
cmake --build --preset %PRESET% || goto :failed
popd

set "OUT=%PROJECT_DIR%\build\%PRESET%\HertZ_artefacts\%CONFIG%"
echo.
echo Build finished.
echo Standalone app: %OUT%\Standalone\HertZ.exe
echo VST3 plugin:    %OUT%\VST3\HertZ.vst3

rem Create or refresh a HertZ shortcut on the desktop pointing at the app just built.
set "HERTZ_EXE=%OUT%\Standalone\HertZ.exe"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$d=[Environment]::GetFolderPath('Desktop'); $s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'HertZ.lnk')); $s.TargetPath=$env:HERTZ_EXE; $s.WorkingDirectory=Split-Path $env:HERTZ_EXE; $s.IconLocation=$env:HERTZ_EXE+',0'; $s.Save(); Write-Host ('Desktop shortcut: ' + (Join-Path $d 'HertZ.lnk'))"
echo To use the plugin in Ableton or FL Studio, copy HertZ.vst3 into
echo C:\Program Files\Common Files\VST3 and rescan plugins.
goto :done

:no_vs
echo Error: Visual Studio C++ build tools were not found.
echo Install "Build Tools for Visual Studio 2022" with the "Desktop development with C++" workload:
echo   winget install Microsoft.VisualStudio.2022.BuildTools --override "--passive --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
goto :error

:no_cmake
echo Error: CMake was not found. Install it from https://cmake.org/download/ and retry.
goto :error

:no_ninja
echo Error: Ninja was not found. Install it with: winget install Ninja-build.Ninja
goto :error

:failed
popd
echo.
echo Error: the build failed. Scroll up for the first error message.
goto :error

:error
if "%~1"=="" pause
exit /b 1

:done
if "%~1"=="" pause
exit /b 0
