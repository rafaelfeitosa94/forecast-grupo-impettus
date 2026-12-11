@echo off
cd /d %~dp0
echo Abrindo http://localhost:8060 ...
start "" http://localhost:8060
python -m uvicorn app:app --host 0.0.0.0 --port 8060
