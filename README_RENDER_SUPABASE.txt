Private MU BK Decoder Website - Render + Supabase Free Setup
===========================================================

What this version does
----------------------
This package is ready for the free setup I recommend:

  Website/API hosting: Render
  Saved inputs/results database: Supabase Postgres

The user's browser receives only the website interface and returned results.
The formulas/search logic stay only on the backend in:

  server/secret_engine.py

Do not send the server folder or GitHub repository to your friend. Give only the live website URL.

Included accounts
-----------------
Admin account:
  username: admin
  password: adminut2

Friend account:
  username: gecata
  password: kickbox

For public use, the admin password is set to adminut2 by default; change it in Render environment variables before sharing publicly.
The code supports these variables:

  ADMIN_USERNAME=admin
  ADMIN_PASSWORD=adminut2
  USER_USERNAME=gecata
  USER_PASSWORD=kickbox

How saved inputs work
---------------------
Every calculation attempt is saved to the database with:

  submission id
  timestamp
  username
  IP address
  browser user agent
  full submitted input JSON
  result JSON, or error

Admin page:

  /admin

Export all saved submissions:

  /admin/export.json

Local testing first
-------------------
From the package folder:

Windows:

  cd server
  python -m venv venv
  venv\Scripts\activate
  pip install -r requirements.txt
  set APP_SECRET_KEY=local-dev-secret-change-me
  set COOKIE_SECURE=false
  uvicorn main:app --host 127.0.0.1 --port 8000

Mac/Linux:

  cd server
  python3 -m venv venv
  source venv/bin/activate
  pip install -r requirements.txt
  export APP_SECRET_KEY=local-dev-secret-change-me
  export COOKIE_SECURE=false
  uvicorn main:app --host 127.0.0.1 --port 8000

Open:

  http://127.0.0.1:8000

If DATABASE_URL is not set, local testing uses SQLite:

  server/calculator.sqlite3

Supabase setup
--------------
1. Create a free Supabase project.
2. Go to Project Settings / Database / Connection string.
3. Copy the Postgres connection string.
4. Use the transaction pooler connection if available, usually port 6543.
5. Replace [YOUR-PASSWORD] with your actual database password.

Your DATABASE_URL should look similar to:

  postgresql://postgres.PROJECTREF:PASSWORD@aws-0-REGION.pooler.supabase.com:6543/postgres

or:

  postgres://postgres.PROJECTREF:PASSWORD@aws-0-REGION.pooler.supabase.com:6543/postgres

This app accepts both postgres:// and postgresql:// and converts them internally for SQLAlchemy.

Render setup - manual method
----------------------------
1. Put this package into a private GitHub repository.
2. On Render, create a new Web Service from that repository.
3. Use these settings:

  Runtime / Language: Python
  Build Command:     cd server && pip install -r requirements.txt
  Start Command:     cd server && uvicorn main:app --host 0.0.0.0 --port $PORT

4. Add these Render environment variables:

  APP_SECRET_KEY=generate-a-long-random-secret
  DATABASE_URL=your-supabase-connection-string
  COOKIE_SECURE=auto
  SESSION_SECONDS=43200
  RATE_LIMIT_PER_MINUTE=20
  ADMIN_USERNAME=admin
  ADMIN_PASSWORD=adminut2
  USER_USERNAME=gecata
  USER_PASSWORD=kickbox

5. Deploy.
6. Open your Render URL, for example:

  https://your-app-name.onrender.com

7. Your friend logs in with:

  gecata / kickbox

8. You log in with:

  admin / adminut2

Render setup - optional blueprint method
----------------------------------------
A render.yaml file is included at the package root.
If Render detects it, it can prefill the web service settings.
You still need to manually add DATABASE_URL because it is a secret.

Security explanation
--------------------
The actual formulas are not sent to the browser. The frontend JavaScript only sends the form inputs to /api/calculate and displays the returned result.

This protects the formula code from being extracted from the website frontend. No system can honestly guarantee that a person cannot approximate behavior by making many input/output tests. To reduce that risk, this package includes login, rate limiting, server-side calculation, and admin logging.

Recommended production changes
------------------------------
Before giving the link to anyone:

  Change ADMIN_PASSWORD.
  Use a long APP_SECRET_KEY.
  Keep your GitHub repository private.
  Never upload secret_engine.py to a public repo.
  Keep DATABASE_URL secret.
  Lower RATE_LIMIT_PER_MINUTE if you want stricter anti-testing protection.
  Regularly export /admin/export.json if the logs matter.

Troubleshooting
---------------
If login loops or cookies do not stick:
  Set COOKIE_SECURE=auto on Render.
  For local testing, use COOKIE_SECURE=false.

If saved inputs disappear:
  Confirm Render has DATABASE_URL set.
  Confirm the app is not only using local SQLite.

If database connection fails:
  Re-copy the Supabase connection string.
  Make sure [YOUR-PASSWORD] is replaced.
  Make sure special password characters are URL-encoded if needed.
