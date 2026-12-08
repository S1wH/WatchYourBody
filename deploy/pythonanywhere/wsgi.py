"""WSGI entry point for PythonAnywhere's free (WSGI-only) web app.

Usage on PythonAnywhere
-----------------------
1. Put the project in /home/<user>/WatchYourBody.
2. Install the backend requirements plus a2wsgi:
       pip install --user -r backend/requirements.txt a2wsgi
3. In the Web tab, edit the WSGI configuration file and add:

       import sys
       sys.path.insert(0, "/home/<user>/WatchYourBody/deploy/pythonanywhere")
       from wsgi import application

4. Reload the web app.

The adapter lets FastAPI (ASGI) run on a WSGI-only host. It is slower than
uvicorn, but perfectly fine for a single-user tracker.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault(
    "WYB_DB_PATH",
    str(PROJECT_ROOT / "backend" / "data" / "watchyourbody.db"),
)

from a2wsgi import ASGIMiddleware  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402

# A WSGI server does not send the ASGI lifespan event, so create the schema
# explicitly instead of relying on FastAPI's startup hook.
init_db()

application = ASGIMiddleware(app)
