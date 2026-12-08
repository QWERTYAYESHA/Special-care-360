@echo off
rem Windows launcher: runs setup-local.sh with Git Bash (installed with Git for Windows).
cd /d "%~dp0"
set "GITBASH=%ProgramFiles%\Git\bin\bash.exe"
if not exist "%GITBASH%" set "GITBASH=%ProgramFiles(x86)%\Git\bin\bash.exe"
if not exist "%GITBASH%" set "GITBASH=%LOCALAPPDATA%\Programs\Git\bin\bash.exe"
if not exist "%GITBASH%" (
  echo Git Bash was not found. Install Git for Windows from https://git-scm.com and try again.
  pause
  exit /b 1
)
"%GITBASH%" "./setup-local.sh" %*
pause
