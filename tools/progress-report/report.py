#!/usr/bin/env python3
"""Create, validate, rebuild, list, and serve local Next Pitch progress reports."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import tempfile
import threading
import unicodedata
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
MASTER = ROOT / "templates/progress-reports/_master"
REPORTS = ROOT / "reports/progress"
SCHEMA = json.loads(Path(__file__).with_name("report.schema.json").read_text(encoding="utf-8"))
MAX_BYTES = 1_048_576


def validate(value, schema=None, location="report"):
    """Validate the types and bounds used by the bundled JSON Schema (no dependencies)."""
    schema = SCHEMA if schema is None else schema
    expected = schema.get("type")
    types = {"object": dict, "array": list, "string": str, "integer": int}
    if expected and (not isinstance(value, types[expected]) or expected == "integer" and isinstance(value, bool)):
        raise ValueError(f"{location} must be {expected}")
    if "const" in schema and value != schema["const"]:
        raise ValueError(f"Unsupported {location}: {value!r}")
    if expected == "object":
        properties = schema["properties"]
        for key in schema.get("required", []):
            if key not in value:
                raise ValueError(f"Missing {location}.{key}")
        if schema.get("additionalProperties") is False and value.keys() - properties.keys():
            raise ValueError(f"Unknown fields in {location}: {sorted(value.keys() - properties.keys())}")
        for key, item in value.items():
            if key in properties:
                validate(item, properties[key], f"{location}.{key}")
    elif expected in ("string", "array"):
        lower = schema.get("minLength" if expected == "string" else "minItems", 0)
        upper = schema.get("maxLength" if expected == "string" else "maxItems", MAX_BYTES)
        if not lower <= len(value) <= upper:
            raise ValueError(f"Invalid length for {location}: expected {lower}–{upper}")
        if expected == "array":
            for i, item in enumerate(value):
                validate(item, schema["items"], f"{location}[{i}]")
    return value


def blank(name):
    data = {key: "" for key, spec in SCHEMA["properties"].items() if spec["type"] == "string"}
    data.update(schema_version=2, athlete=name, coach="Tim Linquist")
    data.update(priorities=[["", "", ""]], plan=[["", ""]], outcomes=[["", "", ""]],
                highlights=[{"label": "", "title": "", "text": ""}])
    return data


def read(folder):
    return validate(json.loads((folder / "report.json").read_text(encoding="utf-8")))


def revision(folder):
    return hashlib.sha256((folder / "report.json").read_bytes()).hexdigest()


def atomic(path, text):
    """Replace a single file atomically in its own directory."""
    temp = None
    try:
        with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as handle:
            temp = Path(handle.name)
            handle.write(text)
        temp.replace(path)
    finally:
        if temp and temp.exists():
            temp.unlink()


def render(data):
    validate(data)
    markup = (MASTER / "index.html").read_text(encoding="utf-8")
    script = (MASTER / "app.js").read_text(encoding="utf-8").replace(
        "__WORDMARK__", (MASTER / "wordmark.svg").read_text(encoding="utf-8"))
    markup = markup.replace("__STYLE__", (MASTER / "style.css").read_text(encoding="utf-8"))
    markup = markup.replace("__SCRIPT__", script)
    # A report string must never terminate the JSON script element.
    return markup.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"))


def rebuild(folder):
    atomic(folder / "index.html", render(read(folder)))


def slug(value):
    plain = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    result = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")
    if not result:
        raise ValueError("Use a nonempty athlete or period ID with letters or numbers")
    return result


def create(name, source, folder, *, period_id=None, drive_folder_id=None, progress_folder_id=None):
    if not name.strip():
        raise ValueError("Athlete name is required")
    data = validate(json.loads(source.read_text(encoding="utf-8"))) if source else blank(name)
    data["athlete"] = name
    html = render(data)
    # No force flag: a new period must not overwrite an earlier report.
    folder.mkdir(parents=True, exist_ok=False)
    atomic(folder / "report.json", json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    atomic(folder / "index.html", html)
    meta = {"athlete": name, "period_id": period_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "drive_athlete_folder_id": drive_folder_id,
            "drive_progress_folder_id": progress_folder_id}
    atomic(folder / "athlete.json", json.dumps(meta, indent=2, ensure_ascii=False) + "\n")


def make_server(folder, port):
    # Rebuild from disk so reopening never shows an obsolete HTML snapshot.
    rebuild(folder)
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def respond(self, code, body, kind="application/json"):
            raw = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(raw)

        def local(self):
            expected = f"127.0.0.1:{self.server.server_port}"
            return (self.headers.get("Host") == expected and
                    self.headers.get("Origin", f"http://{expected}") == f"http://{expected}")

        def do_GET(self):
            if not self.local():
                return self.respond(403, {"error": "Local origin required"})
            path = urlparse(self.path).path
            try:
                with lock:
                    if path == "/api/report":
                        return self.respond(200, {"data": read(folder), "revision": revision(folder)})
                    if path in ("/", "/index.html"):
                        return self.respond(200, (folder / "index.html").read_bytes(), "text/html; charset=utf-8")
                self.respond(404, {"error": "Not found"})
            except (ValueError, OSError):
                self.respond(500, {"error": "Cannot read report; check the local report files"})

        def do_POST(self):
            if not self.local():
                return self.respond(403, {"error": "Local origin required"})
            if urlparse(self.path).path != "/api/report":
                return self.respond(404, {"error": "Not found"})
            if self.headers.get_content_type() != "application/json":
                return self.respond(415, {"error": "Expected application/json"})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= MAX_BYTES:
                    return self.respond(413, {"error": "Invalid payload size"})
                payload = validate(json.loads(self.rfile.read(size)))
                # Render first; a template error must not overwrite the saved source.
                html = render(payload)
            except (ValueError, UnicodeError) as exc:
                return self.respond(400, {"error": str(exc)})
            except OSError:
                return self.respond(500, {"error": "Cannot read the report template"})
            try:
                with lock:
                    if self.headers.get("If-Match") != revision(folder):
                        return self.respond(409, {"error": "Report changed in another window"})
                    atomic(folder / "report.json", json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
                    atomic(folder / "index.html", html)
                    self.respond(200, {"revision": revision(folder)})
            except OSError:
                self.respond(500, {"error": "Disk write failed; export your edits before reloading"})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def server(folder, port):
    http = make_server(folder, port)
    print(f"Preview: http://127.0.0.1:{http.server_port}/index.html", flush=True)
    print(f"Data: {folder / 'report.json'}", flush=True)
    try:
        http.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        http.server_close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    create_parser = sub.add_parser("create")
    create_parser.add_argument("--athlete", required=True)
    create_parser.add_argument("--data", type=Path, help="Approved schema-v2 report data; omit for a blank report")
    create_parser.add_argument("--period-id", help="Stable period ID, such as 2027-01; required without --output")
    create_parser.add_argument("--output", type=Path, help="Override reports/progress/<athlete>/<period>")
    create_parser.add_argument("--drive-folder-id", help="Verified athlete folder ID; stored locally only")
    create_parser.add_argument("--progress-folder-id", help="Verified progress report subfolder ID")
    for command in ("rebuild", "serve", "validate"):
        child = sub.add_parser(command)
        child.add_argument("--report", type=Path, required=True)
        if command == "serve":
            child.add_argument("--port", type=int, default=8766, help="Use 0 to choose an available port")
    listing = sub.add_parser("list")
    listing.add_argument("--root", type=Path, default=REPORTS)
    args = parser.parse_args()
    try:
        if args.command == "create":
            if not args.output and not args.period_id:
                parser.error("create requires --period-id or --output")
            folder = args.output or REPORTS / slug(args.athlete) / slug(args.period_id)
            create(args.athlete, args.data, folder.resolve(), period_id=args.period_id,
                   drive_folder_id=args.drive_folder_id, progress_folder_id=args.progress_folder_id)
            print(folder.resolve() / "index.html")
        elif args.command == "rebuild":
            rebuild(args.report.resolve())
        elif args.command == "validate":
            read(args.report.resolve())
            print("Report data is valid (schema v2)")
        elif args.command == "serve":
            server(args.report.resolve(), args.port)
        else:
            for path in sorted(args.root.rglob("report.json")):
                print(f"{read(path.parent)['athlete']}: {path.parent}")
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
