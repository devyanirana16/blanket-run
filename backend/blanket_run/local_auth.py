"""Email accounts and expiring sessions for the loopback preview."""

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import time
import uuid
from contextlib import closing

from .service import SHELTER, VOLUNTEER, Problem, label, require

PASSWORD_ROUNDS = 600_000
SESSION_DURATION = 12 * 60 * 60
EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PASSWORD_ROUNDS)


class LocalAuth:
    def __init__(self, store):
        self.store = store
        with closing(store.connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS accounts (
                    email TEXT PRIMARY KEY, user_id TEXT UNIQUE, salt BLOB, password_hash BLOB
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    digest TEXT PRIMARY KEY, user_id TEXT, expires INTEGER
                );
                CREATE TABLE IF NOT EXISTS shelter_invites (
                    digest TEXT PRIMARY KEY, shelter_id TEXT, expires INTEGER
                );
                CREATE TABLE IF NOT EXISTS auth_requests (
                    request_key TEXT, attempted INTEGER
                );
                CREATE INDEX IF NOT EXISTS auth_request_window ON auth_requests (request_key, attempted);
            """)

    def throttle(self, request_key, limit):
        instant = int(time.time())
        with closing(self.store.connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM auth_requests WHERE attempted <= ?", (instant - 600,))
            attempts, = db.execute(
                "SELECT count(*) FROM auth_requests WHERE request_key = ?", (request_key,)
            ).fetchone()
            require(attempts < limit, 429, "Too many attempts. Try again in a few minutes.")
            db.execute("INSERT INTO auth_requests VALUES (?, ?)", (request_key, instant))
            db.commit()

    def validate(self, body):
        email = label(body, "email", 254).lower()
        require(EMAIL.fullmatch(email), 400, "Enter a valid email address.")
        password = body.get("password")
        require(isinstance(password, str) and 1 <= len(password) <= 128, 400,
                "Enter a password of up to 128 characters.")
        return email, password

    def register(self, body):
        email, password = self.validate(body)
        name = label(body, "displayName", 80)
        require(len(password) >= 12, 400, "Choose a password with at least 12 characters.")
        invite = body.get("shelterInvite", "")
        require(isinstance(invite, str) and len(invite) <= 128, 400, "Enter a valid shelter invitation.")
        role = body.get("role", SHELTER if invite.strip() else VOLUNTEER)
        require(role in (VOLUNTEER, SHELTER), 400, "Choose Volunteer or Shelter Coordinator.")
        require(role != SHELTER or invite.strip(), 400, "Enter your shelter invitation code.")
        require(role != VOLUNTEER or not invite.strip(), 400, "Shelter invitations are for shelter coordinator accounts.")
        salt = secrets.token_bytes(16)
        verifier = password_hash(password, salt)
        user = dict(userId=str(uuid.uuid4()), displayName=name, role=VOLUNTEER, collectionPointId="lodge-01")
        with closing(self.store.connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            if role == SHELTER:
                invite_digest = digest(invite.strip())
                row = db.execute(
                    "SELECT shelter_id FROM shelter_invites WHERE digest = ? AND expires > ?",
                    (invite_digest, int(time.time())),
                ).fetchone()
                require(row, 400, "The shelter invitation is invalid or expired.")
                user = dict(userId=user["userId"], displayName=name, role=SHELTER, shelterId=row[0])
                db.execute("DELETE FROM shelter_invites WHERE digest = ?", (invite_digest,))
            try:
                db.execute("INSERT INTO accounts VALUES (?, ?, ?, ?)", (email, user["userId"], salt, verifier))
            except sqlite3.IntegrityError as error:
                raise Problem(409, "An account already exists for this email. Sign in instead.") from error
            db.execute("INSERT INTO records VALUES ('Users', ?, 1, ?)", (user["userId"], json.dumps(user)))
            db.commit()
        return {"token": self.new_session(user["userId"])}

    def sign_in(self, body):
        email, password = self.validate(body)
        self.throttle("signin:" + email, 12)
        with closing(self.store.connect()) as db:
            row = db.execute("SELECT user_id, salt, password_hash FROM accounts WHERE email = ?", (email,)).fetchone()
        salt = row[1] if row else bytes(16)
        stored_hash = row[2] if row else bytes(32)
        matches = hmac.compare_digest(password_hash(password, salt), stored_hash)
        require(row and matches, 401, "Email or password is incorrect.")
        with closing(self.store.connect()) as db:
            db.execute("DELETE FROM auth_requests WHERE request_key = ?", ("signin:" + email,))
        return {"token": self.new_session(row[0])}

    def new_session(self, user_id):
        token = secrets.token_urlsafe(32)
        instant = int(time.time())
        with closing(self.store.connect()) as db:
            db.execute("DELETE FROM sessions WHERE expires <= ?", (instant,))
            db.execute("INSERT INTO sessions VALUES (?, ?, ?)", (digest(token), user_id, instant + SESSION_DURATION))
        return token

    def user(self, token):
        if not token or len(token) > 128:
            return None
        with closing(self.store.connect()) as db:
            row = db.execute(
                "SELECT user_id FROM sessions WHERE digest = ? AND expires > ?",
                (digest(token), int(time.time())),
            ).fetchone()
        return row[0] if row else None

    def sign_out(self, token):
        with closing(self.store.connect()) as db:
            db.execute("DELETE FROM sessions WHERE digest = ?", (digest(token),))
        return {"status": "ok"}

    def invite(self, shelter_id):
        require(self.store.get("Shelters", shelter_id), 404, "Shelter not found.")
        token = secrets.token_urlsafe(24)
        with closing(self.store.connect()) as db:
            db.execute("INSERT INTO shelter_invites VALUES (?, ?, ?)",
                       (digest(token), shelter_id, int(time.time()) + 86400))
        return token
