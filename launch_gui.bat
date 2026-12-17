@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    set "PYTHON=.venv\Scripts\python.exe"
) else (
    set "PYTHON=python"
)
"%PYTHON%" -c "import streamlit; from packaging.version import Version; assert Version('1.66') <= Version(streamlit.__version__) < Version('2')" >nul 2>&1
if errorlevel 1 (
    "%PYTHON%" -m pip install -r requirements-gui.txt
    if errorlevel 1 (
        echo Could not install the GUI dependencies.
        pause
        exit /b 1
    )
)
"%PYTHON%" -m streamlit run streamlit_app.py --server.address 127.0.0.1 --browser.gatherUsageStats false
if errorlevel 1 pause