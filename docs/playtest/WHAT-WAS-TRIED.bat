@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Toon Anvil - what was tried
cd /d "%~dp0..\.."
if not exist "tools\tried.py" goto missing_tool

set "PY="
call :try ".venv\Scripts\python.exe"
call :try py -3
call :try "%LocalAppData%\Programs\Python\Launcher\py.exe" -3
call :try python
for %%v in (314 313 312 311 310 39) do call :try "%LocalAppData%\Programs\Python\Python%%v\python.exe"
if not defined PY goto missing

%PY% tools\tried.py %*
set "ENDED=%errorlevel%"
echo.
if not defined TOON_QUIET pause
exit /b %ENDED%

:missing
echo.
echo   Python was not found. Start Toon Anvil once with "1-INSTALL-Toon-Anvil".
echo.
goto failed

:missing_tool
echo.
echo   tools\tried.py is not here. This works in a clone of the repository only.
echo.

:failed
if not defined TOON_QUIET pause
exit /b 1

:try
if defined PY exit /b 0
%* -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>nul
if not errorlevel 1 set PY=%*
exit /b 0
