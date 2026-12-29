import os, sqlite3, json
from contextlib import closing
from pathlib import Path
from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

BASE = Path(__file__).resolve().parent
DB_PATH = os.getenv("DATABASE_PATH", str(BASE.parent / "clinic.db"))
Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Dermatology Clinic")
app.add_middleware(SessionMiddleware, secret_key=os.environ["SESSION_SECRET"], https_only=True, same_site="lax")
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")

DEFAULT_SETTINGS = {
    "clinic_name": "Your Dermatology Clinic",
    "tagline": "Expert skin, hair and nail care",
    "intro": "Add your clinic introduction from the admin panel.",
    "phone": "",
    "whatsapp": "",
    "email": "",
    "address": "",
    "maps_url": "",
    "opening_hours": "Monday – Saturday, by appointment",
    "instagram": "",
    "facebook": ""
}

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with closing(db()) as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS doctors (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT NOT NULL, qualification TEXT DEFAULT '', registration_no TEXT DEFAULT '',
          experience TEXT DEFAULT '', bio TEXT DEFAULT '', photo_url TEXT DEFAULT '',
          fee TEXT DEFAULT '', weekly_hours TEXT DEFAULT '{}',
          active INTEGER DEFAULT 1, published INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS appointments (
          id INTEGER PRIMARY KEY AUTOINCREMENT, patient_name TEXT NOT NULL,
          phone TEXT NOT NULL, email TEXT DEFAULT '', concern TEXT DEFAULT '',
          doctor_id INTEGER, appointment_date TEXT NOT NULL, preferred_time TEXT NOT NULL,
          status TEXT DEFAULT 'Pending', created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY(doctor_id) REFERENCES doctors(id)
        );
        """)
        for k,v in DEFAULT_SETTINGS.items():
            con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k,v))
        con.commit()

init_db()

def settings():
    with closing(db()) as con:
        rows = con.execute("SELECT key,value FROM settings").fetchall()
    data = DEFAULT_SETTINGS.copy()
    data.update({r["key"]: r["value"] for r in rows})
    return data

def admin_ok(request):
    return bool(request.session.get("admin"))

def require_admin(request):
    if not admin_ok(request):
        raise HTTPException(status_code=401, detail="Please log in as administrator.")

def doctor_rows(published_only=False):
    with closing(db()) as con:
        q = "SELECT * FROM doctors"
        if published_only:
            q += " WHERE active=1 AND published=1"
        q += " ORDER BY name COLLATE NOCASE"
        rows = con.execute(q).fetchall()
    result=[]
    for r in rows:
        d=dict(r)
        try: d["hours"] = json.loads(d.get("weekly_hours") or "{}")
        except Exception: d["hours"]={}
        result.append(d)
    return result

@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse("index.html", {
        "request": request, "s": settings(), "doctors": doctor_rows(True)
    })

@app.get("/book", response_class=HTMLResponse)
def book_page(request: Request):
    doctors = doctor_rows(True)
    return templates.TemplateResponse("book.html", {"request":request,"s":settings(),"doctors":doctors})

@app.post("/book")
def book_submit(request: Request, patient_name: str=Form(...), phone: str=Form(...),
                email: str=Form(""), concern: str=Form(""), doctor_id: int=Form(...),
                appointment_date: str=Form(...), preferred_time: str=Form(...)):

    try:
        requested_date = __import__("datetime").date.fromisoformat(appointment_date)
    except ValueError:
        raise HTTPException(400, "Please select a valid appointment date.")

    if requested_date < __import__("datetime").date.today():
        raise HTTPException(400, "Past dates are not allowed.")

    if not patient_name.strip() or not phone.strip():
        raise HTTPException(400, "Name and phone number are required.")

    with closing(db()) as con:
        doctor = con.execute(
            "SELECT id FROM doctors WHERE id=? AND active=1 AND published=1",
            (doctor_id,)
        ).fetchone()

        if not doctor:
            raise HTTPException(400, "Please select an available published doctor.")

        con.execute("""INSERT INTO appointments
            (patient_name,phone,email,concern,doctor_id,appointment_date,preferred_time)
            VALUES(?,?,?,?,?,?,?)""",
            (patient_name.strip(), phone.strip(), email.strip(),
             concern.strip(), doctor_id, appointment_date, preferred_time))

        con.commit()

    return RedirectResponse("/booking-received", status_code=303)

@app.get("/booking-received", response_class=HTMLResponse)
def booking_received(request: Request):
    return templates.TemplateResponse("received.html", {"request":request,"s":settings()})

@app.get("/admin/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request":request,"error":""})

@app.post("/admin/login")
def login(request: Request, username: str=Form(...), password: str=Form(...)):
    if os.getenv("ADMIN_USERNAME") and os.getenv("ADMIN_PASSWORD") and username == os.getenv("ADMIN_USERNAME") and password == os.getenv("ADMIN_PASSWORD"):
        request.session.clear()
        request.session["admin"] = True
        return RedirectResponse("/admin", status_code=303)
    return templates.TemplateResponse("login.html", {"request":request,"error":"Login details did not match."}, status_code=401)

@app.post("/admin/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/", status_code=303)

@app.get("/admin", response_class=HTMLResponse)
def admin_home(request: Request):
    require_admin(request)
    with closing(db()) as con:
        appts = con.execute("""SELECT a.*, d.name doctor_name FROM appointments a
                               LEFT JOIN doctors d ON d.id=a.doctor_id ORDER BY a.id DESC LIMIT 100""").fetchall()
    return templates.TemplateResponse("admin.html", {"request":request,"s":settings(),"doctors":doctor_rows(),"appointments":appts})

@app.get("/admin/doctors", response_class=HTMLResponse)
def doctors_admin(request: Request):
    require_admin(request)
    return templates.TemplateResponse("doctors.html", {"request":request,"doctors":doctor_rows()})

@app.get("/admin/doctors/new", response_class=HTMLResponse)
def doctor_new(request: Request):
    require_admin(request)
    return templates.TemplateResponse("doctor_form.html", {"request":request,"d":{},"title":"Add doctor"})

@app.get("/admin/doctors/{doctor_id}/edit", response_class=HTMLResponse)
def doctor_edit(request: Request, doctor_id:int):
    require_admin(request)
    with closing(db()) as con:
        row=con.execute("SELECT * FROM doctors WHERE id=?",(doctor_id,)).fetchone()
    if not row: raise HTTPException(404,"Doctor not found")
    d=dict(row)
    try: d["hours"]=json.loads(d.get("weekly_hours") or "{}")
    except Exception: d["hours"]={}
    return templates.TemplateResponse("doctor_form.html", {"request":request,"d":d,"title":"Edit doctor"})

@app.post("/admin/doctors/save")
def doctor_save(request: Request, doctor_id: int=Form(0), name: str=Form(...),
                qualification: str=Form(""), registration_no: str=Form(""),
                experience: str=Form(""), bio: str=Form(""), photo_url: str=Form(""),
                fee: str=Form(""), monday: str=Form(""), tuesday: str=Form(""),
                wednesday: str=Form(""), thursday: str=Form(""), friday: str=Form(""),
                saturday: str=Form(""), sunday: str=Form(""),
                active: str=Form(""), published: str=Form("")):
    require_admin(request)
    hours={day:val.strip() for day,val in {
        "Monday":monday,"Tuesday":tuesday,"Wednesday":wednesday,"Thursday":thursday,
        "Friday":friday,"Saturday":saturday,"Sunday":sunday}.items() if val.strip()}
    values=(name.strip(),qualification.strip(),registration_no.strip(),experience.strip(),
            bio.strip(),photo_url.strip(),fee.strip(),json.dumps(hours),1 if active=="on" else 0,
            1 if published=="on" else 0)
    with closing(db()) as con:
        if doctor_id:
            con.execute("""UPDATE doctors SET name=?,qualification=?,registration_no=?,experience=?,
                bio=?,photo_url=?,fee=?,weekly_hours=?,active=?,published=? WHERE id=?""", values+(doctor_id,))
        else:
            con.execute("""INSERT INTO doctors(name,qualification,registration_no,experience,bio,photo_url,fee,weekly_hours,active,published)
                VALUES(?,?,?,?,?,?,?,?,?,?)""", values)
        con.commit()
    return RedirectResponse("/admin/doctors",status_code=303)

@app.post("/admin/doctors/{doctor_id}/delete")
def doctor_delete(request: Request, doctor_id:int):
    require_admin(request)
    with closing(db()) as con:
        con.execute("DELETE FROM doctors WHERE id=?",(doctor_id,))
        con.commit()
    return RedirectResponse("/admin/doctors",status_code=303)

@app.get("/admin/settings", response_class=HTMLResponse)
def settings_page(request: Request):
    require_admin(request)
    return templates.TemplateResponse("settings.html", {"request":request,"s":settings()})

@app.post("/admin/settings")
def settings_save(request: Request, clinic_name: str=Form(...), tagline: str=Form(""),
                  intro: str=Form(""), phone: str=Form(""), whatsapp: str=Form(""),
                  email: str=Form(""), address: str=Form(""), maps_url: str=Form(""),
                  opening_hours: str=Form(""), instagram: str=Form(""), facebook: str=Form("")):
    require_admin(request)
    values=locals()
    with closing(db()) as con:
        for key in DEFAULT_SETTINGS:
            con.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (key, values.get(key,"")))
        con.commit()
    return RedirectResponse("/admin/settings?saved=1",status_code=303)

@app.post("/admin/appointments/{appointment_id}/status")
def appointment_status(request: Request, appointment_id:int, status: str=Form(...)):
    require_admin(request)
    if status not in ("Pending","Confirmed","Cancelled","Completed"):
        raise HTTPException(400,"Invalid status")
    with closing(db()) as con:
        con.execute("UPDATE appointments SET status=? WHERE id=?",(status,appointment_id))
        con.commit()
    return RedirectResponse("/admin",status_code=303)
