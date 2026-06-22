import os, uuid, sqlite3, hashlib, json
from datetime import datetime
from typing import Optional, Any
from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
except ImportError:
    psycopg2 = None
    RealDictCursor = None

BASE_DIR = os.path.dirname(__file__)
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
DB_PATH = os.environ.get("DB_PATH", os.path.join(BASE_DIR, "terracontrol.db"))
STATIC   = os.path.join(BASE_DIR, "..", "static")
USING_POSTGRES = bool(DATABASE_URL)

# ── helpers ────────────────────────────────────────────────────────────────────
def now() -> str:
    return datetime.utcnow().isoformat()

def new_id() -> str:
    return str(uuid.uuid4())

def sha(pin: str) -> str:
    return hashlib.sha256(pin.encode()).hexdigest()

def row(r) -> dict:
    return dict(r) if r else None

def rows(rs) -> list:
    return [dict(r) for r in rs]

def scalar(db, query: str, params: tuple = ()):
    result = db.execute(query, params).fetchone()
    if result is None:
        return None
    if isinstance(result, dict):
        return next(iter(result.values()))
    return result[0]

def translate_query(query: str) -> str:
    if USING_POSTGRES:
        return query.replace("?", "%s")
    return query

class Database:
    def __init__(self, conn, backend: str):
        self.conn = conn
        self.backend = backend

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    def execute(self, query: str, params: tuple = ()): 
        sql = translate_query(query)
        if self.backend == "postgres":
            cursor = self.conn.cursor(cursor_factory=RealDictCursor)
        else:
            cursor = self.conn.cursor()
        cursor.execute(sql, params)
        return cursor

    def commit(self):
        self.conn.commit()

    def close(self):
        self.conn.close()

def connect_db():
    if USING_POSTGRES:
        if psycopg2 is None:
            raise RuntimeError("psycopg2-binary no está instalado")
        conn = psycopg2.connect(DATABASE_URL)
        return Database(conn, "postgres")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return Database(conn, "sqlite")

def create_session(db) -> str:
    token = new_id()
    db.execute("INSERT INTO sessions (token, created_at) VALUES (?, ?)", (token, now()))
    db.commit()
    return token

def get_db():
    conn = connect_db()
    try:
        yield conn
    finally:
        conn.close()

def auth(authorization: str = Header(default=""), db=Depends(get_db)):
    token = authorization.replace("Bearer ", "").strip()
    if not token:
        raise HTTPException(status_code=401, detail="No autorizado")
    r = db.execute("SELECT 1 FROM sessions WHERE token=?", (token,)).fetchone()
    if not r:
        raise HTTPException(status_code=401, detail="No autorizado")
    return token

SCHEMA_STATEMENTS = [
    "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, created_at TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, client_name TEXT NOT NULL, location TEXT DEFAULT '', description TEXT DEFAULT '', status TEXT DEFAULT 'pending', contract_amount REAL DEFAULT 0, start_date TEXT DEFAULT '', end_date TEXT DEFAULT '', created_at TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS vehicles (id TEXT PRIMARY KEY, name TEXT NOT NULL, type TEXT DEFAULT '', plate TEXT DEFAULT '', notes TEXT DEFAULT '', created_at TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS workers (id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT DEFAULT '', daily_rate REAL DEFAULT 0, phone TEXT DEFAULT '', created_at TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS materials (id TEXT PRIMARY KEY, name TEXT NOT NULL, unit TEXT DEFAULT '', price REAL DEFAULT 0, created_at TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS fuel_entries (id TEXT PRIMARY KEY, project_id TEXT NOT NULL, vehicle_id TEXT DEFAULT '', liters REAL DEFAULT 0, price_per_liter REAL DEFAULT 0, total REAL DEFAULT 0, date TEXT DEFAULT '', notes TEXT DEFAULT '', created_at TEXT NOT NULL, FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE)",
    "CREATE TABLE IF NOT EXISTS worker_assignments (id TEXT PRIMARY KEY, project_id TEXT NOT NULL, worker_id TEXT DEFAULT '', start_date TEXT DEFAULT '', end_date TEXT DEFAULT '', days_worked REAL DEFAULT 0, agreed_payment REAL DEFAULT 0, notes TEXT DEFAULT '', created_at TEXT NOT NULL, FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE)",
    "CREATE TABLE IF NOT EXISTS material_usages (id TEXT PRIMARY KEY, project_id TEXT NOT NULL, material_id TEXT DEFAULT '', quantity REAL DEFAULT 0, unit_price REAL DEFAULT 0, total REAL DEFAULT 0, date TEXT DEFAULT '', notes TEXT DEFAULT '', created_at TEXT NOT NULL, FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE)",
    "CREATE TABLE IF NOT EXISTS expenses (id TEXT PRIMARY KEY, project_id TEXT NOT NULL, description TEXT DEFAULT '', amount REAL DEFAULT 0, category TEXT DEFAULT '', date TEXT DEFAULT '', notes TEXT DEFAULT '', created_at TEXT NOT NULL, FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE)",
    "CREATE TABLE IF NOT EXISTS payments (id TEXT PRIMARY KEY, project_id TEXT NOT NULL, description TEXT DEFAULT '', amount REAL DEFAULT 0, payment_method TEXT DEFAULT '', date TEXT DEFAULT '', notes TEXT DEFAULT '', created_at TEXT NOT NULL, FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE)",
]

with connect_db() as _c:
    for statement in SCHEMA_STATEMENTS:
        _c.execute(statement)
    _c.commit()

# ── App ────────────────────────────────────────────────────────────────────────
app = FastAPI(title="TerraControl Pro", docs_url=None, redoc_url=None)
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])

# ── Schemas ────────────────────────────────────────────────────────────────────
class PinBody(BaseModel):
    pin: str
class ChangePinBody(BaseModel):
    current_pin: str
    new_pin: str

class ProjectIn(BaseModel):
    client_name: str
    location: str = ""
    description: str = ""
    status: str = "pending"
    contract_amount: float = 0
    start_date: str = ""
    end_date: str = ""

class VehicleIn(BaseModel):
    name: str
    type: str = ""
    plate: str = ""
    notes: str = ""

class WorkerIn(BaseModel):
    name: str
    role: str = ""
    daily_rate: float = 0
    phone: str = ""

class MaterialIn(BaseModel):
    name: str
    unit: str = ""
    price: float = 0

class FuelIn(BaseModel):
    vehicle_id: str = ""
    liters: float = 0
    price_per_liter: float = 0
    date: str = ""
    notes: str = ""

class LaborIn(BaseModel):
    worker_id: str = ""
    start_date: str = ""
    end_date: str = ""
    days_worked: float = 0
    agreed_payment: float = 0
    notes: str = ""

class MaterialUsageIn(BaseModel):
    material_id: str = ""
    quantity: float = 0
    unit_price: float = 0
    date: str = ""
    notes: str = ""

class ExpenseIn(BaseModel):
    description: str = ""
    amount: float = 0
    category: str = ""
    date: str = ""
    notes: str = ""

class PaymentIn(BaseModel):
    description: str = ""
    amount: float = 0
    payment_method: str = ""
    date: str = ""
    notes: str = ""

# ── Auth ───────────────────────────────────────────────────────────────────────
@app.get("/api/auth/status")
def auth_status(db=Depends(get_db)):
    r = db.execute("SELECT value FROM settings WHERE key='pin_hash'").fetchone()
    return {"has_pin": r is not None}

@app.post("/api/auth/setup")
def setup_pin(body: PinBody, db=Depends(get_db)):
    db.execute("INSERT INTO settings (key, value) VALUES ('pin_hash', ?) ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value", (sha(body.pin),))
    token = create_session(db)
    return {"token": token}

@app.post("/api/auth/verify")
def verify_pin(body: PinBody, db=Depends(get_db)):
    r = db.execute("SELECT value FROM settings WHERE key='pin_hash'").fetchone()
    if not r or r["value"] != sha(body.pin):
        raise HTTPException(400, "PIN incorrecto")
    token = create_session(db)
    return {"token": token}

@app.post("/api/auth/change")
def change_pin(body: ChangePinBody, _=Depends(auth), db=Depends(get_db)):
    r = db.execute("SELECT value FROM settings WHERE key='pin_hash'").fetchone()
    if not r or r["value"] != sha(body.current_pin):
        raise HTTPException(400, "PIN actual incorrecto")
    db.execute("UPDATE settings SET value=? WHERE key='pin_hash'", (sha(body.new_pin),))
    db.commit(); return {"ok": True}

@app.post("/api/auth/logout")
def logout(_tok=Depends(auth), db=Depends(get_db)):
    db.execute("DELETE FROM sessions WHERE token=?", (_tok,))
    db.commit()
    return {"ok": True}

@app.api_route("/api/health", methods=["GET", "HEAD"])
def health():
    return {"ok": True}

# ── Projects ───────────────────────────────────────────────────────────────────
@app.get("/api/projects")
def list_projects(_=Depends(auth), db=Depends(get_db)):
    return rows(db.execute("SELECT * FROM projects ORDER BY created_at DESC").fetchall())

@app.post("/api/projects")
def create_project(b: ProjectIn, _=Depends(auth), db=Depends(get_db)):
    pid = new_id()
    db.execute("INSERT INTO projects VALUES (?,?,?,?,?,?,?,?,?)",
        (pid,b.client_name,b.location,b.description,b.status,
         b.contract_amount,b.start_date,b.end_date,now()))
    db.commit(); return row(db.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone())

@app.put("/api/projects/{pid}")
def update_project(pid: str, b: ProjectIn, _=Depends(auth), db=Depends(get_db)):
    db.execute("""UPDATE projects SET client_name=?,location=?,description=?,status=?,
        contract_amount=?,start_date=?,end_date=? WHERE id=?""",
        (b.client_name,b.location,b.description,b.status,b.contract_amount,b.start_date,b.end_date,pid))
    db.commit(); return row(db.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone())

@app.delete("/api/projects/{pid}")
def delete_project(pid: str, _=Depends(auth), db=Depends(get_db)):
    db.execute("DELETE FROM projects WHERE id=?", (pid,)); db.commit(); return {"ok": True}

@app.get("/api/projects/{pid}/summary")
def project_summary(pid: str, _=Depends(auth), db=Depends(get_db)):
    p = row(db.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone())
    if not p: raise HTTPException(404, "Proyecto no encontrado")
    fuel = rows(db.execute("SELECT f.*,v.name as vehicle_name FROM fuel_entries f LEFT JOIN vehicles v ON f.vehicle_id=v.id WHERE f.project_id=?", (pid,)).fetchall())
    labor = rows(db.execute("SELECT l.*,w.name as worker_name FROM worker_assignments l LEFT JOIN workers w ON l.worker_id=w.id WHERE l.project_id=?", (pid,)).fetchall())
    mats = rows(db.execute("SELECT m.*,mt.name as material_name,mt.unit FROM material_usages m LEFT JOIN materials mt ON m.material_id=mt.id WHERE m.project_id=?", (pid,)).fetchall())
    exps = rows(db.execute("SELECT * FROM expenses WHERE project_id=? ORDER BY date DESC", (pid,)).fetchall())
    pays = rows(db.execute("SELECT * FROM payments WHERE project_id=? ORDER BY date DESC", (pid,)).fetchall())
    total_cost = (sum(f["total"] for f in fuel) + sum(l["agreed_payment"] for l in labor) +
                  sum(m["total"] for m in mats) + sum(e["amount"] for e in exps))
    total_income = sum(p2["amount"] for p2 in pays)
    return {"project": p, "fuel": fuel, "labor": labor, "materials": mats,
            "expenses": exps, "payments": pays,
            "total_cost": total_cost, "total_income": total_income,
            "net_profit": total_income - total_cost,
            "profit_margin": ((total_income - total_cost) / total_income * 100) if total_income > 0 else 0}

# ── Catalog ────────────────────────────────────────────────────────────────────
@app.get("/api/vehicles")
def list_vehicles(_=Depends(auth), db=Depends(get_db)):
    return rows(db.execute("SELECT * FROM vehicles ORDER BY name").fetchall())

@app.post("/api/vehicles")
def create_vehicle(b: VehicleIn, _=Depends(auth), db=Depends(get_db)):
    vid = new_id()
    db.execute("INSERT INTO vehicles VALUES (?,?,?,?,?,?)", (vid,b.name,b.type,b.plate,b.notes,now()))
    db.commit(); return row(db.execute("SELECT * FROM vehicles WHERE id=?", (vid,)).fetchone())

@app.put("/api/vehicles/{vid}")
def update_vehicle(vid: str, b: VehicleIn, _=Depends(auth), db=Depends(get_db)):
    db.execute("UPDATE vehicles SET name=?,type=?,plate=?,notes=? WHERE id=?", (b.name,b.type,b.plate,b.notes,vid))
    db.commit(); return row(db.execute("SELECT * FROM vehicles WHERE id=?", (vid,)).fetchone())

@app.delete("/api/vehicles/{vid}")
def delete_vehicle(vid: str, _=Depends(auth), db=Depends(get_db)):
    db.execute("DELETE FROM vehicles WHERE id=?", (vid,)); db.commit(); return {"ok": True}

@app.get("/api/workers")
def list_workers(_=Depends(auth), db=Depends(get_db)):
    return rows(db.execute("SELECT * FROM workers ORDER BY name").fetchall())

@app.post("/api/workers")
def create_worker(b: WorkerIn, _=Depends(auth), db=Depends(get_db)):
    wid = new_id()
    db.execute("INSERT INTO workers VALUES (?,?,?,?,?,?)", (wid,b.name,b.role,b.daily_rate,b.phone,now()))
    db.commit(); return row(db.execute("SELECT * FROM workers WHERE id=?", (wid,)).fetchone())

@app.put("/api/workers/{wid}")
def update_worker(wid: str, b: WorkerIn, _=Depends(auth), db=Depends(get_db)):
    db.execute("UPDATE workers SET name=?,role=?,daily_rate=?,phone=? WHERE id=?", (b.name,b.role,b.daily_rate,b.phone,wid))
    db.commit(); return row(db.execute("SELECT * FROM workers WHERE id=?", (wid,)).fetchone())

@app.delete("/api/workers/{wid}")
def delete_worker(wid: str, _=Depends(auth), db=Depends(get_db)):
    db.execute("DELETE FROM workers WHERE id=?", (wid,)); db.commit(); return {"ok": True}

@app.get("/api/materials")
def list_materials(_=Depends(auth), db=Depends(get_db)):
    return rows(db.execute("SELECT * FROM materials ORDER BY name").fetchall())

@app.post("/api/materials")
def create_material(b: MaterialIn, _=Depends(auth), db=Depends(get_db)):
    mid = new_id()
    db.execute("INSERT INTO materials VALUES (?,?,?,?,?)", (mid,b.name,b.unit,b.price,now()))
    db.commit(); return row(db.execute("SELECT * FROM materials WHERE id=?", (mid,)).fetchone())

@app.put("/api/materials/{mid}")
def update_material(mid: str, b: MaterialIn, _=Depends(auth), db=Depends(get_db)):
    db.execute("UPDATE materials SET name=?,unit=?,price=? WHERE id=?", (b.name,b.unit,b.price,mid))
    db.commit(); return row(db.execute("SELECT * FROM materials WHERE id=?", (mid,)).fetchone())

@app.delete("/api/materials/{mid}")
def delete_material(mid: str, _=Depends(auth), db=Depends(get_db)):
    db.execute("DELETE FROM materials WHERE id=?", (mid,)); db.commit(); return {"ok": True}

# ── Project entries ────────────────────────────────────────────────────────────
@app.get("/api/projects/{pid}/fuel")
def list_fuel(pid: str, _=Depends(auth), db=Depends(get_db)):
    return rows(db.execute("SELECT f.*,v.name as vehicle_name FROM fuel_entries f LEFT JOIN vehicles v ON f.vehicle_id=v.id WHERE f.project_id=? ORDER BY f.date DESC", (pid,)).fetchall())

@app.post("/api/projects/{pid}/fuel")
def add_fuel(pid: str, b: FuelIn, _=Depends(auth), db=Depends(get_db)):
    fid = new_id(); total = round(b.liters * b.price_per_liter, 2)
    db.execute("INSERT INTO fuel_entries VALUES (?,?,?,?,?,?,?,?,?)", (fid,pid,b.vehicle_id,b.liters,b.price_per_liter,total,b.date,b.notes,now()))
    db.commit(); return row(db.execute("SELECT f.*,v.name as vehicle_name FROM fuel_entries f LEFT JOIN vehicles v ON f.vehicle_id=v.id WHERE f.id=?", (fid,)).fetchone())

@app.put("/api/fuel/{fid}")
def update_fuel(fid: str, b: FuelIn, _=Depends(auth), db=Depends(get_db)):
    total = round(b.liters * b.price_per_liter, 2)
    db.execute("UPDATE fuel_entries SET vehicle_id=?,liters=?,price_per_liter=?,total=?,date=?,notes=? WHERE id=?", (b.vehicle_id,b.liters,b.price_per_liter,total,b.date,b.notes,fid))
    db.commit(); return row(db.execute("SELECT * FROM fuel_entries WHERE id=?", (fid,)).fetchone())

@app.delete("/api/fuel/{fid}")
def delete_fuel(fid: str, _=Depends(auth), db=Depends(get_db)):
    db.execute("DELETE FROM fuel_entries WHERE id=?", (fid,)); db.commit(); return {"ok": True}

@app.get("/api/projects/{pid}/labor")
def list_labor(pid: str, _=Depends(auth), db=Depends(get_db)):
    return rows(db.execute("SELECT l.*,w.name as worker_name FROM worker_assignments l LEFT JOIN workers w ON l.worker_id=w.id WHERE l.project_id=? ORDER BY l.created_at DESC", (pid,)).fetchall())

@app.post("/api/projects/{pid}/labor")
def add_labor(pid: str, b: LaborIn, _=Depends(auth), db=Depends(get_db)):
    lid = new_id()
    db.execute("INSERT INTO worker_assignments VALUES (?,?,?,?,?,?,?,?,?)", (lid,pid,b.worker_id,b.start_date,b.end_date,b.days_worked,b.agreed_payment,b.notes,now()))
    db.commit(); return row(db.execute("SELECT l.*,w.name as worker_name FROM worker_assignments l LEFT JOIN workers w ON l.worker_id=w.id WHERE l.id=?", (lid,)).fetchone())

@app.put("/api/labor/{lid}")
def update_labor(lid: str, b: LaborIn, _=Depends(auth), db=Depends(get_db)):
    db.execute("UPDATE worker_assignments SET worker_id=?,start_date=?,end_date=?,days_worked=?,agreed_payment=?,notes=? WHERE id=?", (b.worker_id,b.start_date,b.end_date,b.days_worked,b.agreed_payment,b.notes,lid))
    db.commit(); return row(db.execute("SELECT * FROM worker_assignments WHERE id=?", (lid,)).fetchone())

@app.delete("/api/labor/{lid}")
def delete_labor(lid: str, _=Depends(auth), db=Depends(get_db)):
    db.execute("DELETE FROM worker_assignments WHERE id=?", (lid,)); db.commit(); return {"ok": True}

@app.get("/api/projects/{pid}/material-usages")
def list_mat_usages(pid: str, _=Depends(auth), db=Depends(get_db)):
    return rows(db.execute("SELECT m.*,mt.name as material_name,mt.unit FROM material_usages m LEFT JOIN materials mt ON m.material_id=mt.id WHERE m.project_id=? ORDER BY m.date DESC", (pid,)).fetchall())

@app.post("/api/projects/{pid}/material-usages")
def add_mat_usage(pid: str, b: MaterialUsageIn, _=Depends(auth), db=Depends(get_db)):
    mid = new_id(); total = round(b.quantity * b.unit_price, 2)
    db.execute("INSERT INTO material_usages VALUES (?,?,?,?,?,?,?,?,?)", (mid,pid,b.material_id,b.quantity,b.unit_price,total,b.date,b.notes,now()))
    db.commit(); return row(db.execute("SELECT m.*,mt.name as material_name FROM material_usages m LEFT JOIN materials mt ON m.material_id=mt.id WHERE m.id=?", (mid,)).fetchone())

@app.put("/api/material-usages/{mid}")
def update_mat_usage(mid: str, b: MaterialUsageIn, _=Depends(auth), db=Depends(get_db)):
    total = round(b.quantity * b.unit_price, 2)
    db.execute("UPDATE material_usages SET material_id=?,quantity=?,unit_price=?,total=?,date=?,notes=? WHERE id=?", (b.material_id,b.quantity,b.unit_price,total,b.date,b.notes,mid))
    db.commit(); return row(db.execute("SELECT * FROM material_usages WHERE id=?", (mid,)).fetchone())

@app.delete("/api/material-usages/{mid}")
def delete_mat_usage(mid: str, _=Depends(auth), db=Depends(get_db)):
    db.execute("DELETE FROM material_usages WHERE id=?", (mid,)); db.commit(); return {"ok": True}

@app.get("/api/projects/{pid}/expenses")
def list_expenses(pid: str, _=Depends(auth), db=Depends(get_db)):
    return rows(db.execute("SELECT * FROM expenses WHERE project_id=? ORDER BY date DESC", (pid,)).fetchall())

@app.post("/api/projects/{pid}/expenses")
def add_expense(pid: str, b: ExpenseIn, _=Depends(auth), db=Depends(get_db)):
    eid = new_id()
    db.execute("INSERT INTO expenses VALUES (?,?,?,?,?,?,?,?)", (eid,pid,b.description,b.amount,b.category,b.date,b.notes,now()))
    db.commit(); return row(db.execute("SELECT * FROM expenses WHERE id=?", (eid,)).fetchone())

@app.put("/api/expenses/{eid}")
def update_expense(eid: str, b: ExpenseIn, _=Depends(auth), db=Depends(get_db)):
    db.execute("UPDATE expenses SET description=?,amount=?,category=?,date=?,notes=? WHERE id=?", (b.description,b.amount,b.category,b.date,b.notes,eid))
    db.commit(); return row(db.execute("SELECT * FROM expenses WHERE id=?", (eid,)).fetchone())

@app.delete("/api/expenses/{eid}")
def delete_expense(eid: str, _=Depends(auth), db=Depends(get_db)):
    db.execute("DELETE FROM expenses WHERE id=?", (eid,)); db.commit(); return {"ok": True}

@app.get("/api/projects/{pid}/payments")
def list_payments(pid: str, _=Depends(auth), db=Depends(get_db)):
    return rows(db.execute("SELECT * FROM payments WHERE project_id=? ORDER BY date DESC", (pid,)).fetchall())

@app.post("/api/projects/{pid}/payments")
def add_payment(pid: str, b: PaymentIn, _=Depends(auth), db=Depends(get_db)):
    paid = new_id()
    db.execute("INSERT INTO payments VALUES (?,?,?,?,?,?,?,?)", (paid,pid,b.description,b.amount,b.payment_method,b.date,b.notes,now()))
    db.commit(); return row(db.execute("SELECT * FROM payments WHERE id=?", (paid,)).fetchone())

@app.put("/api/payments/{paid}")
def update_payment(paid: str, b: PaymentIn, _=Depends(auth), db=Depends(get_db)):
    db.execute("UPDATE payments SET description=?,amount=?,payment_method=?,date=?,notes=? WHERE id=?", (b.description,b.amount,b.payment_method,b.date,b.notes,paid))
    db.commit(); return row(db.execute("SELECT * FROM payments WHERE id=?", (paid,)).fetchone())

@app.delete("/api/payments/{paid}")
def delete_payment(paid: str, _=Depends(auth), db=Depends(get_db)):
    db.execute("DELETE FROM payments WHERE id=?", (paid,)); db.commit(); return {"ok": True}

# ── Stats ──────────────────────────────────────────────────────────────────────
@app.get("/api/stats")
def get_stats(_=Depends(auth), db=Depends(get_db)):
    now_dt = datetime.utcnow()
    year, month = now_dt.year, now_dt.month
    prefix_year  = f"{year}-"
    prefix_month = f"{year}-{month:02d}-"

    date_columns = {
        "payments": "date",
        "expenses": "date",
        "fuel_entries": "date",
        "material_usages": "date",
        "worker_assignments": "created_at",
    }

    def sums(table, col, prefix=""):
        date_col = date_columns.get(table, "date")
        q = f"SELECT SUM({col}) FROM {table}" + (f" WHERE {date_col} LIKE '{prefix}%'" if prefix else "")
        r = scalar(db, q); return r or 0

    income_all   = sums("payments", "amount")
    income_year  = sums("payments", "amount", prefix_year)
    income_month = sums("payments", "amount", prefix_month)

    def costs(prefix=""):
        f = sums("fuel_entries", "total", prefix)
        l = sums("worker_assignments", "agreed_payment", prefix)
        m = sums("material_usages", "total", prefix)
        e = sums("expenses", "amount", prefix)
        return f + l + m + e

    cost_all = costs(); cost_year = costs(prefix_year); cost_month = costs(prefix_month)

    projects = rows(db.execute("SELECT status FROM projects").fetchall())
    by_status = {}
    for p in projects:
        by_status[p["status"]] = by_status.get(p["status"], 0) + 1

    # Monthly data (12 months current year)
    monthly = []
    for m2 in range(1, 13):
        pfx = f"{year}-{m2:02d}-"
        inc = sums("payments", "amount", pfx)
        cst = costs(pfx)
        monthly.append({"month": m2, "income": inc, "cost": cst, "profit": inc - cst})

    return {
        "all":   {"income": income_all,   "cost": cost_all,   "profit": income_all - cost_all},
        "year":  {"income": income_year,  "cost": cost_year,  "profit": income_year - cost_year},
        "month": {"income": income_month, "cost": cost_month, "profit": income_month - cost_month},
        "projects_total": len(projects),
        "by_status": by_status,
        "vehicles": scalar(db, "SELECT COUNT(*) FROM vehicles") or 0,
        "workers":  scalar(db, "SELECT COUNT(*) FROM workers") or 0,
        "monthly": monthly,
    }

# ── Backup / Restore ───────────────────────────────────────────────────────────
@app.get("/api/backup")
def backup(_=Depends(auth), db=Depends(get_db)):
    data = {
        "version": "2.0", "exported_at": now(),
        "projects": rows(db.execute("SELECT * FROM projects").fetchall()),
        "vehicles": rows(db.execute("SELECT * FROM vehicles").fetchall()),
        "workers":  rows(db.execute("SELECT * FROM workers").fetchall()),
        "materials": rows(db.execute("SELECT * FROM materials").fetchall()),
        "fuel_entries": rows(db.execute("SELECT * FROM fuel_entries").fetchall()),
        "worker_assignments": rows(db.execute("SELECT * FROM worker_assignments").fetchall()),
        "material_usages": rows(db.execute("SELECT * FROM material_usages").fetchall()),
        "expenses": rows(db.execute("SELECT * FROM expenses").fetchall()),
        "payments": rows(db.execute("SELECT * FROM payments").fetchall()),
    }
    return data

@app.post("/api/restore")
def restore(payload: dict, _=Depends(auth), db=Depends(get_db)):
    tables = ["fuel_entries","worker_assignments","material_usages",
              "expenses","payments","projects","vehicles","workers","materials"]
    for t in tables:
        db.execute(f"DELETE FROM {t}")
    def ins(table, items, cols):
        for item in items:
            vals = [item.get(c, "") for c in cols]
            placeholders = ",".join(["?"]*len(cols))
            db.execute(f"INSERT INTO {table} ({','.join(cols)}) VALUES ({placeholders}) ON CONFLICT DO NOTHING", vals)
    ins("projects",["id","client_name","location","description","status","contract_amount","start_date","end_date","created_at"], payload.get("projects",[]))
    ins("vehicles",["id","name","type","plate","notes","created_at"], payload.get("vehicles",[]))
    ins("workers", ["id","name","role","daily_rate","phone","created_at"], payload.get("workers",[]))
    ins("materials",["id","name","unit","price","created_at"], payload.get("materials",[]))
    ins("fuel_entries",["id","project_id","vehicle_id","liters","price_per_liter","total","date","notes","created_at"], payload.get("fuel_entries",[]))
    ins("worker_assignments",["id","project_id","worker_id","start_date","end_date","days_worked","agreed_payment","notes","created_at"], payload.get("worker_assignments",[]))
    ins("material_usages",["id","project_id","material_id","quantity","unit_price","total","date","notes","created_at"], payload.get("material_usages",[]))
    ins("expenses",["id","project_id","description","amount","category","date","notes","created_at"], payload.get("expenses",[]))
    ins("payments", ["id","project_id","description","amount","payment_method","date","notes","created_at"], payload.get("payments",[]))
    db.commit()
    return {"ok": True, "projects": len(payload.get("projects", []))}

def _ins_many(db, table, cols, items):
    for item in items:
        vals = [item.get(c, "") for c in cols]
        placeholders = ",".join(["?"]*len(cols))
        db.execute(f"INSERT OR IGNORE INTO {table} ({','.join(cols)}) VALUES ({placeholders})", vals)

# ── Static (built frontend) ────────────────────────────────────────────────────
if os.path.isdir(STATIC):
    app.mount("/assets", StaticFiles(directory=os.path.join(STATIC,"assets")), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        idx = os.path.join(STATIC, "index.html")
        if os.path.exists(idx):
            return FileResponse(idx)
        return {"error": "Frontend not built. Run: cd frontend && npm install && npm run build"}

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    print(f"\n  TerraControl Pro corriendo en http://localhost:{port}\n")
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=False)
