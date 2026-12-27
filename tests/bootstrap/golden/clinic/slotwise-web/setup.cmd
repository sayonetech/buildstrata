@echo off
rem Sets up this repo on Windows: installs mise (pinned, checked against its SHA-256, into your user folder), the
rem tools in mise.toml, and the dependencies. Safe to run again. No admin rights. Run it from PowerShell or
rem Command Prompt: .\setup.cmd
setlocal
cd /d "%~dp0"
echo Installing the tools pinned in mise.toml (the first run downloads them; later runs are quick).
call "%~dp0bin\mise.cmd" install || exit /b 1
call "%~dp0bin\mise.cmd" run setup || exit /b 1
