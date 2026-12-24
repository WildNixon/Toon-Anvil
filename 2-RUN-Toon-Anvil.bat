@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Toon Anvil - close this window to stop
cd /d "%~dp0"
if not exist "run.py" goto zipped

set "PY="
call :try ".venv\Scripts\python.exe"
call :try py -3
call :try "%LocalAppData%\Programs\Python\Launcher\py.exe" -3
call :try python
for %%v in (314 313 312 311 310 39) do call :try "%LocalAppData%\Programs\Python\Python%%v\python.exe"
if not defined PY goto missing

%PY% run.py %*
if errorlevel 1 goto failed
exit /b 0

:missing
echo.
echo   Toon Anvil is not installed yet.
echo   Double-click "1-INSTALL-Toon-Anvil" in this folder first.
echo.
goto failed

:zipped
echo.
echo   This file is still inside the ZIP. Right-click the ZIP file, choose
echo   "Extract All", and start with "1-INSTALL-Toon-Anvil" in the new folder.
echo.

:failed
if not defined TOON_QUIET pause
exit /b 1

:try
if defined PY exit /b 0
%* -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>nul
if not errorlevel 1 set PY=%*
exit /b 0
