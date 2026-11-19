"""Local saved-results viewer. No model calls, payment actions or raw PDF routes."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from review_data import ReviewStore, ViewError


def handler_for(store):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass  # Do not log query strings, document names or record contents.

        def send(self, status, body, content_type):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def json(self, status, value):
            self.send(status, json.dumps(value, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def do_GET(self):
            parsed = urlsplit(self.path)
            try:
                if parsed.path == "/":
                    self.send(200, (Path(__file__).parent / "index.html").read_bytes(), "text/html; charset=utf-8")
                elif parsed.path == "/api/reviews":
                    self.json(200, store.public())
                elif parsed.path == "/api/source":
                    query = parse_qs(parsed.query)
                    if set(query) != {"report", "row", "role"} or any(len(value) != 1 for value in query.values()):
                        raise ViewError("Select a source from the current claim.")
                    self.json(200, store.preview(query["report"][0], query["row"][0], query["role"][0]))
                elif parsed.path == "/api/reference":
                    query = parse_qs(parsed.query)
                    if set(query) != {"report", "row", "kind"} or any(len(value) != 1 for value in query.values()):
                        raise ViewError("Select a reference from the current claim.")
                    self.json(200, store.reference(query["report"][0], query["row"][0], query["kind"][0]))
                else:
                    self.json(404, {"error": "This route is not available."})
            except ViewError as error:
                self.json(409, {"error": str(error)})
            except Exception:
                self.json(500, {"error": "The saved review or source could not be opened safely."})

        def do_POST(self):
            self.json(405, {"error": "This viewer does not change reviews or approve payments."})

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path)
    parser.add_argument("--data", type=Path, default=Path("development/data-pack"))
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=15500)
    args = parser.parse_args()
    store = ReviewStore(Path.cwd(), args.data, args.results)
    try:
        public = store.public()
        server = ThreadingHTTPServer((args.host, args.port), handler_for(store))
    except ViewError as error:
        parser.exit(1, str(error) + "\n")
    except OSError:
        parser.exit(1, "Could not start the viewer. Try --port 15501 if the port is already in use.\n")
    print("Wayfarer review queue: http://" + args.host + ":" + str(args.port), flush=True)
    print("Saved report:", public["report_filename"], flush=True)
    print(f"Loaded {len({row['claim_id'] for row in public['rows']})} distinct claims and {len(public['rows'])} saved reviews.", flush=True)
    print("Open this port in Coder. No model calls or payment actions. Ctrl+C stops the viewer.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
