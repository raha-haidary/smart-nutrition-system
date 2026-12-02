import os, json, sqlite3
from datetime import datetime
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from openai import OpenAI
from dotenv import load_dotenv
load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "fitfuel.db")
app = FastAPI(title="FitFuel AI", version="1.0.0")

def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, age INTEGER NOT NULL,
            sex TEXT NOT NULL, height REAL NOT NULL, weight REAL NOT NULL,
            activity TEXT NOT NULL, goal TEXT NOT NULL, notes TEXT DEFAULT '',
            created_at TEXT NOT NULL)""")
        con.execute("""CREATE TABLE IF NOT EXISTS plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER NOT NULL,
            calories INTEGER NOT NULL, protein REAL NOT NULL, carbs REAL NOT NULL,
            fat REAL NOT NULL, plan_text TEXT NOT NULL, created_at TEXT NOT NULL,
            FOREIGN KEY(student_id) REFERENCES students(id))""")
init_db()

class StudentIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    age: int = Field(ge=18, le=100)
    sex: str
    height: float = Field(gt=100, le=230)
    weight: float = Field(gt=30, le=350)
    activity: str
    goal: str
    notes: str = ""

class PlanIn(BaseModel):
    student_id: int
    meals: int = Field(default=4, ge=3, le=6)
    food_preferences: str = ""
    excluded_foods: str = ""
    food_bank: str = ""

ACTIVITY = {"sedentary": 1.2, "light": 1.375, "moderate": 1.55, "high": 1.725, "athlete": 1.9}
GOALS = {"fat_loss": -0.15, "muscle_gain": 0.10, "maintenance": 0.0}

def nutrition_targets(s):
    # Mifflin-St Jeor; estimate only, then adjust using real-world weight trends.
    bmr = 10*s["weight"] + 6.25*s["height"] - 5*s["age"] + (5 if s["sex"] == "male" else -161)
    tdee = bmr * ACTIVITY[s["activity"]]
    calories = round(tdee * (1 + GOALS[s["goal"]]))
    protein = round(s["weight"] * 1.8)
    fat = round(s["weight"] * 0.8)
    carbs = max(0, round((calories - protein*4 - fat*9) / 4))
    return {"bmr": round(bmr), "tdee": round(tdee), "calories": calories,
            "protein": protein, "carbs": carbs, "fat": fat}

def ai_client():
    key = os.getenv("GAPGPT_API_KEY") or os.getenv("OPENAI_API_KEY")
    if not key:
        return None
    return OpenAI(base_url=os.getenv("AI_BASE_URL", "https://api.gapgpt.app/v1"), api_key="sk-KrNVZZeyuLHDIEd32sTv338DB3y1pGvfITuYKVucMwrE37w9")

@app.get("/")
def home():
    return FileResponse(os.path.join(BASE_DIR, "static", "index.html"))

@app.get("/api/health")
def health():
    return {"ok": True, "ai_configured": bool(os.getenv("GAPGPT_API_KEY") or os.getenv("OPENAI_API_KEY"))}

@app.get("/api/students")
def list_students():
    with db() as con:
        rows = con.execute("SELECT * FROM students ORDER BY id DESC").fetchall()
    return [dict(r) for r in rows]

@app.post("/api/students")
def create_student(s: StudentIn):
    if s.sex not in ("male", "female") or s.activity not in ACTIVITY or s.goal not in GOALS:
        raise HTTPException(400, "مقادیر جنسیت، فعالیت یا هدف معتبر نیست.")
    # Clinical screening: do not auto-generate a diet for these cases.
    risk_terms = ["بارداری", "شیردهی", "دیابت", "کلیه", "کبد", "اختلال خوردن", "بیماری", "دارو"]
    if any(term in s.notes.lower() for term in risk_terms):
        raise HTTPException(422, "در توضیحات، وضعیت نیازمند ارزیابی تخصصی دیده می‌شود؛ رژیم خودکار تولید نشد.")
    with db() as con:
        cur = con.execute("""INSERT INTO students(name,age,sex,height,weight,activity,goal,notes,created_at)
            VALUES(?,?,?,?,?,?,?,?,?)""", (s.name,s.age,s.sex,s.height,s.weight,s.activity,s.goal,s.notes,datetime.utcnow().isoformat()))
        sid = cur.lastrowid
    return {"id": sid, **s.model_dump()}

@app.delete("/api/students/{student_id}")
def delete_student(student_id: int):
    with db() as con:
        con.execute("DELETE FROM plans WHERE student_id=?", (student_id,))
        cur = con.execute("DELETE FROM students WHERE id=?", (student_id,))
        if not cur.rowcount:
            raise HTTPException(404, "شاگرد پیدا نشد.")
    return {"deleted": True}

@app.get("/api/students/{student_id}/plans")
def student_plans(student_id: int):
    with db() as con:
        rows = con.execute("SELECT * FROM plans WHERE student_id=? ORDER BY id DESC", (student_id,)).fetchall()
    return [dict(r) for r in rows]

@app.post("/api/plans")
def create_plan(p: PlanIn):
    with db() as con:
        row = con.execute("SELECT * FROM students WHERE id=?", (p.student_id,)).fetchone()
    if not row:
        raise HTTPException(404, "شاگرد پیدا نشد.")
    s = dict(row)
    targets = nutrition_targets(s)
    client = ai_client()
    if not client:
        raise HTTPException(503, "کلید هوش مصنوعی تنظیم نشده است. فایل .env را طبق README تکمیل کنید.")
    prompt = f"""
برای مربی ورزشی، یک نمونه برنامه غذایی روزانه فارسی تهیه کن.
اطلاعات: سن {s['age']}، جنسیت {s['sex']}، قد {s['height']} سانتی‌متر،
وزن {s['weight']} کیلوگرم، هدف {s['goal']}، فعالیت {s['activity']}.
هدف محاسباتی تقریبی: {targets['calories']} کیلوکالری؛ پروتئین {targets['protein']}g،
کربوهیدرات {targets['carbs']}g، چربی {targets['fat']}g.
تعداد وعده: {p.meals}. ترجیحات: {p.food_preferences or 'ذکر نشده'}.
موارد حذف: {p.excluded_foods or 'ذکر نشده'}.
بانک غذای اختصاصی مربی (در صورت وجود، اولویت با این موارد باشد):
{p.food_bank or 'ارائه نشده'}.
خروجی: وعده‌ها با مقدار هر ماده غذایی به گرم، گزینه جایگزین برای هر وعده،
جمع‌بندی روزانه و نکات اجرای برنامه. از ادعای دقت پزشکی خودداری کن.
مقادیر را با اهداف تقریبی هماهنگ کن؛ اگر بانک غذا ناقص است شفاف بگو.
این برنامه نمونه است و باید توسط متخصص تغذیه/پزشک در موارد بالینی بررسی شود.
"""
    try:
        response = client.chat.completions.create(
            model=os.getenv("AI_MODEL", "gapgpt-gemma-26b-a4b"),
            messages=[
                {"role":"system","content":"تو دستیار تهیه پیش‌نویس برنامه غذایی برای مربی هستی. ایمنی و شفافیت را رعایت کن."},
                {"role":"user","content":prompt}
            ],
            temperature=0.5
        )
        plan_text = response.choices[0].message.content or "پاسخی دریافت نشد."
    except Exception as e:
        raise HTTPException(502, f"خطا در ارتباط با سرویس هوش مصنوعی: {str(e)[:250]}")
    with db() as con:
        cur = con.execute("""INSERT INTO plans(student_id,calories,protein,carbs,fat,plan_text,created_at)
            VALUES(?,?,?,?,?,?,?)""", (p.student_id,targets["calories"],targets["protein"],targets["carbs"],targets["fat"],plan_text,datetime.utcnow().isoformat()))
        plan_id = cur.lastrowid
    return {"id": plan_id, "targets": targets, "plan_text": plan_text}

app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")
