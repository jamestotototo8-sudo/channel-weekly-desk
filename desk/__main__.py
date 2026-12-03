"""Run the dashboard: python -m desk [--db desk.sqlite3] [--port 8000] [--reset]

On first start the real sample and the illustrative plan are loaded into the database.
"""
import argparse
from pathlib import Path

import uvicorn

from .api import create_app


def main() -> None:
    p = argparse.ArgumentParser(description="channel-weekly-desk dashboard")
    p.add_argument("--db", default="desk.sqlite3", help="SQLite file (created and filled on first run)")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--reset", action="store_true", help="delete the database and reload the sample")
    args = p.parse_args()
    if args.reset and Path(args.db).exists():
        Path(args.db).unlink()
    app = create_app(args.db)
    print(f"open http://{args.host}:{args.port}/")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
