# 750W RIVER GEN3 EOL — How to Run

## Architecture
```
[React UI]  ←──WebSocket ws://localhost:8765──→  [ws_server.py]
                                                        ↕
                                              PCAN / VISA Instruments
```

## Step 1 — Install Python dependencies
```
cd backend
pip install -r requirements.txt
```

## Step 2 — Start the Python WebSocket backend
Double-click `backend/start_backend.bat`  
OR run:
```
cd backend
python ws_server.py
```
You will see:
```
[PASS] WebSocket server ready on ws://localhost:8765
[DATA] Load bank  : ...
[DATA] BPS        : ...
[DATA] Keithley   : ...
[DATA] PS         : ...
```

## Step 3 — Start the React UI
```
npm run dev
```
Open browser: http://localhost:5173

The header badge will show **● LIVE** and gauges show real readings.

## Step 4 — Run tests in order
1. Click **Run** on Impedance Check
2. When prompted "Connect GUN to SOCKET_2" → connect it → click **PASS**
3. Click **Run** on Earth Leakage Test
4. Click **Run** on Serial Check → verify serial number shown → click **PASS**
5. Click **Run** on FAN Check → confirm FAN spinning → click **PASS**
6. Click **Run** on LED Check → confirm LED pattern → click **PASS**
7. Click **Run** on Functionality Check → fully automated, wait for completion

## On PASS
- Result bar turns green
- Sticker prints automatically on TSC printer
- Excel report saved to EOL_Reports folder
- EXPORT button downloads CSV report

## On FAIL
- Result bar turns red
- Click **RECORD FAULT** to log to fault_log.xlsx

## Without instruments (demo/dev mode)
Just run `npm run dev` — the UI uses simulated data automatically.
The backend is not required for UI development.
