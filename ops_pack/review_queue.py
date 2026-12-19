"""Local, synthetic document review desk. Run with python -m ops_pack.review_queue."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit
import mimetypes

from . import core

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "review-ui" / "dist"
SUMMARY = """SELECT count(*) AS received,
    count(CASE WHEN duplicate_of IS NOT NULL THEN 1 END) AS duplicates,
    count(CASE WHEN routed_by = 'fallback' THEN 1 END) AS triage
FROM requests"""


def intake(db):
    events = json.loads((ROOT / "fixtures/requests.json").read_text())
    wanted = {("chat", "c1"), ("email", "m7"), ("email", "m8")}
    result = core.ingest(db, [e for e in events if (e["source"], e["external_id"]) in wanted])
    core.enrich(db)
    core.route(db)
    return result


def correction(db):
    events = json.loads((ROOT / "fixtures/requests.json").read_text())
    original = next(e for e in events if (e["source"], e["external_id"]) == ("email", "m8"))
    return core.ingest(db, [dict(original, amount=3500,
                                 body="Correction: the disputed charge was 3,500 EUR.")])


def snapshot(db):
    rows = db.execute("""SELECT id, subject, body, currency, owner, status, team, rule, reason, routed_by,
        (SELECT count(*) FROM requests AS copies WHERE copies.duplicate_of = r.id) AS copies
        FROM requests AS r WHERE duplicate_of IS NULL ORDER BY (routed_by='fallback') DESC, id""")
    return {"items": [dict(r) for r in rows], "summary": dict(db.execute(SUMMARY).fetchone()),
            "query": SUMMARY, "conflicts": [
                {"id": c["request_id"], "changes": json.loads(c["changes"])}
                for c in db.execute("SELECT * FROM intake_conflicts ORDER BY request_id, changes")
            ]}


def assign(db, fields):
    if set(fields) != {"id", "team"} or not isinstance(fields["id"], str) or fields["team"] not in core.TEAMS:
        return {"ok": False, "error": "Choose a valid team for a triage item."}
    return core.apply_classification(db, fields["id"], {
        "team": fields["team"], "confidence": 1, "reason": "Assigned by demo reviewer"
    })


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body, content_type="application/json"):
        if content_type == "application/json":
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/queue":
            return self.reply(200, snapshot(self.server.db))
        target = (DIST / ("index.html" if path == "/" else path.lstrip("/"))).resolve()
        if not target.is_relative_to(DIST) or not target.is_file():
            return self.reply(404, {"error": "Resource unavailable"})
        self.reply(200, target.read_bytes(), mimetypes.guess_type(target.name)[0] or "application/octet-stream")

    def do_POST(self):
        if self.path not in ("/api/assign", "/api/intake", "/api/correction"):
            return self.reply(404, {"error": "Unknown action"})
        expected = f"http://127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host") != expected[7:] or self.headers.get("Origin", expected) != expected:
            return self.reply(403, {"error": "Use the local review desk"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 2048 or self.headers.get_content_type() != "application/json":
                raise ValueError
            fields = json.loads(self.rfile.read(size))
            if not isinstance(fields, dict):
                raise ValueError
        except (ValueError, UnicodeError):
            return self.reply(400, {"error": "Expected a small JSON object"})
        if self.path in ("/api/intake", "/api/correction"):
            if fields:
                return self.reply(400, {"error": "Only the built-in examples can be imported"})
            action = intake if self.path == "/api/intake" else correction
            return self.reply(200, action(self.server.db))
        result = assign(self.server.db, fields)
        self.reply(200 if result["ok"] else 409, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", default=":memory:", help="Optional SQLite file for a persistent demo")
    args = parser.parse_args()
    if not (DIST / "index.html").is_file():
        parser.exit(1, "Build the frontend first: cd review-ui && npm ci && npm run build\n")
    with HTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.db = core.connect(args.db)
        reference = json.loads((ROOT / "fixtures/reference.json").read_text())
        core.load_reference(server.db, reference["vendors"], reference["people"])
        intake(server.db)
        print(f"Review queue at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.db.close()


if __name__ == "__main__":
    main()
