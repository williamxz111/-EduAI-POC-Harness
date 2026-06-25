@echo off
setlocal
cd /d "%~dp0"
set "PY=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if not exist "%PY%" set "PY=python"
echo Starting EduAI POC Harness on http://localhost:8054
"%PY%" -m streamlit run app.py --server.address localhost --server.port 8054 --browser.gatherUsageStats false
pause
endlocal
