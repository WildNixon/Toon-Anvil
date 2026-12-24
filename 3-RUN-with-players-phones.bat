@echo off
rem The same app, and phones on your own wifi can join the table.
rem Windows asks once whether Python may use the network: allow Private networks.
cd /d "%~dp0"
if exist "2-RUN-Toon-Anvil.bat" goto run
echo.
echo   This file is still inside the ZIP. Right-click the ZIP file, choose
echo   "Extract All", and start with "1-INSTALL-Toon-Anvil" in the new folder.
echo.
if not defined TOON_QUIET pause
exit /b 1
:run
call "2-RUN-Toon-Anvil.bat" --lan %*
