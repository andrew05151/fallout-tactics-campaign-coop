@echo off
setlocal
for %%I in ("%~dp0..\..") do set "FOT_ALPHA02_APP=%%~fI"
rem The Python runtime installed with the game is used; an installed Python (py -3) only if it is absent.
set FOT_PYTHON="%FOT_ALPHA02_APP%\coop-runtime\python\python.exe"
if not exist %FOT_PYTHON% set "FOT_PYTHON=py -3"
%FOT_PYTHON% -B -X utf8 "%~dp0alpha02_launch.py" --app "%FOT_ALPHA02_APP%" --role guest
if errorlevel 1 pause
