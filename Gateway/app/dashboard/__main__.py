"""Serve the live local Gateway dashboard from its SQLite database."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3

from Gateway.app.ai.preview import dismiss_preview, read_preview
from Gateway.app.storage.database import Database
from Gateway.config.runtime import database_path, get_settings


PAGE = Path(__file__).with_name("templates") / "index.html"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    settings = get_settings(require_password=False)
    db = Database(database_path(settings))
    devices = settings["devices"]
    page = PAGE.read_bytes()

    class DashboardHandler(BaseHTTPRequestHandler):
        def respond(self, status: int, media_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", media_type + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def send_json(self, status: int, data: dict) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.respond(status, "application/json", body)

        def do_GET(self) -> None:
            if self.path == "/":
                self.respond(200, "text/html", page)
                return
            if self.path == "/api/camera":
                try:
                    preview = read_preview()
                except (OSError, ValueError):
                    self.send_json(503, {"error": "Cannot read the camera preview."})
                    return
                self.send_json(200, preview)
                return
            if self.path != "/api/dashboard":
                self.send_error(404)
                return
            if not db.path.is_file():
                self.send_json(503, {"error": "Start the Gateway first to create the database."})
                return
            try:
                snapshot = db.dashboard_snapshot(devices["env"], devices["door"])
            except sqlite3.Error as error:
                self.log_error("Cannot read Gateway database: %s", error)
                self.send_json(503, {"error": "Cannot read data from the Gateway."})
                return
            snapshot["device_online_timeout_seconds"] = settings["gateway"]["device_online_timeout_seconds"]
            self.send_json(200, snapshot)

        def do_POST(self) -> None:
            if self.path not in {"/api/enroll", "/api/camera/seen"}:
                self.send_error(404)
                return
            allowed_hosts = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
            if self.headers.get("Host") not in allowed_hosts:
                self.send_error(403)
                return
            origin = self.headers.get("Origin")
            if origin and origin != "http://" + self.headers.get("Host", ""):
                self.send_error(403)
                return
            if self.headers.get_content_type() != "application/json":
                self.send_json(415, {"error": "Expected a JSON body."})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            if not 0 < length <= 8_000_000:
                self.send_json(413, {"error": "The upload is empty or too large."})
                return
            self.connection.settimeout(15)
            if self.path == "/api/camera/seen":
                try:
                    captured_at = json.loads(self.rfile.read(length)).get("captured_at")
                    if not isinstance(captured_at, str):
                        raise ValueError
                    cleared = dismiss_preview(captured_at)
                except (ValueError, AttributeError):
                    self.send_json(400, {"error": "Missing photo timestamp."})
                    return
                except OSError:
                    self.send_json(503, {"error": "Could not hide the photo."})
                    return
                self.send_json(200, {"cleared": cleared})
                return
            try:
                from Gateway.app.dashboard.enrollment import enroll_capture
                body = json.loads(self.rfile.read(length))
                count = enroll_capture(body)
            except (ValueError, UnicodeError) as error:
                self.send_json(400, {"error": str(error)})
                return
            except (ImportError, FileNotFoundError):
                self.send_json(503, {"error": "Install the AI packages and download the models before enrolling faces."})
                return
            except (OSError, RuntimeError):
                self.send_json(503, {"error": "Could not save the face. Check the models and write access to Gateway/data."})
                return
            except Exception:
                self.log_error("Face enrollment failed")
                self.send_json(500, {"error": "Image processing failed. Check the AI models."})
                return
            self.send_json(200, {"count": count})

        def log_request(self, code="-", size="-") -> None:
            if code != 200:
                super().log_request(code, size)

    with ThreadingHTTPServer(("127.0.0.1", args.port), DashboardHandler) as http:
        print(f"Gateway dashboard: http://127.0.0.1:{http.server_port}/", flush=True)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
