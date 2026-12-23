@echo off
rem Starts the program from its source. The first start makes .venv and installs what requirements.txt lists.
cd /d "%~dp0"
fc /b requirements.txt .venv\ready >nul 2>nul && goto run
for %%v in (3.14 3.13 3.12 3.11) do if not exist .venv\Scripts\python.exe py -%%v -m venv .venv 2>nul
if not exist .venv\Scripts\python.exe goto bad
.venv\Scripts\python -m pip install --disable-pip-version-check -r requirements.txt || goto bad
rem pythonw below has no way to say why it cannot start: so that is tried here, once
.venv\Scripts\python -c "import mongpoe2assist.app" || goto runtime
copy /y requirements.txt .venv\ready >nul
:run
start "" .venv\Scripts\pythonw -m mongpoe2assist %*
exit /b 0
:runtime
echo.
echo The program cannot start on this computer. Mostly the Microsoft Visual C++ Redistributable (x64) is missing: https://aka.ms/vs/17/release/vc_redist.x64.exe
echo Install it and try again. If that does not help, report what stands above: https://github.com/a12mong/mongoverlay/issues
pause
exit /b 1
:bad
echo.
echo Setup failed. It needs an internet connection and Python 3.11 to 3.14, 64-bit: https://www.python.org/downloads/windows/
echo If Python is there, delete the folder .venv and try again.
pause
exit /b 1
