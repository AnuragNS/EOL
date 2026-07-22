@echo off
echo Installing dependencies...
pip install -r requirements.txt
echo.
echo Starting EOL WebSocket backend...
python ws_server.py
pause
