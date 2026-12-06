"""Run locally:  python -m backend [--reset] [--port 8000]"""
import argparse
from pathlib import Path

import uvicorn

from .app import create_app
from .config import Settings

p = argparse.ArgumentParser(prog="python -m backend")
p.add_argument("--reset", action="store_true", help="delete and re-seed the demo database")
p.add_argument("--port", type=int, default=8000)
a = p.parse_args()
s = Settings()
if a.reset and Path(s.database).exists():
    Path(s.database).unlink()
print(f"Knowledge platform on http://127.0.0.1:{a.port}  (credentials: see README)")
uvicorn.run(create_app(s), host="127.0.0.1", port=a.port, log_level="warning", access_log=False)
