"""Keep the latest person photo for the local dashboard until someone marks it seen."""
import base64
from datetime import datetime, timezone
import json
import logging
import os

from Gateway.config.runtime import ROOT

PREVIEW_FILE = ROOT / "Gateway/data/camera-preview.json"


def read_preview() -> dict:
    try:
        data = json.loads(PREVIEW_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        data = {"status": "waiting"}
    if not isinstance(data, dict):
        raise ValueError("Invalid camera preview")
    if data.get("image") and data.get("people") and isinstance(data.get("captured_at"), str):
        return data
    if data.get("status") in {"known", "unverified"}:
        data.update(status="waiting", reason="")
    return {**data, "image": None, "people": [], "captured_at": None}


def dismiss_preview(captured_at: str) -> bool:
    """Hide the photo taken at captured_at; a newer photo stays. Returns False if it changed."""
    data = read_preview()
    if data["captured_at"] != captured_at:
        return False
    # shortcut: a photo saved between this read and the write below is lost; fine for one demo laptop.
    _write({**data, "image": None, "people": [], "captured_at": None})
    return True


def _write(data: dict) -> None:
    PREVIEW_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = PREVIEW_FILE.with_suffix(".tmp")
    try:
        temporary.write_text(json.dumps(data), encoding="utf-8")
        os.replace(temporary, PREVIEW_FILE)
    finally:
        temporary.unlink(missing_ok=True)


def publish_preview(frame, status: str, reason: str = "", people=None) -> None:
    try:
        if frame is not None and people:
            import cv2
            height, width = frame.shape[:2]
            scale = min(1, 960 / width, 720 / height)
            resized = cv2.resize(frame, (round(width * scale), round(height * scale)))
            for index, person in enumerate(people, start=1):
                x1, y1, x2, y2 = [round(value * scale) for value in person["box"]]
                color = (65, 175, 65) if person["status"] == "known" else (40, 145, 235)
                cv2.rectangle(resized, (x1, y1), (x2, y2), color, 2)
                cv2.putText(resized, f'{index}: {person["status"]}', (x1, max(18, y1 - 8)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)
            ok, jpeg = cv2.imencode(".jpg", resized, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if not ok:
                return
            data = {"image": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii"),
                    "people": people, "captured_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds")}
        else:
            try:
                last = read_preview()
            except (OSError, ValueError):
                last = {}
            data = {key: last.get(key) for key in ("image", "people", "captured_at")}
        data.update(status=status, reason=reason)
        _write(data)
    except Exception:
        logging.getLogger(__name__).exception("Cannot update local camera preview")
