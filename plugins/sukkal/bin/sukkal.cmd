@echo off
rem The Sukkal command line for PowerShell and CMD on Windows (bash uses bin/sukkal itself).
rem Finds Python 3.9 or newer (the py launcher, python or python3) and runs bin/sukkal with it.
setlocal
set "SUKKAL_SCRIPT=%~dp0sukkal"
set "SUKKAL_PY="
for %%P in ("py -3" python python3) do if not defined SUKKAL_PY (
  %%~P -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>nul && set "SUKKAL_PY=%%~P"
)
if not defined SUKKAL_PY (
  echo sukkal: needs Python 3.9 or newer; see https://github.com/1Zain/sukkal/blob/main/docs/windows.md 1>&2
  exit /b 127
)
%SUKKAL_PY% "%SUKKAL_SCRIPT%" %*
exit /b %errorlevel%
