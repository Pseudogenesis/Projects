"""
mitmproxy addon for capturing Furbo 3 app <-> cloud traffic.

Run it like this (after setting up the proxy + cert on your Android emulator):

    mitmproxy -s mitm_furbo.py
    # or headless:
    mitmdump -s mitm_furbo.py

What it does:
  - Logs every request/response that looks Furbo-related to captures/ as readable text.
  - Pretty-prints JSON bodies so you can actually read the API.
  - Pulls auth tokens / secrets into secrets.local.json (gitignored) so you can
    reuse them in furbo_client.py WITHOUT pasting them into shared files.

We don't yet know Furbo 3's exact hostnames, so by default this logs ALL flows but
TAGS the interesting ones. Once you see which host the treat-toss call hits, add it
to FURBO_HOST_HINTS to cut the noise.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from mitmproxy import http

CAPTURE_DIR = Path(__file__).parent / "captures"
SECRETS_FILE = Path(__file__).parent / "secrets.local.json"

# Hosts we're confident belong to Furbo/Tomofun. Add real ones here as you discover
# them (e.g. "api.furbo.com", something under tomofun, an AWS/Firebase endpoint...).
FURBO_HOST_HINTS = ("furbo", "tomofun")

# Header names whose VALUES are secrets worth stashing separately.
SECRET_HEADERS = ("authorization", "x-api-key", "x-auth-token", "cookie", "x-token")

# If True, log every host (useful at first). Flip to False once you know the hosts.
LOG_EVERYTHING = True


def _looks_furbo(host: str) -> bool:
    host = (host or "").lower()
    return any(h in host for h in FURBO_HOST_HINTS)


def _pretty(body: bytes) -> str:
    if not body:
        return ""
    try:
        return json.dumps(json.loads(body), indent=2, ensure_ascii=False)
    except Exception:
        try:
            return body.decode("utf-8", "replace")
        except Exception:
            return f"<{len(body)} bytes binary>"


def _stash_secrets(flow: http.HTTPFlow) -> None:
    """Save any auth material to secrets.local.json keyed by host."""
    found = {}
    for name in SECRET_HEADERS:
        if name in flow.request.headers:
            found[name] = flow.request.headers[name]
    if not found:
        return
    data = {}
    if SECRETS_FILE.exists():
        try:
            data = json.loads(SECRETS_FILE.read_text())
        except Exception:
            data = {}
    data.setdefault(flow.request.pretty_host, {}).update(found)
    SECRETS_FILE.write_text(json.dumps(data, indent=2))


class FurboCapture:
    def __init__(self) -> None:
        CAPTURE_DIR.mkdir(exist_ok=True)
        self.logfile = CAPTURE_DIR / f"session-{time.strftime('%Y%m%d-%H%M%S')}.txt"

    def response(self, flow: http.HTTPFlow) -> None:
        host = flow.request.pretty_host
        interesting = _looks_furbo(host)
        if not interesting and not LOG_EVERYTHING:
            return

        tag = "  <<< FURBO >>>" if interesting else ""
        if interesting:
            _stash_secrets(flow)

        lines = [
            "=" * 80,
            f"{flow.request.method} {flow.request.pretty_url}{tag}",
            f"status: {flow.response.status_code if flow.response else '??'}",
            "--- request headers ---",
        ]
        for k, v in flow.request.headers.items():
            # redact secret header values in the readable log; real values go to secrets file
            if k.lower() in SECRET_HEADERS:
                v = v[:12] + "...[redacted, see secrets.local.json]"
            lines.append(f"  {k}: {v}")
        req_body = _pretty(flow.request.content or b"")
        if req_body:
            lines += ["--- request body ---", req_body]
        if flow.response:
            resp_body = _pretty(flow.response.content or b"")
            if resp_body:
                lines += ["--- response body ---", resp_body]
        lines.append("")

        with self.logfile.open("a", encoding="utf-8") as f:
            f.write("\n".join(lines))


addons = [FurboCapture()]
