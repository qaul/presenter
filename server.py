#!/usr/bin/env python3
"""Local web server for the slideshow. Usage: python3 server.py [port]

Web pages that forbid being embedded are fetched through a built-in proxy. Each
proxied site gets its own local origin, so that its absolute paths keep working:
    https://example.com/page  ->  http://example.com.https.localhost:8000/page
Browsers resolve *.localhost to this computer. Only sites used in the slides are
proxied, and the server only listens on the loopback interface.
"""
import http.client
import json
import re
import sys
import time
import urllib.error
import urllib.request
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent
DEFAULT_PORTS = {"http": 80, "https": 443}
PROXY_HOST = re.compile(r"(.+)\.(https?)(?:-(\d+))?\.localhost")
# Headers that only concern a single connection, or that the proxy sets itself.
SKIP_REQUEST = {"host", "connection", "keep-alive", "proxy-connection", "te",
                "trailer", "transfer-encoding", "upgrade", "content-length"}
SKIP_RESPONSE = {"connection", "keep-alive", "proxy-connection", "trailer",
                 "transfer-encoding", "upgrade", "x-frame-options"}

# Origins the proxy may fetch: slides (or their redirect targets) denying iframes.
proxied_origins = set()
# Slide URL -> proxied URL. Remembered, so a slow site is not checked every round.
proxied_urls = {}

# Open connections for reuse, as (time, connection) per origin. Pages made of many
# small files would otherwise spend most of their loading time on TLS handshakes.
idle_connections = {}
IDLE_SECONDS = 15


def take_idle_connection(origin):
    idle = idle_connections.setdefault(origin, [])
    while True:
        try:
            since, connection = idle.pop()  # atomic, handlers run in threads
        except IndexError:
            return None
        if time.monotonic() - since < IDLE_SECONDS:
            return connection
        connection.close()


def fetch(origin, *request):
    """Send a request and return (connection, response)."""
    scheme, host, port = origin
    while True:
        reused = take_idle_connection(origin)
        connect = http.client.HTTPSConnection if scheme == "https" else http.client.HTTPConnection
        connection = reused or connect(host, port, timeout=30)
        try:
            connection.request(*request)
            return connection, connection.getresponse()
        except BaseException as error:
            connection.close()
            # The site may have closed an idle connection: try the next one.
            if not (reused and isinstance(error, ConnectionError)):
                raise


def get_origin(url):
    """Return (scheme, host, port) of a web URL, or raise ValueError."""
    parts = urlsplit(url)
    if parts.scheme not in DEFAULT_PORTS or not parts.hostname:
        raise ValueError(f"not a web URL: {url}")
    host = parts.hostname.encode("idna").decode()
    return parts.scheme, host, parts.port or DEFAULT_PORTS[parts.scheme]


def slide_origins():
    origins = set()
    for file in (ROOT / "slides").glob("*.md"):
        text = file.read_text("utf-8-sig", errors="replace")
        for url in re.findall(r"\]\(\s*<?(https?://[^\s>)]+)", text, re.IGNORECASE):
            try:
                origins.add(get_origin(url))
            except ValueError:
                pass
    return origins


def csp_directives(policy):
    return [d.strip() for d in policy.split(";") if d.strip()]


def is_frame_ancestors(directive):
    return directive.split()[0].lower() == "frame-ancestors"


def denies_framing(headers):
    policies = ",".join(headers.get_all("Content-Security-Policy", [])).split(",")
    ancestors = [d.lower().split()[1:] for p in policies for d in csp_directives(p)
                 if is_frame_ancestors(d)]
    if ancestors:  # browsers then ignore X-Frame-Options
        return any(not {"*", "http:"} & set(sources) for sources in ancestors)
    options = ",".join(headers.get_all("X-Frame-Options", [])).lower().split(",")
    return any(o.strip() in ("deny", "sameorigin") for o in options)


class Handler(SimpleHTTPRequestHandler):
    def handle_request(self):
        host = re.sub(r":\d+$", "", self.headers.get("Host", "")).lower()
        if match := PROXY_HOST.fullmatch(host):
            name, scheme, port = match.groups()
            self.proxy((scheme, name, int(port or DEFAULT_PORTS[scheme])))
        elif host not in ("localhost", "127.0.0.1"):
            # Other names pointing here are foreign websites (DNS rebinding).
            self.send_error(403, "Only accessible via localhost")
        elif self.command == "HEAD":
            super().do_HEAD()
        elif self.command != "GET":
            self.send_error(501, "Unsupported method")
        elif self.path.split("?")[0] == "/slides.json":
            self.send_slides()
        elif self.path.split("?")[0] == "/frame.json":
            self.send_frame()
        else:
            super().do_GET()

    do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = handle_request

    def local_origin(self, origin):
        scheme, host, port = origin
        suffix = "" if port == DEFAULT_PORTS[scheme] else f"-{port}"
        return f"http://{host}.{scheme}{suffix}.localhost:{self.server.server_port}"

    def local_url(self, url):
        """Translate a URL to the proxy, if its site is proxied."""
        try:
            origin = get_origin(url)
        except ValueError:
            return url  # relative
        if origin not in proxied_origins:
            return url
        parts = urlsplit(url)
        return self.local_origin(origin) + parts._replace(scheme="", netloc="").geturl()

    def send_frame(self):
        """Tell which URL to embed for a slide: the original or a proxied one."""
        url = parse_qs(urlsplit(self.path).query).get("url", [""])[0]
        try:
            allowed = get_origin(url) in slide_origins()
        except ValueError:
            allowed = False
        if not allowed:
            self.send_error(403, "Not the URL of a slide")
            return
        if url in proxied_urls:
            self.send_json({"url": proxied_urls[url]})
            return
        frame = url
        try:
            request = urllib.request.Request(
                url, headers={"User-Agent": self.headers.get("User-Agent", "Mozilla/5.0")})
            try:
                response = urllib.request.urlopen(request, timeout=5)
            except urllib.error.HTTPError as error:
                response = error  # error pages have headers too
            with response:
                if denies_framing(response.headers):
                    final = response.geturl()  # after redirects
                    proxied_origins.add(get_origin(final))
                    frame = self.local_url(final)
                    fragment = urlsplit(url).fragment
                    if fragment and "#" not in frame:
                        frame += "#" + fragment
                    proxied_urls[url] = frame
        except (OSError, ValueError, http.client.HTTPException) as error:
            self.log_error("Could not check %s: %s", url, error)
        self.send_json({"url": frame})

    def proxy(self, origin):
        if origin not in proxied_origins:
            self.send_error(403, "Not a proxied site")
            return
        scheme, host, port = origin
        netloc = host if port == DEFAULT_PORTS[scheme] else f"{host}:{port}"
        headers = {"Host": netloc}
        for name, value in self.headers.items():
            if name.lower() in ("origin", "referer"):
                value = value.replace(self.local_origin(origin), f"{scheme}://{netloc}")
            if name.lower() not in SKIP_REQUEST:
                headers[name] = value
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None

        try:
            connection, response = fetch(origin, self.command, self.path, body, headers)
        except (OSError, ValueError, http.client.HTTPException) as error:
            self.log_error("Could not fetch %s%s: %s", netloc, self.path, error)
            self.send_response_only(502, "Could not fetch the page")
            self.send_header("Refresh", "10")  # the slideshow keeps pages open: retry
            self.end_headers()
            return
        reusable = False
        try:
            self.send_response_only(response.status, response.reason)
            for name, value in response.getheaders():
                self.forward_header(name, value)
            super().end_headers()  # keep the caching headers of the site
            while chunk := response.read1(65536):
                self.wfile.write(chunk)
            response.read()  # marks the response as finished
            reusable = connection.sock is not None
        except (OSError, http.client.HTTPException) as error:
            # Either side hung up, e.g. because the slide is over.
            self.close_connection = True
            if not isinstance(error, ConnectionError):
                self.log_error("Proxying %s failed: %s", netloc, error)
        finally:
            if reusable:
                idle_connections[origin].append((time.monotonic(), connection))
            else:
                connection.close()

    def forward_header(self, name, value):
        key = name.lower()
        if key in SKIP_RESPONSE:
            return
        if key == "content-security-policy":
            policies = ("; ".join(d for d in csp_directives(p) if not is_frame_ancestors(d))
                        for p in value.split(","))
            value = ", ".join(p for p in policies if p)
            if not value:
                return
        elif key == "location":
            value = self.local_url(value)
        elif key == "set-cookie":
            value = re.sub(r";\s*domain=[^;]*", "", value, flags=re.IGNORECASE)
        self.send_header(name, value)

    def send_slides(self):
        slides = [
            {"name": f.name, "content": f.read_text("utf-8-sig", errors="replace")}
            for f in (ROOT / "slides").glob("*.md")
        ]
        self.send_json(slides)

    def send_json(self, data):
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self):
        # Always revalidate, so edited slides and images show up.
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_request(self, *args):
        pass  # only log errors


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    server = ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=ROOT))
    print(f"Slideshow running at http://localhost:{port}/  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
