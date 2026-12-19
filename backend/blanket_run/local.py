"""Local-only HTTP entry point for credential-based sign-in."""

import argparse
import json
import secrets
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from .demo import seed
from .local_auth import LocalAuth
from .photos import LIMIT, LocalPhotos, process_photo
from .profiles import PHOTO_REQUEST_LIMIT
from .routes import dispatch
from .service import Problem, Service, require
from .storage import LocalStore


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8792)
    parser.add_argument("--data", type=Path, default=Path(".blanket-run"))
    args = parser.parse_args()
    args.data.mkdir(parents=True, exist_ok=True)
    secret_path = args.data / "local-secret"
    if not secret_path.exists():
        secret_path.write_bytes(secrets.token_bytes(32))
        secret_path.chmod(0o600)
    store = LocalStore(args.data / "demo.sqlite3")
    photos = LocalPhotos(args.data)
    service = Service(store, photos, secret_path.read_bytes())
    seed(store, include_fixture_profiles=False)
    auth = LocalAuth(store)

    class Handler(BaseHTTPRequestHandler):
        def respond(self, status, body, mime="application/json"):
            if mime == "application/json":
                body = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def run_route(self):
            try:
                url = urlsplit(self.path)
                path = url.path.removeprefix("/api")
                media = re.fullmatch(r"/media/(images/[-a-zA-Z0-9]+/[-a-zA-Z0-9]+\.jpg)", path)
                if media and self.command == "GET":
                    file = args.data / media[1]
                    require(file.is_file(), 404, "Photo not found.")
                    return self.respond(200, file.read_bytes(), "image/jpeg")
                token = self.headers.get("Authorization", "").removeprefix("Bearer ")
                user_id = auth.user(token)
                length = int(self.headers.get("Content-Length", 0))
                require(0 <= length <= LIMIT, 413, "Choose a photo under 5 MB.")
                upload = re.fullmatch(r"/listings/([^/]+)/photo-upload/([^/]+)", path)
                if upload and self.command == "PUT":
                    require(user_id, 401, "Sign in first.")
                    listing = service.listing(service.profile(user_id), upload[1], owner=True)
                    require(listing.get("photo", {}).get("uploadId") == upload[2], 409, "This upload has been replaced.")
                    process_photo(service, upload[1], upload[2], self.rfile.read(length))
                    return self.respond(200, {"status": "ok"})
                maximum = PHOTO_REQUEST_LIMIT if path == "/me/photo" and self.command == "PUT" else 65536
                require(length <= maximum, 413, "Request is too large.")
                body = json.loads(self.rfile.read(length)) if length else {}
                require(isinstance(body, dict), 400, "Expected an object.")
                if self.command == "POST" and path in ("/auth/register", "/auth/sign-in"):
                    auth.throttle("network:" + self.client_address[0], 60)
                    result = auth.register(body) if path.endswith("/register") else auth.sign_in(body)
                elif self.command == "POST" and path == "/auth/sign-out":
                    result = auth.sign_out(token)
                else:
                    result = dispatch(service, user_id, self.command, path, dict(parse_qsl(url.query)), body)
                self.respond(200, result)
            except (ValueError, UnicodeError):
                self.respond(400, {"message": "Invalid request."})
            except Problem as error:
                self.respond(error.status, error.body)

        do_GET = do_POST = do_PATCH = do_PUT = do_DELETE = run_route

    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Blanket Run local API on http://127.0.0.1:{args.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
