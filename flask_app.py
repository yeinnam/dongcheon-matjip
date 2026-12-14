# -*- coding: utf-8 -*-
"""
동천동 숨겨진 맛집! - 서버 (Flask + SQLite)

이 파일 하나가 사이트의 '서버' 역할을 해요.
- index.html 화면을 보여 주고
- 맛집, 메뉴, 팁, 후기(별점) 데이터를 matjip.db 파일에 저장해요.

PythonAnywhere에서는 이 파일을 /home/아이디/mysite/flask_app.py 에 두고,
같은 폴더에 index.html 을 올리면 됩니다.
"""
import glob
import hashlib
import hmac
import os
import re
import sqlite3
import subprocess
from datetime import datetime

from flask import Flask, jsonify, request, send_from_directory, g

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "matjip.db")

app = Flask(__name__)
app.json.ensure_ascii = False  # 한글을 그대로 보내기


# ---------------------------------------------------------------- DB 준비
SCHEMA = """
CREATE TABLE IF NOT EXISTS places (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    address TEXT DEFAULT '',
    summary TEXT DEFAULT '',
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS menus (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    place_id INTEGER NOT NULL REFERENCES places(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    price TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tips (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    place_id INTEGER NOT NULL REFERENCES places(id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    author TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    place_id INTEGER NOT NULL REFERENCES places(id) ON DELETE CASCADE,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    text TEXT DEFAULT '',
    author TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    color TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""

# 처음부터 있던 음식 종류 (categories 표가 비어 있을 때 넣어 줘요)
DEFAULT_CATEGORIES = [("한식", "#d9381e"), ("중식", "#2b6a4b")]
OTHER_COLOR = "#6f6a62"


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    con = sqlite3.connect(DB_PATH)
    con.executescript(SCHEMA)
    # 핀 모양·색깔 칸이 없는 예전 DB라면 자동으로 추가 (기존 데이터는 그대로 유지)
    cols = [r[1] for r in con.execute("PRAGMA table_info(places)")]
    if "pin_shape" not in cols:
        con.execute("ALTER TABLE places ADD COLUMN pin_shape TEXT DEFAULT ''")
    if "pin_color" not in cols:
        con.execute("ALTER TABLE places ADD COLUMN pin_color TEXT DEFAULT ''")
    # 음식 종류 표: 기본 종류 + 이미 맛집에 쓰인 종류를 빠짐없이 넣어 둬요 (이미 있으면 건너뜀)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    for name, color in DEFAULT_CATEGORIES:
        con.execute("INSERT OR IGNORE INTO categories (name, color, created_at) VALUES (?,?,?)",
                    (name, color, stamp))
    for (name,) in con.execute("SELECT DISTINCT category FROM places").fetchall():
        con.execute("INSERT OR IGNORE INTO categories (name, color, created_at) VALUES (?,?,?)",
                    (name, OTHER_COLOR, stamp))
    con.commit()
    con.close()


init_db()


# ---------------------------------------------------------------- 도우미
def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def text(data, key, limit, required=False):
    value = str(data.get(key) or "").strip()[:limit]
    if required and not value:
        raise ValueError(f"'{key}' 칸을 채워 주세요.")
    return value


def number(data, key, low, high):
    try:
        value = float(data.get(key))
    except (TypeError, ValueError):
        raise ValueError("지도에서 위치를 정해 주세요.")
    if not (low <= value <= high):
        raise ValueError("위치 값이 올바르지 않아요.")
    return value


def bad(msg, code=400):
    return jsonify({"error": msg}), code


def place_or_404(place_id):
    row = get_db().execute("SELECT * FROM places WHERE id = ?", (place_id,)).fetchone()
    return dict(row) if row else None


# ---------------------------------------------------------------- 화면
@app.route("/")
def index():
    return send_from_directory(BASE_DIR, "index.html")


# ---------------------------------------------------------------- 음식 종류
@app.get("/api/categories")
def list_categories():
    rows = get_db().execute("SELECT id, name, color FROM categories ORDER BY id").fetchall()
    return jsonify([dict(r) for r in rows])


@app.post("/api/categories")
def add_category():
    data = request.get_json(force=True) or {}
    try:
        name = text(data, "name", 20, required=True)
    except ValueError:
        return bad("음식 종류 이름을 적어 주세요.")
    if name == "전체":
        return bad("‘전체’는 이름으로 쓸 수 없어요.")
    color = str(data.get("color") or "")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        return bad("색깔을 골라 주세요.")
    db = get_db()
    if db.execute("SELECT 1 FROM categories WHERE name = ?", (name,)).fetchone():
        return bad("이미 있는 음식 종류예요.", 409)
    cur = db.execute("INSERT INTO categories (name, color, created_at) VALUES (?,?,?)",
                     (name, color, now()))
    db.commit()
    return jsonify({"id": cur.lastrowid, "name": name, "color": color}), 201


@app.delete("/api/categories/<int:cat_id>")
def delete_category(cat_id):
    db = get_db()
    row = db.execute("SELECT * FROM categories WHERE id = ?", (cat_id,)).fetchone()
    if not row:
        return jsonify({"ok": True})
    used = db.execute("SELECT COUNT(*) FROM places WHERE category = ?", (row["name"],)).fetchone()[0]
    if used:
        return bad(f"‘{row['name']}’ 종류로 등록된 맛집이 {used}곳 있어서 지울 수 없어요. "
                   "그 맛집들의 종류를 먼저 바꿔 주세요.")
    if db.execute("SELECT COUNT(*) FROM categories").fetchone()[0] <= 1:
        return bad("음식 종류는 하나 이상 있어야 해요.")
    db.execute("DELETE FROM categories WHERE id = ?", (cat_id,))
    db.commit()
    return jsonify({"ok": True})


# ---------------------------------------------------------------- 맛집
@app.get("/api/places")
def list_places():
    db = get_db()
    rows = db.execute(
        """
        SELECT p.*,
               (SELECT ROUND(AVG(rating), 2) FROM reviews r WHERE r.place_id = p.id) AS avg_rating,
               (SELECT COUNT(*) FROM reviews r WHERE r.place_id = p.id) AS review_count,
               (SELECT COUNT(*) FROM tips t WHERE t.place_id = p.id) AS tip_count
        FROM places p
        ORDER BY p.id DESC
        """
    ).fetchall()
    places = []
    for r in rows:
        item = dict(r)
        menus = db.execute(
            "SELECT name FROM menus WHERE place_id = ? ORDER BY id LIMIT 3", (r["id"],)
        ).fetchall()
        item["menu_preview"] = [m["name"] for m in menus]
        item["menu_count"] = db.execute(
            "SELECT COUNT(*) FROM menus WHERE place_id = ?", (r["id"],)
        ).fetchone()[0]
        places.append(item)
    return jsonify(places)


PIN_SHAPES = {"", "drop", "circle", "square", "heart", "star"}


def read_place_form(data):
    shape = str(data.get("pin_shape") or "")
    color = str(data.get("pin_color") or "")
    return {
        "pin_shape": shape if shape in PIN_SHAPES else "",
        "pin_color": color if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else "",
        "name": text(data, "name", 60, required=True),
        "category": text(data, "category", 20, required=True),
        "address": text(data, "address", 120),
        "summary": text(data, "summary", 200),
        "lat": number(data, "lat", 33.0, 39.0),
        "lng": number(data, "lng", 124.0, 132.0),
    }


@app.post("/api/places")
def add_place():
    try:
        f = read_place_form(request.get_json(force=True) or {})
    except ValueError as e:
        return bad(str(e))
    db = get_db()
    cur = db.execute(
        "INSERT INTO places (name, category, address, summary, lat, lng, pin_shape, pin_color, created_at)"
        " VALUES (?,?,?,?,?,?,?,?,?)",
        (f["name"], f["category"], f["address"], f["summary"], f["lat"], f["lng"],
         f["pin_shape"], f["pin_color"], now()),
    )
    db.commit()
    return jsonify({"id": cur.lastrowid}), 201


@app.get("/api/places/<int:place_id>")
def get_place(place_id):
    place = place_or_404(place_id)
    if not place:
        return bad("맛집을 찾을 수 없어요.", 404)
    db = get_db()
    place["menus"] = [dict(r) for r in db.execute(
        "SELECT * FROM menus WHERE place_id = ? ORDER BY id", (place_id,))]
    place["tips"] = [dict(r) for r in db.execute(
        "SELECT * FROM tips WHERE place_id = ? ORDER BY id DESC", (place_id,))]
    place["reviews"] = [dict(r) for r in db.execute(
        "SELECT * FROM reviews WHERE place_id = ? ORDER BY id DESC", (place_id,))]
    return jsonify(place)


@app.put("/api/places/<int:place_id>")
def edit_place(place_id):
    if not place_or_404(place_id):
        return bad("맛집을 찾을 수 없어요.", 404)
    try:
        f = read_place_form(request.get_json(force=True) or {})
    except ValueError as e:
        return bad(str(e))
    db = get_db()
    db.execute(
        "UPDATE places SET name=?, category=?, address=?, summary=?, lat=?, lng=?, pin_shape=?, pin_color=?"
        " WHERE id=?",
        (f["name"], f["category"], f["address"], f["summary"], f["lat"], f["lng"],
         f["pin_shape"], f["pin_color"], place_id),
    )
    db.commit()
    return jsonify({"ok": True})


@app.delete("/api/places/<int:place_id>")
def delete_place(place_id):
    db = get_db()
    db.execute("DELETE FROM places WHERE id = ?", (place_id,))
    db.commit()
    return jsonify({"ok": True})


# ---------------------------------------------------------------- 메뉴 / 팁 / 후기
@app.post("/api/places/<int:place_id>/menus")
def add_menu(place_id):
    if not place_or_404(place_id):
        return bad("맛집을 찾을 수 없어요.", 404)
    data = request.get_json(force=True) or {}
    try:
        name = text(data, "name", 60, required=True)
    except ValueError:
        return bad("메뉴 이름을 적어 주세요.")
    db = get_db()
    db.execute("INSERT INTO menus (place_id, name, price, created_at) VALUES (?,?,?,?)",
               (place_id, name, text(data, "price", 30), now()))
    db.commit()
    return jsonify({"ok": True}), 201


@app.post("/api/places/<int:place_id>/tips")
def add_tip(place_id):
    if not place_or_404(place_id):
        return bad("맛집을 찾을 수 없어요.", 404)
    data = request.get_json(force=True) or {}
    try:
        body = text(data, "text", 300, required=True)
    except ValueError:
        return bad("팁 내용을 적어 주세요.")
    db = get_db()
    db.execute("INSERT INTO tips (place_id, text, author, created_at) VALUES (?,?,?,?)",
               (place_id, body, text(data, "author", 20), now()))
    db.commit()
    return jsonify({"ok": True}), 201


@app.post("/api/places/<int:place_id>/reviews")
def add_review(place_id):
    if not place_or_404(place_id):
        return bad("맛집을 찾을 수 없어요.", 404)
    data = request.get_json(force=True) or {}
    try:
        rating = int(data.get("rating"))
    except (TypeError, ValueError):
        rating = 0
    if not 1 <= rating <= 5:
        return bad("별점을 골라 주세요.")
    db = get_db()
    db.execute("INSERT INTO reviews (place_id, rating, text, author, created_at) VALUES (?,?,?,?,?)",
               (place_id, rating, text(data, "text", 500), text(data, "author", 20), now()))
    db.commit()
    return jsonify({"ok": True}), 201


@app.put("/api/<kind>/<int:item_id>")
def edit_item(kind, item_id):
    data = request.get_json(force=True) or {}
    db = get_db()
    try:
        if kind == "menus":
            db.execute("UPDATE menus SET name=?, price=? WHERE id=?",
                       (text(data, "name", 60, required=True), text(data, "price", 30), item_id))
        elif kind == "tips":
            db.execute("UPDATE tips SET text=?, author=? WHERE id=?",
                       (text(data, "text", 300, required=True), text(data, "author", 20), item_id))
        elif kind == "reviews":
            try:
                rating = int(data.get("rating"))
            except (TypeError, ValueError):
                rating = 0
            if not 1 <= rating <= 5:
                return bad("별점을 골라 주세요.")
            db.execute("UPDATE reviews SET rating=?, text=?, author=? WHERE id=?",
                       (rating, text(data, "text", 500), text(data, "author", 20), item_id))
        else:
            return bad("잘못된 요청이에요.", 404)
    except ValueError:
        return bad("내용을 채워 주세요.")
    db.commit()
    return jsonify({"ok": True})


@app.delete("/api/<kind>/<int:item_id>")
def delete_item(kind, item_id):
    tables = {"menus": "menus", "tips": "tips", "reviews": "reviews"}
    if kind not in tables:
        return bad("잘못된 요청이에요.", 404)
    db = get_db()
    db.execute(f"DELETE FROM {tables[kind]} WHERE id = ?", (item_id,))
    db.commit()
    return jsonify({"ok": True})


# ---------------------------------------------------------------- 자동 업데이트 (GitHub 웹훅)
# GitHub에 코드를 올리면(push) GitHub가 이 주소로 알려 줘요.
# 그러면 서버가 GitHub에서 새 코드를 받아 오고 사이트를 다시 시작해요.
# 비밀값은 서버의 webhook_secret.txt 파일(git에 안 올림)이나 WEBHOOK_SECRET 환경변수에 둬요.
# matjip.db 는 git이 관리하지 않는 파일이라 업데이트해도 그대로 남아요.
def webhook_secret():
    secret = os.environ.get("WEBHOOK_SECRET", "").strip()
    if secret:
        return secret
    try:
        with open(os.path.join(BASE_DIR, "webhook_secret.txt"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


@app.post("/update_server")
def update_server():
    secret = webhook_secret()
    if not secret:
        return bad("웹훅 비밀값이 아직 설정되지 않았어요.", 403)
    signature = request.headers.get("X-Hub-Signature-256", "")
    expected = "sha256=" + hmac.new(secret.encode(), request.get_data(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        return bad("서명이 맞지 않아요.", 403)

    event = request.headers.get("X-GitHub-Event", "")
    if event == "ping":
        return jsonify({"ok": True, "message": "연결 확인 완료"})
    payload = request.get_json(silent=True) or {}
    if event != "push" or payload.get("ref") != "refs/heads/main":
        return jsonify({"ok": True, "message": "main 브랜치 push가 아니라서 건너뛰었어요."})

    # GitHub의 최신 코드로 맞추기 (git에 없는 matjip.db, webhook_secret.txt는 건드리지 않음)
    for cmd in (["git", "fetch", "origin", "main"], ["git", "reset", "--hard", "origin/main"]):
        result = subprocess.run(cmd, cwd=BASE_DIR, capture_output=True, text=True, timeout=120)
        if result.returncode != 0:
            return jsonify({"error": "업데이트 실패", "command": " ".join(cmd),
                            "output": result.stdout + result.stderr}), 500

    # PythonAnywhere 웹앱 다시 시작: WSGI 설정 파일의 수정 시각을 바꾸면 자동으로 재시작돼요.
    for wsgi in glob.glob("/var/www/*_pythonanywhere_com_wsgi.py"):
        os.utime(wsgi, None)
    return jsonify({"ok": True, "message": "업데이트 완료"})


if __name__ == "__main__":
    # 내 컴퓨터에서 시험해 볼 때: python flask_app.py → http://127.0.0.1:5000
    app.run(debug=True)
