# TerraControl Pro — Aplicación Web

Control financiero para empresas de movimiento de tierra y fundaciones.

## Requisitos

- **Python 3.10+** — [Descargar](https://www.python.org/downloads/)
- Navegador web moderno (Chrome, Firefox, Edge)

## Cómo iniciar

### Windows
Doble clic en `start.bat`

### Linux / macOS
```bash
chmod +x start.sh
./start.sh
```

### Manual
```bash
cd backend
pip install -r requirements.txt
python main.py
```

Luego abre **http://localhost:8000** en tu navegador.

## Primera vez

Al abrir la app, se te pedirá crear un PIN de 4 dígitos para proteger el acceso.

## Funcionalidades

- **Dashboard** — KPIs financieros con gráfico mensual
- **Proyectos** — CRUD completo con estados y monto de contrato
- **Detalle de proyecto** — 5 tabs: Combustible, Mano de obra, Materiales, Gastos, Cobros
- **Catálogo** — Equipos, Personal y Materiales reutilizables
- **Reportes** — Resumen mensual con función de impresión / PDF
- **Ajustes** — Backup JSON, restaurar backup, cambiar PIN

## Datos

Los datos se guardan en `backend/terracontrol.db` (SQLite). Haz copias de este archivo para respaldar manualmente.
Si migras a PostgreSQL, la base queda fuera del repo y se configura con `DATABASE_URL`.

## Despliegue

El proyecto ya está preparado para correr en producción como contenedor o como proceso web simple.

### Variables de entorno

- `PORT` — puerto HTTP que usará el servidor.
- `DB_PATH` — ruta de la base SQLite. Solo aplica si sigues usando SQLite en local.
- `DATABASE_URL` — cadena de conexión de PostgreSQL. Se usa en despliegue con Postgres.

### Opción recomendada: Docker

```bash
docker build -t terracontrol-pro .
docker run -p 8000:8000 -e DB_PATH=/data/terracontrol.db -v terracontrol-data:/data terracontrol-pro
```

### Opción recomendada para servidor: Docker Compose

```bash
cp .env.example .env
docker compose up -d --build
```

La base de datos local queda guardada en SQLite cuando corres la app fuera de Render. En Render, la persistencia la maneja PostgreSQL.

### Opción plataforma web

Si tu plataforma acepta un `Procfile`, usa el proceso `web` incluido en la raíz del proyecto.

### Opción Render

Render puede desplegar este proyecto con Docker usando el archivo `render.yaml` y crear la base PostgreSQL asociada automáticamente.

Con PostgreSQL en Render ya no necesitas disco persistente para los datos de negocio.

## Tecnologías

- **Backend**: Python + FastAPI + SQLite local / PostgreSQL en Render
- **Frontend**: React + TypeScript + Vite (pre-compilado)
