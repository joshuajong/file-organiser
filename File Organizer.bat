@echo off
cd /d "%~dp0"
git pull >nul 2>&1
python -m pip install -r requirements.txt -q >nul 2>&1
start "" http://localhost:8501
python -m streamlit run app.py
