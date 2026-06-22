@echo off
echo.
echo   TerraControl Pro v1.0
echo   Control financiero de obra
echo.

where python >nul 2>&1
if %errorlevel% neq 0 (
  echo   ERROR: Python no encontrado.
  echo   Descargalo desde https://python.org
  pause
  exit /b 1
)

if not exist "backend\venv" (
  echo   Instalando dependencias Python...
  python -m venv backend\venv
  backend\venv\Scripts\pip install -q -r backend\requirements.txt
  echo   Dependencias instaladas.
)

echo   Abriendo http://localhost:8000
echo   Presiona Ctrl+C para detener.
echo.
cd backend
..\backend\venv\Scripts\python main.py
pause
