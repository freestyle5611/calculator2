Private MU BK Decoder Website
=============================

This is a server-side website version of your calculator.

For free public hosting, use the detailed instructions in:

  README_RENDER_SUPABASE.txt

Main protection model
---------------------
The browser receives only:
- HTML form
- CSS styling
- JavaScript that sends form inputs to /api/calculate
- final results

The browser does NOT receive:
- secret_engine.py
- damage formulas
- defense formulas
- search logic
- formula constants inside the backend engine

Accounts included as requested
------------------------------
Admin:
  username: admin
  password: adminut2

User:
  username: gecata
  password: kickbox

For public use, the admin password is set to adminut2 by default; change it in Render environment variables before sharing publicly.

Run locally
-----------
Windows:

   cd server
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   set APP_SECRET_KEY=local-dev-secret-change-me
   set COOKIE_SECURE=false
   uvicorn main:app --host 127.0.0.1 --port 8000

Open:

   http://127.0.0.1:8000

Admin page
----------
After logging in as admin, open:

   http://127.0.0.1:8000/admin

Database
--------
Local testing uses SQLite unless DATABASE_URL is set.
Production should use Supabase Postgres with DATABASE_URL.

Security guarantee explanation
------------------------------
This protects the actual formula code because the formula engine is never sent to the user.
Only the backend server has secret_engine.py.

No software can honestly guarantee that a user can never approximate behavior by repeatedly entering many inputs and studying outputs. To reduce that risk, this website includes login, rate limiting, and full admin logging.
