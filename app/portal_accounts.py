"""Local account provisioning and opaque sessions for the isolated portal."""

import hashlib
import hmac
import secrets
import sqlite3
import time
from contextlib import closing
from uuid import uuid4

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts(
 email TEXT PRIMARY KEY, password BLOB NOT NULL, salt BLOB NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('admin','reviewer')), workspace TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS sessions(
 token TEXT PRIMARY KEY, email TEXT NOT NULL REFERENCES accounts(email),
 csrf TEXT NOT NULL, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS login_attempts(bucket TEXT PRIMARY KEY, expires INTEGER, attempts INTEGER);
"""


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024**2)


class PortalAccounts:
    def __init__(self, path, clock=time.time, *, session_secret="", session_hours=8):
        self.path = path
        self.clock = clock
        self.secret = session_secret.encode()
        self.session_seconds = session_hours * 3600
        with closing(self.connect()) as db:
            db.executescript(SCHEMA)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def provision(self, email, password, role, *, rotate=False):
        email = email.strip().casefold()
        if "@" not in email or len(email) > 254 or not 16 <= len(password) <= 256:
            raise ValueError("Provide a valid email and a password of 16 to 256 characters")
        salt = secrets.token_bytes(16)
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT role,password,salt FROM accounts WHERE email=?", (email,)).fetchone()
            if existing is None:
                db.execute("INSERT INTO accounts VALUES (?,?,?,?,?)",
                           (email, password_hash(password, salt), salt, role, uuid4().hex))
            elif not rotate or existing["role"] != role:
                raise ValueError("Account already exists or role conflicts")
            elif not hmac.compare_digest(password_hash(password, existing["salt"]), existing["password"]):
                db.execute("UPDATE accounts SET password=?,salt=? WHERE email=?",
                           (password_hash(password, salt), salt, email))
                db.execute("DELETE FROM sessions WHERE email=?", (email,))

    def token_digest(self, token):
        return hmac.new(self.secret, token.encode(), "sha256").hexdigest() if self.secret else digest(token)

    def sign_in(self, email, password, address):
        email = email.strip().casefold()
        now = int(self.clock())
        keys = [digest("address:" + address), digest("account:" + email)]
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM login_attempts WHERE expires<=?", (now,))
            counts = [db.execute("SELECT attempts FROM login_attempts WHERE bucket=?", (key,)).fetchone()
                      for key in keys]
            if any(row and row[0] >= cap for row, cap in zip(counts, (20, 5), strict=True)):
                return None, True
            for key in keys:
                db.execute("""INSERT INTO login_attempts VALUES (?,?,1)
                              ON CONFLICT(bucket) DO UPDATE SET attempts=attempts+1""", (key, now + 900))
            row = db.execute("SELECT password,salt FROM accounts WHERE email=?", (email,)).fetchone()
        salt = row["salt"] if row else bytes(16)
        expected = row["password"] if row else bytes(64)
        matched = hmac.compare_digest(password_hash(password, salt), expected)
        if not row or not matched:
            return None, False
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT password,salt FROM accounts WHERE email=?", (email,)).fetchone()
            if current is None or tuple(current) != tuple(row):
                return None, False
            db.execute("DELETE FROM login_attempts WHERE bucket=?", (keys[1],))
            db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
            db.execute("INSERT INTO sessions VALUES (?,?,?,?)",
                       (self.token_digest(token), email, csrf, now + self.session_seconds))
        return token, False

    def session(self, token):
        if not token:
            return None
        with closing(self.connect()) as db:
            return db.execute(
                """SELECT a.role,a.email,a.workspace,s.csrf FROM sessions s JOIN accounts a ON s.email=a.email
                   WHERE s.token=? AND s.expires>?""", (self.token_digest(token), int(self.clock())),
            ).fetchone()

    def logout(self, token):
        with closing(self.connect()) as db, db:
            db.execute("DELETE FROM sessions WHERE token=?", (self.token_digest(token),))

    def workspaces(self):
        with closing(self.connect()) as db:
            return db.execute("SELECT email,role,workspace FROM accounts ORDER BY workspace").fetchall()
