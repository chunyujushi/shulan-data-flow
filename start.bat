@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -Command "if (!(Test-Path .env) -or !(Select-String -Path .env -Pattern '^ENERGY_PASSWORD=.+')) { Add-Content -Path .env -Encoding ASCII -Value ([Environment]::NewLine+'ENERGY_PASSWORD='+[guid]::NewGuid().ToString('N')) }"
if errorlevel 1 goto failed
docker info >nul 2>&1 || docker desktop start
if errorlevel 1 goto failed
if /i "%~1"=="rebuild" goto rebuild
for %%I in (dataflow-api dataflow-collector dataflow-flink dataflow-energy dataflow-web) do (
  docker image inspect %%I:latest >nul 2>&1 || goto missing
)
echo Using local images. Run rebuild.bat to apply source changes.
goto launch
:missing
echo Building missing images...
docker compose up -d --no-build postgres
if errorlevel 1 goto failed
for %%S in (api collector web) do (
  docker image inspect dataflow-%%S:latest >nul 2>&1 || docker compose build %%S || goto failed
)
docker image inspect dataflow-flink:latest >nul 2>&1 || docker compose build flink-jobmanager || goto failed
docker image inspect dataflow-energy:latest >nul 2>&1 || docker compose build energy || goto failed
goto launch
:rebuild
docker compose build api collector flink-jobmanager web
if errorlevel 1 goto failed
docker compose build energy
if errorlevel 1 goto failed
:launch
docker compose up -d --no-build --wait --wait-timeout 120 postgres kafka
if errorlevel 1 goto failed
docker compose up -d --no-build --no-deps api
if errorlevel 1 goto failed
echo Waiting for API readiness...
powershell.exe -NoProfile -Command "foreach($i in 1..45){try{Invoke-RestMethod http://127.0.0.1:8000/api/v1/datasets -TimeoutSec 4 -ErrorAction Stop | Out-Null; exit 0}catch{Start-Sleep -Seconds 2}};exit 1"
if errorlevel 1 goto failed
docker compose up -d --no-build
if errorlevel 1 goto failed
echo Waiting for Flink SQL...
docker compose exec -T api python -c "from compute import wait_flink; wait_flink()"
if errorlevel 1 goto failed
echo Web: http://127.0.0.1:3000
pause
exit /b 0
:failed
echo Startup failed. Check Docker Desktop and the logs above.
pause
exit /b 1

