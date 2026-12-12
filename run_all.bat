# Starts all three services in separate windows (customer :3000, ops :3001, backend :8000).
@echo off
setlocal
cd /d "%~dp0"

if not exist "apps\customer\node_modules" call npm install --prefix apps\customer
if not exist "apps\ops\node_modules" call npm install --prefix apps\ops

start "ClaimDesk backend" cmd /k "cd server && python -m uvicorn app.main:app --port 8000"
start "ClaimDesk customer" cmd /k "cd apps\customer && npm run dev"
start "ClaimDesk ops" cmd /k "cd apps\ops && npm run dev"

echo ClaimDesk starting:
echo   Customer app  http://localhost:3000
echo   Ops app       http://localhost:3001
echo   Backend       http://localhost:8000  (docs at /docs)
