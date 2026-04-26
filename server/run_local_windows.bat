@echo off
set APP_SECRET_KEY=local-dev-secret-change-me
set COOKIE_SECURE=false
uvicorn main:app --host 127.0.0.1 --port 8000
