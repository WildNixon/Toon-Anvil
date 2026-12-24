@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Toon Anvil - Install
cd /d "%~dp0"

echo.
echo   ============================================================
echo     TOON ANVIL - INSTALL
echo   ============================================================
echo.

rem Opened inside the ZIP, Windows hands over this one file and no other.
if not exist "run.py" goto zipped
if not exist "tools\setup_app.py" goto zipped

call :find
if defined PY goto install

echo   Toon Anvil needs Python, a free program. It is not on this
echo   computer yet, so it is fetched now. This takes a few minutes.
echo.
where winget >nul 2>nul
if errorlevel 1 goto byhand
winget install --id Python.Python.3.13 --exact --source winget --scope user --silent --accept-package-agreements --accept-source-agreements
call :find
if defined PY goto install

:byhand
echo.
echo   Python could not be installed for you. Two steps by hand:
echo.
echo     1. On the page that opens, get the Windows installer (64-bit)
echo        and open it. Tick "Add python.exe to PATH", then press
echo        "Install Now".
echo     2. Double-click this file again.
echo.
if not defined TOON_QUIET start "" "https://www.python.org/downloads/windows/"
goto failed

:zipped
echo   This file is still inside the ZIP.
echo.
echo     1. Close this window.
echo     2. Right-click the ZIP file and choose "Extract All".
echo     3. Open the new folder and double-click this file there.
echo.
goto failed

:install
%PY% "tools\setup_app.py" %*
if errorlevel 1 goto failed
exit /b 0

:failed
if not defined TOON_QUIET pause
exit /b 1

rem The first Python that starts and is new enough. The Store's stand-in for
rem python.exe answers with an error, so it is not taken for one.
:find
set "PY="
call :try py -3
call :try "%LocalAppData%\Programs\Python\Launcher\py.exe" -3
call :try python
for %%v in (314 313 312 311 310 39) do call :try "%LocalAppData%\Programs\Python\Python%%v\python.exe"
for %%v in (314 313 312 311 310 39) do call :try "%ProgramFiles%\Python%%v\python.exe"
exit /b 0

:try
if defined PY exit /b 0
%* -c "import sys, venv; sys.exit(sys.version_info < (3, 9))" >nul 2>nul
if not errorlevel 1 set PY=%*
exit /b 0
