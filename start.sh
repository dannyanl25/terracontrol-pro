#!/bin/bash
set -e
echo ""
echo "  ╔══════════════════════════════════════╗"
echo "  ║      TerraControl Pro v1.0           ║"
echo "  ║   Control financiero de obra         ║"
echo "  ╚══════════════════════════════════════╝"
echo ""

# Check Python
if ! command -v python3 &>/dev/null; then
  echo "  ERROR: Python 3 no encontrado."
  echo "  Descárgalo desde https://python.org"
  exit 1
fi

# Install dependencies if needed
if [ ! -d "backend/venv" ]; then
  echo "  Instalando dependencias Python…"
  python3 -m venv backend/venv
  backend/venv/bin/pip install -q -r backend/requirements.txt
  echo "  Dependencias instaladas."
fi

echo "  Iniciando servidor en http://localhost:8000"
echo "  Presiona Ctrl+C para detener."
echo ""
cd backend
../backend/venv/bin/python main.py
