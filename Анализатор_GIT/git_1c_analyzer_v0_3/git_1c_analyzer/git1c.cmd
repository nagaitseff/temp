@echo off
setlocal
python "%~dp0git_1c_analyzer.py" %*
exit /b %errorlevel%
