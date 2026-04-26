#!/usr/bin/env python3
"""Private server-side MU BK decoder website.

Security model:
- The browser only receives HTML/CSS/JS form code.
- The formula/search engine stays in secret_engine.py on this server.
- Every calculation request is saved to the configured database for admin review.

Database model:
- Local testing defaults to SQLite at server/calculator.sqlite3.
- Production should set DATABASE_URL to a Supabase/Postgres connection string.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    select,
    update,
)
from sqlalchemy.engine import Engine

from secret_engine import DecoderEngine, parse_decode_payload

APP_VERSION = "website-render-supabase-v3-fixed"
BASE_DIR = Path(__file__).resolve().parent

SECRET_KEY = os.getenv("APP_SECRET_KEY", "CHANGE-THIS-LONG-RANDOM-SECRET-BEFORE-PRODUCTION")
SESSION_SECONDS = int(os.getenv("SESSION_SECONDS", "43200"))
RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", "20"))
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "auto").strip().lower()

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "adminut2")
USER_USERNAME = os.getenv("USER_USERNAME", "gecata")
USER_PASSWORD = os.getenv("USER_PASSWORD", "kickbox")

app = FastAPI(
    title="Private MU BK Decoder Website",
    version=APP_VERSION,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
_request_times: dict[str, deque[float]] = defaultdict(deque)

metadata = MetaData()
users_table = Table(
    "users",
    metadata,
    Column("username", String(100), primary_key=True),
    Column("password_salt", String(64), nullable=False),
    Column("password_hash", String(128), nullable=False),
    Column("role", String(20), nullable=False),
    Column("created_at", BigInteger, nullable=False),
    CheckConstraint("role IN ('admin','user')", name="users_role_check"),
)
submissions_table = Table(
    "submissions",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("created_at", BigInteger, nullable=False),
    Column("username", String(100), nullable=False),
    Column("ip_address", String(100)),
    Column("user_agent", Text),
    Column("payload_json", Text, nullable=False),
    Column("result_json", Text),
    Column("error_text", Text),
)


def normalize_database_url(url: str) -> str:
    """Return a SQLAlchemy URL that works with psycopg for Postgres."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def make_engine() -> Engine:
    raw_url = os.getenv("DATABASE_URL")
    if raw_url:
        url = normalize_database_url(raw_url)
        connect_args: dict[str, Any] = {}
        if url.startswith("postgresql+psycopg://"):
            # Supabase transaction pooler / PgBouncer is happier without prepared statements.
            connect_args["prepare_threshold"] = None
        return create_engine(
            url,
            pool_pre_ping=True,
            pool_size=int(os.getenv("DB_POOL_SIZE", "3")),
            max_overflow=int(os.getenv("DB_MAX_OVERFLOW", "2")),
            connect_args=connect_args,
        )

    sqlite_path = Path(os.getenv("CALC_DB_PATH", BASE_DIR / "calculator.sqlite3"))
    sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    return create_engine(f"sqlite:///{sqlite_path}", connect_args={"check_same_thread": False}, pool_pre_ping=True)


engine = make_engine()


def password_hash(password: str, salt_hex: str | None = None) -> tuple[str, str]:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 150_000)
    return salt.hex(), digest.hex()


def verify_password(password: str, salt_hex: str, expected_hex: str) -> bool:
    _, candidate = password_hash(password, salt_hex)
    return hmac.compare_digest(candidate, expected_hex)


def create_or_update_user(username: str, password: str, role: str) -> None:
    salt, digest = password_hash(password)
    now = int(time.time())
    with engine.begin() as conn:
        existing = conn.execute(
            select(users_table.c.username).where(users_table.c.username == username)
        ).mappings().first()
        if existing:
            conn.execute(
                update(users_table)
                .where(users_table.c.username == username)
                .values(password_salt=salt, password_hash=digest, role=role)
            )
        else:
            conn.execute(
                users_table.insert().values(
                    username=username,
                    password_salt=salt,
                    password_hash=digest,
                    role=role,
                    created_at=now,
                )
            )


def init_db() -> None:
    metadata.create_all(engine)

    # Requested built-in accounts. For public deployment, override passwords with env vars.
    create_or_update_user(ADMIN_USERNAME, ADMIN_PASSWORD, "admin")
    create_or_update_user(USER_USERNAME, USER_PASSWORD, "user")


@app.on_event("startup")
def on_startup() -> None:
    init_db()


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64url(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def sign_session(username: str, role: str) -> str:
    expires = int(time.time()) + SESSION_SECONDS
    payload = {"u": username, "r": role, "e": expires}
    body = _b64url(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(SECRET_KEY.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    return f"{body}.{_b64url(sig)}"


def read_session(request: Request) -> dict[str, Any] | None:
    token = request.cookies.get("session")
    if not token or "." not in token:
        return None
    body, sig = token.rsplit(".", 1)
    expected = _b64url(hmac.new(SECRET_KEY.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        data = json.loads(_unb64url(body).decode("utf-8"))
    except Exception:
        return None
    if int(data.get("e", 0)) < int(time.time()):
        return None
    return {"username": data.get("u"), "role": data.get("r")}


def require_login(request: Request) -> dict[str, Any]:
    user = read_session(request)
    if not user:
        raise HTTPException(status_code=401, detail="Login required")
    return user


def require_admin(request: Request) -> dict[str, Any]:
    user = require_login(request)
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


def login_redirect(message: str | None = None) -> RedirectResponse:
    url = "/login"
    if message:
        url += f"?message={quote(message)}"
    return RedirectResponse(url=url, status_code=303)


def should_use_secure_cookie(request: Request) -> bool:
    if COOKIE_SECURE in {"1", "true", "yes", "on"}:
        return True
    if COOKIE_SECURE in {"0", "false", "no", "off"}:
        return False
    forwarded_proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    return forwarded_proto == "https" or request.url.scheme == "https"


def rate_limit_or_raise(username: str) -> None:
    now = time.time()
    bucket = _request_times[username]
    while bucket and bucket[0] < now - 60:
        bucket.popleft()
    if len(bucket) >= RATE_LIMIT_PER_MINUTE:
        raise HTTPException(status_code=429, detail="Too many requests. Try again later.")
    bucket.append(now)


def save_submission(
    request: Request,
    username: str,
    payload: dict[str, Any],
    result: dict[str, Any] | None,
    error: str | None,
) -> int:
    values = {
        "created_at": int(time.time()),
        "username": username,
        "ip_address": request.client.host if request.client else "",
        "user_agent": request.headers.get("user-agent", ""),
        "payload_json": json.dumps(payload, ensure_ascii=False, sort_keys=True),
        "result_json": json.dumps(result, ensure_ascii=False, sort_keys=True) if result is not None else None,
        "error_text": error,
    }
    with engine.begin() as conn:
        res = conn.execute(submissions_table.insert().values(**values))
        primary_key = res.inserted_primary_key[0]
    return int(primary_key)


def _client_safe_result(result: dict[str, Any], submission_id: int) -> dict[str, Any]:
    # Return only public result data. Do not expose exceptions/stack traces/formula internals.
    return {"ok": True, "version": APP_VERSION, "submission_id": submission_id, **result}


@app.exception_handler(401)
async def unauthorized_handler(request: Request, exc: HTTPException):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"ok": False, "detail": exc.detail}, status_code=401)
    return login_redirect("Please log in first.")


@app.exception_handler(403)
async def forbidden_handler(request: Request, exc: HTTPException):
    return templates.TemplateResponse("error.html", {"request": request, "status": 403, "message": exc.detail}, status_code=403)


@app.get("/", response_class=HTMLResponse)
def calculator_page(request: Request):
    user = read_session(request)
    if not user:
        return login_redirect()
    return templates.TemplateResponse("calculator.html", {"request": request, "user": user, "version": APP_VERSION})


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request, message: str | None = None):
    user = read_session(request)
    if user:
        return RedirectResponse(url="/", status_code=303)
    return templates.TemplateResponse("login.html", {"request": request, "message": message})


@app.post("/login")
def login(request: Request, username: str = Form(...), password: str = Form(...)):
    username = username.strip()
    with engine.begin() as conn:
        row = conn.execute(select(users_table).where(users_table.c.username == username)).mappings().first()
    if not row or not verify_password(password, row["password_salt"], row["password_hash"]):
        return login_redirect("Wrong username or password.")
    response = RedirectResponse(url="/admin" if row["role"] == "admin" else "/", status_code=303)
    response.set_cookie(
        "session",
        sign_session(row["username"], row["role"]),
        httponly=True,
        secure=should_use_secure_cookie(request),
        samesite="lax",
        max_age=SESSION_SECONDS,
    )
    return response


@app.get("/logout")
def logout():
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie("session")
    return response


@app.post("/api/calculate")
def calculate_api(request: Request, payload: dict[str, Any]):
    user = require_login(request)
    rate_limit_or_raise(user["username"])
    try:
        my_setup, op_setup, search_cfg = parse_decode_payload(payload)
        engine_instance = DecoderEngine()
        result = engine_instance.decode(my_setup, op_setup, search_cfg)
        submission_id = save_submission(request, user["username"], payload, result, None)
        return _client_safe_result(result, submission_id)
    except HTTPException:
        raise
    except ValueError as exc:
        error = str(exc)
        submission_id = save_submission(request, user["username"], payload, None, error)
        return JSONResponse({"ok": False, "submission_id": submission_id, "detail": error}, status_code=400)
    except Exception:
        submission_id = save_submission(request, user["username"], payload, None, "Server calculation failed")
        return JSONResponse({"ok": False, "submission_id": submission_id, "detail": "Calculation failed on the server."}, status_code=500)


@app.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request, username: str | None = None, limit: int = 100):
    user = require_admin(request)
    limit = max(1, min(int(limit or 100), 1000))

    stmt = select(
        submissions_table.c.id,
        submissions_table.c.created_at,
        submissions_table.c.username,
        submissions_table.c.ip_address,
        submissions_table.c.user_agent,
        submissions_table.c.payload_json,
        submissions_table.c.result_json,
        submissions_table.c.error_text,
    ).order_by(submissions_table.c.id.desc()).limit(limit)
    if username:
        stmt = stmt.where(submissions_table.c.username == username)

    with engine.begin() as conn:
        rows = conn.execute(stmt).mappings().all()
        user_rows = conn.execute(select(users_table.c.username, users_table.c.role).order_by(users_table.c.username)).mappings().all()

    submissions = []
    for r in rows:
        submissions.append(
            {
                "id": r["id"],
                "created_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(int(r["created_at"]))),
                "username": r["username"],
                "ip_address": r["ip_address"],
                "user_agent": r["user_agent"],
                "payload_json": json.dumps(json.loads(r["payload_json"]), indent=2, ensure_ascii=False),
                "result_json": json.dumps(json.loads(r["result_json"]), indent=2, ensure_ascii=False) if r["result_json"] else "",
                "error_text": r["error_text"] or "",
            }
        )
    users = [{"username": u["username"], "role": u["role"]} for u in user_rows]
    return templates.TemplateResponse(
        "admin.html",
        {
            "request": request,
            "user": user,
            "submissions": submissions,
            "users": users,
            "filter_username": username or "",
            "limit": limit,
            "version": APP_VERSION,
        },
    )


@app.get("/admin/export.json")
def admin_export(request: Request):
    require_admin(request)
    stmt = select(
        submissions_table.c.id,
        submissions_table.c.created_at,
        submissions_table.c.username,
        submissions_table.c.ip_address,
        submissions_table.c.user_agent,
        submissions_table.c.payload_json,
        submissions_table.c.result_json,
        submissions_table.c.error_text,
    ).order_by(submissions_table.c.id.desc())
    with engine.begin() as conn:
        rows = conn.execute(stmt).mappings().all()
    data = []
    for r in rows:
        data.append(
            {
                "id": r["id"],
                "created_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(int(r["created_at"]))),
                "username": r["username"],
                "ip_address": r["ip_address"],
                "user_agent": r["user_agent"],
                "payload": json.loads(r["payload_json"]),
                "result": json.loads(r["result_json"]) if r["result_json"] else None,
                "error": r["error_text"],
            }
        )
    return JSONResponse(data)


@app.get("/debug-routes")
def debug_routes():
    return {"version": APP_VERSION, "routes": sorted([getattr(route, "path", "") for route in app.routes])}

@app.get("/health")
def health():
    return {"ok": True, "version": APP_VERSION}
