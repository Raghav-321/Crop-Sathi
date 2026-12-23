"""Persistent accounts and opaque, expiring sessions."""
import hashlib
import smtplib
import ssl
from email.message import EmailMessage
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
import requests

import os
import re
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer
from pydantic import BaseModel, SecretStr

hasher = PasswordHasher()
router = APIRouter(prefix="/auth")
bearer = HTTPBearer(auto_error=False)


class Credentials(BaseModel):
    identifier: str
    password: SecretStr


def database():
    path = Path(os.getenv("ACCOUNT_DB", Path(__file__).resolve().parents[1] / "private/accounts.sqlite"))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY, identifier TEXT UNIQUE, salt BLOB, password_hash BLOB,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS sessions(token_hash BLOB PRIMARY KEY, user_id INTEGER, expires INTEGER);
        CREATE TABLE IF NOT EXISTS activity(user_id INTEGER, event TEXT, occurred_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS attempts(subject BLOB, at INTEGER);
        CREATE TABLE IF NOT EXISTS codes(uid INTEGER, purpose TEXT, hash BLOB, expires INTEGER,
                                         PRIMARY KEY(uid,purpose));
    """)
    with db:
        db.execute("BEGIN IMMEDIATE")
        columns = {row[1] for row in db.execute("PRAGMA table_info(users)")}
        if "administrator" not in columns:
            db.execute("ALTER TABLE users ADD COLUMN administrator INTEGER NOT NULL DEFAULT 0")
        if "verified" not in columns:
            db.execute("ALTER TABLE users ADD COLUMN verified INTEGER DEFAULT 0")
        if "last_login" not in columns:
            db.execute("ALTER TABLE users ADD COLUMN last_login TEXT")
            db.execute("UPDATE users SET last_login=(SELECT MAX(occurred_at) FROM activity WHERE user_id=users.id AND event='login')")
    return db


def normalize(value):
    value = value.strip().lower()
    if len(value) <= 254 and re.fullmatch(r"[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+", value):
        return value
    phone = re.sub(r"[ ()-]", "", value)
    if re.fullmatch(r"[0-9]{10}", phone):
        return "+91" + phone
    if re.fullmatch(r"\+[1-9][0-9]{7,14}", phone):
        return phone
    raise HTTPException(422, "Enter an email, a 10-digit Indian number or a number with country code.")


def limit(name, action, maximum=10):
    key = digest(action + "|" + name)
    now = int(time.time())
    with closing(database()) as db, db:
        db.execute("DELETE FROM attempts WHERE at<=?", (now-900,))
        if db.execute("SELECT count(*) FROM attempts WHERE subject=?", (key,)).fetchone()[0] >= maximum:
            raise HTTPException(429, "Too many attempts. Try again in 15 minutes.")
        db.execute("INSERT INTO attempts VALUES(?,?)", (key, now))


def derive(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600000)


@router.post("/register", status_code=201)
def register(data: Credentials):
    name = normalize(data.identifier)
    password = data.password.get_secret_value()
    if not 8 <= len(password) <= 128 or not password.strip():
        raise HTTPException(422, "Choose a password with 8 to 128 characters.")
    limit(name, "register")
    with closing(database()) as db, db:
        try:
            uid = db.execute("INSERT INTO users(identifier,salt,password_hash) VALUES(?,?,?)",
                             (name, b"", hasher.hash(password))).lastrowid
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Account already exists. Please log in.")
        db.execute("INSERT INTO activity(user_id,event) VALUES(?,'registered')", (uid,))
    return {"identifier": name}


def digest(token):
    return hashlib.sha256(token.encode()).digest()


@router.post("/login")
def login(data: Credentials):
    name = normalize(data.identifier)
    limit(name, "login")
    with closing(database()) as db, db:
        row = db.execute("SELECT id,salt,password_hash,verified FROM users WHERE identifier=?", (name,)).fetchone()
        password = data.password.get_secret_value()
        if not row:
            hasher.hash(password)
            valid = False
        elif row[1]:
            valid = secrets.compare_digest(derive(password, row[1]), row[2])
        else:
            try:
                valid = hasher.verify(row[2], password)
            except VerifyMismatchError:
                valid = False
        if not valid:
            raise HTTPException(401, "Incorrect email, phone number or password.")
        updated = hasher.hash(password) if row[1] else row[2]
        if not db.execute("UPDATE users SET last_login=CURRENT_TIMESTAMP, salt=?,password_hash=? WHERE id=? AND password_hash=?",
                          (b"", updated, row[0], row[2])).rowcount:
            raise HTTPException(401, "Please log in again.")
        db.execute("DELETE FROM attempts WHERE subject=?", (digest("login|" + name),))
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
        db.execute("INSERT INTO sessions VALUES(?,?,?)", (digest(token), row[0], now + 86400))
        db.execute("INSERT INTO activity(user_id,event) VALUES(?,'login')", (row[0],))
    return {"identifier": name, "token": token, "verified": bool(row[3]), "admin": is_admin(row[0])}


def require_session(auth=Depends(bearer)):
    if auth:
        with closing(database()) as db:
            row = db.execute("SELECT user_id FROM sessions WHERE token_hash=? AND expires>?",
                             (digest(auth.credentials), time.time())).fetchone()
            if row:
                return row[0]
    raise HTTPException(401, "Please log in again.")


@router.post("/logout")
def logout(auth=Depends(bearer)):
    if auth:
        with closing(database()) as db, db:
            db.execute("DELETE FROM sessions WHERE token_hash=?", (digest(auth.credentials),))
    return {"ok": True}

def is_admin(uid):
    if os.getenv("CROP_ADMIN_ID"):
        return str(uid) == os.environ["CROP_ADMIN_ID"]
    with closing(database()) as db:
        return bool(db.execute("SELECT 1 FROM users WHERE id=? AND administrator=1", (uid,)).fetchone())


@router.get("/admin")
def admin(uid=Depends(require_session), page: int = 0):
    if not is_admin(uid):
        raise HTTPException(403, "Administrator access required.")
    with closing(database()) as db:
        db.row_factory = sqlite3.Row
        return {
            "users": [dict(r) for r in db.execute("SELECT id,identifier,created_at,verified,last_login FROM users")],
            "activity_count": db.execute("SELECT count(*) FROM activity").fetchone()[0],
            "activity": [dict(r) for r in db.execute("""SELECT a.user_id,u.identifier,a.event,a.occurred_at
                FROM activity a JOIN users u ON u.id=a.user_id ORDER BY a.rowid DESC LIMIT 200 OFFSET ?""",
                (min(max(page, 0), 1000000000)*200,))]
        }


class Contact(BaseModel):
    identifier: str


class Challenge(Contact):
    code: SecretStr
    password: SecretStr | None = None


def deliver(name, purpose, code):
    message = f"Crop-Sathi {purpose} code {code}. Expires in 10 minutes."
    try:
        if name.startswith("+"):
            sid = os.environ["TWILIO_ACCOUNT_SID"]
            response = requests.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                auth=(sid, os.environ["TWILIO_AUTH_TOKEN"]), timeout=10,
                data={"From": os.environ["TWILIO_FROM"], "To": name, "Body": message})
            response.raise_for_status()
        else:
            mail = EmailMessage()
            mail["Subject"] = "Crop-Sathi account code"
            mail["From"], mail["To"] = os.environ["SMTP_FROM"], name
            mail.set_content(message)
            with smtplib.SMTP_SSL(os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT") or "465"),
                                  timeout=10, context=ssl.create_default_context()) as smtp:
                smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
                smtp.send_message(mail)
    except (KeyError, ValueError, OSError, requests.RequestException):
        raise HTTPException(503, "Code delivery unavailable. Check the email or SMS configuration.") from None


@router.post("/send-code")
def send_code(data: Contact, auth=Depends(bearer)):
    name = normalize(data.identifier)
    purpose = "verify" if auth else "reset"
    uid = require_session(auth) if auth else None
    limit(name, "send", 3)
    with closing(database()) as db, db:
        row = db.execute("SELECT id FROM users WHERE identifier=?", (name,)).fetchone()
        if row and (uid is None or uid == row[0]):
            code = secrets.token_hex(6)
            deliver(name, purpose, code)
            db.execute("INSERT OR REPLACE INTO codes VALUES(?,?,?,?)",
                       (row[0], purpose, digest(code), time.time()+600))
    return {"message": "If registered, check your email or phone for a code."}


@router.post("/confirm")
def confirm(data: Challenge, auth=Depends(bearer)):
    name = normalize(data.identifier)
    purpose = "verify" if auth else "reset"
    uid = require_session(auth) if auth else None
    limit(name, "confirm")
    if not auth:
        password = data.password.get_secret_value() if data.password else ""
        if not 8 <= len(password) <= 128 or not password.strip():
            raise HTTPException(422, "Choose a password with 8 to 128 characters.")
    with closing(database()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT uid,hash FROM codes JOIN users ON id=uid
            WHERE identifier=? AND purpose=? AND expires>?""", (name,purpose,time.time())).fetchone()
        if not row or (uid and uid != row[0]) or not secrets.compare_digest(row[1], digest(data.code.get_secret_value().strip())):
            raise HTTPException(400, "Invalid or expired code.")
        db.execute("DELETE FROM codes WHERE uid=?", (row[0],))
        db.execute("UPDATE users SET verified=1 WHERE id=?", (row[0],))
        if not auth:
            db.execute("UPDATE users SET salt=?,password_hash=? WHERE id=?", (b"",hasher.hash(password),row[0]))
            db.execute("DELETE FROM sessions WHERE user_id=?", (row[0],))
            db.execute("DELETE FROM attempts WHERE subject=?", (digest("login|" + name),))
        db.execute("INSERT INTO activity(user_id,event) VALUES(?,?)", (row[0],purpose))
    return {"ok": True}


if __name__ == "__main__":
    with closing(database()) as db:
        for row in db.execute("""
            SELECT occurred_at, event, identifier FROM activity
            JOIN users ON users.id=activity.user_id ORDER BY activity.rowid DESC LIMIT 100
        """):
            print(*row, sep=" | ")
