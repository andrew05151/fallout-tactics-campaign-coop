@echo off
rem Fallout Tactics Co-op command-line installer (the graphical one is "Fallout Tactics Co-op Setup.exe").  Run from the extracted ZIP root:
rem   packaging\alpha02\WindowsInstall.cmd "ORIGINAL_GAME_FOLDER" "NEW_GAME_FOLDER"
rem With two folders it installs a fresh copy and then verifies it.  Without any it asks for both.
rem The original game folder is only read.  An existing NEW_GAME_FOLDER is refused.
rem Each folder is passed as "FOLDER\." so that a folder typed with a closing backslash cannot swallow the next switch.
setlocal
rem The Python runtime shipped in the package is used; an installed Python (py -3) only if it is absent.
set FOT_PYTHON="%~dp0..\..\coop-runtime\python\python.exe"
if not exist %FOT_PYTHON% set "FOT_PYTHON=py -3"
%FOT_PYTHON% -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>nul
if errorlevel 1 goto no_python
if "%~1"=="" goto interactive
if "%~2"=="" goto usage
if not "%~3"=="" goto usage
%FOT_PYTHON% -B -X utf8 "%~dp0alpha02_install.py" install --source "%~1\." --target "%~2\."
if errorlevel 1 goto failed
%FOT_PYTHON% -B -X utf8 "%~dp0alpha02_install.py" verify --target "%~2\."
if errorlevel 1 goto failed
echo Installed and verified.
exit /b 0
:interactive
%FOT_PYTHON% -B -X utf8 "%~dp0alpha02_install.py" install
if errorlevel 1 goto failed
echo Installed.  To verify the folder you entered: coop-runtime\python\python.exe -B packaging\alpha02\alpha02_install.py verify --target "NEW_GAME_FOLDER"
pause
exit /b 0
:usage
echo Usage: packaging\alpha02\WindowsInstall.cmd "ORIGINAL_GAME_FOLDER" "NEW_GAME_FOLDER"
echo Put each folder in double quotes.  No files were changed.
pause
exit /b 2
:failed
echo The installer reported a problem; read the message above.
pause
exit /b 1
:no_python
echo Python was not found: extract the whole ZIP so that coop-runtime\python is present.  No files were changed.
pause
exit /b 1
