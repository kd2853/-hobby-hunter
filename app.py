import os, json, sqlite3, uuid
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from pywebpush import webpush, WebPushException

DB = os.getenv("DATABASE_PATH", "hobby_hunter.db")
VAPID_PUBLIC = os.getenv("VAPID_PUBLIC_KEY", "")
VAPID_PRIVATE = os.getenv("VAPID_PRIVATE_KEY", "")
VAPID_EMAIL = os.getenv("VAPID_EMAIL", "mailto:admin@example.com")

app = FastAPI(title="HOBBY HUNTER")
app.mount("/static", StaticFiles(directory="static"), name="static")

def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def init():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS products(
            id TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT,
            target_price INTEGER, url TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
        c.execute("""CREATE TABLE IF NOT EXISTS subscriptions(
            id INTEGER PRIMARY KEY AUTOINCREMENT, endpoint TEXT UNIQUE, data TEXT NOT NULL)""")
init()

class ProductIn(BaseModel):
    name: str
    category: str = "その他"
    target_price: int | None = None
    url: str = ""

class SubscriptionIn(BaseModel):
    subscription: dict

class TestIn(BaseModel):
    title: str = "HOBBY HUNTER"
    body: str = "通知テスト成功！"

@app.get("/")
def home():
    return FileResponse("static/index.html")

@app.get("/api/config")
def config():
    return {"vapidPublicKey": VAPID_PUBLIC, "pushConfigured": bool(VAPID_PUBLIC and VAPID_PRIVATE)}

@app.get("/api/products")
def products():
    with db() as c:
        return [dict(r) for r in c.execute("SELECT * FROM products ORDER BY created_at DESC")]

@app.post("/api/products")
def add_product(p: ProductIn):
    if not p.name.strip():
        raise HTTPException(400, "商品名を入力してください")
    pid = str(uuid.uuid4())
    with db() as c:
        c.execute("INSERT INTO products(id,name,category,target_price,url) VALUES(?,?,?,?,?)",
                  (pid,p.name.strip(),p.category,p.target_price,p.url))
    return {"id": pid, "ok": True}

@app.delete("/api/products/{pid}")
def delete_product(pid: str):
    with db() as c:
        cur = c.execute("DELETE FROM products WHERE id=?", (pid,))
    if cur.rowcount == 0:
        raise HTTPException(404, "商品が見つかりません")
    return {"ok": True}

@app.post("/api/push/subscribe")
def subscribe(s: SubscriptionIn):
    sub = s.subscription
    if not sub.get("endpoint"):
        raise HTTPException(400, "通知情報が不正です")
    with db() as c:
        c.execute("INSERT OR REPLACE INTO subscriptions(endpoint,data) VALUES(?,?)",
                  (sub["endpoint"], json.dumps(sub)))
    return {"ok": True}

@app.post("/api/push/test")
def push_test(t: TestIn):
    if not (VAPID_PUBLIC and VAPID_PRIVATE):
        raise HTTPException(503, "サーバー側のWeb Push設定がまだ完了していません")
    sent, failed = 0, 0
    with db() as c:
        subs = c.execute("SELECT endpoint,data FROM subscriptions").fetchall()
    for row in subs:
        try:
            webpush(json.loads(row["data"]),
                    json.dumps({"title": t.title, "body": t.body, "url": "/"}), 
                    vapid_private_key=VAPID_PRIVATE,
                    vapid_claims={"sub": VAPID_EMAIL})
            sent += 1
        except WebPushException:
            failed += 1
    return {"sent": sent, "failed": failed}

@app.get("/health")
def health():
    return {"ok": True, "service": "HOBBY HUNTER"}
