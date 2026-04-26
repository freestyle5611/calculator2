#!/usr/bin/env bash
export APP_SECRET_KEY="local-dev-secret-change-me"
export COOKIE_SECURE="false"
uvicorn main:app --host 127.0.0.1 --port 8000
