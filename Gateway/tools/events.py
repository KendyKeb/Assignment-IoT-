"""Inspect, filter and acknowledge N06 event history from the command line.

From root:
  python -m Gateway.tools.events list --status unverified --unacknowledged
  python -m Gateway.tools.events ack --event-id door-evt-001
"""
import argparse
import json

from Gateway.app.storage.database import Database
from Gateway.config.runtime import database_path, get_settings


def main() -> int:
    parser = argparse.ArgumentParser(description="BTL IoT event history")
    subs = parser.add_subparsers(dest="action", required=True)
    listing = subs.add_parser("list", help="Filter recent events")
    listing.add_argument("--event", help="Event name such as door_triggered")
    listing.add_argument("--status", help="Identity status such as unverified")
    listing.add_argument("--unacknowledged", action="store_true")
    listing.add_argument("--limit", type=int, default=50)
    ack = subs.add_parser("ack", help="Mark an event as reviewed")
    ack.add_argument("--event-id", required=True)
    args = parser.parse_args()

    db = Database(database_path(get_settings(require_password=False)))
    db.initialize()
    if args.action == "list":
        rows = db.list_events(
            event_type=args.event, identity_status=args.status,
            acknowledged=False if args.unacknowledged else None,
            limit=args.limit,
        )
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return 0
    changed = db.acknowledge_event(args.event_id)
    print(json.dumps({"event_id": args.event_id, "acknowledged_now": changed}))
    return 0 if changed else 1


if __name__ == "__main__":
    raise SystemExit(main())
