"""Print rows from the local SQLite database. From root: python -m Gateway.tools.inspect_db"""
import argparse
import json

from Gateway.app.storage.database import Database
from Gateway.config.runtime import database_path, get_settings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--table", choices=["devices", "device_health", "telemetry", "commands", "events", "cloud_outbox", "ai_jobs"], default="telemetry")
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()
    settings = get_settings(require_password=False)
    db = Database(database_path(settings))
    db.initialize()
    rows = (db.device_health(settings["gateway"].get("device_online_timeout_seconds", 90))
            if args.table == "device_health" else db.recent(args.table, args.limit))
    for row in rows:
        print(json.dumps(row, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
