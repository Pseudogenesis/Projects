"""
Furbo 3 unofficial client -- SKELETON.

This is the frame for your "better app." The method bodies are intentionally stubbed
because the real endpoints are UNKNOWN until you capture them with mitm_furbo.py.

Workflow:
  1. Run the app through mitmproxy, do each action (log in, toss a treat, take a snapshot).
  2. Open the matching captures/session-*.txt, find the request, and fill in the TODOs below.
  3. Replay from here. Once toss_treat() works, you have programmatic control of the device.

Honesty notes baked in:
  - Keep calls gentle. This is your mom's real account; don't poll in tight loops or you
    risk tripping fraud detection / a lockout. Add sleeps, cache tokens, back off on errors.
  - Live VIDEO is almost certainly a separate P2P/UDP tunnel, not an HTTP call you can
    replay here. Snapshots MIGHT be a normal URL; full stream probably isn't. Don't assume.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import requests

TOKENS_FILE = Path(__file__).parent / "tokens.json"


class FurboError(RuntimeError):
    pass


class FurboClient:
    # TODO: fill in from captures. The base URL is whatever host the treat-toss call hits.
    BASE_URL = "https://REPLACE-ME-from-captures"

    def __init__(self, email: str | None = None, password: str | None = None):
        self.email = email
        self.password = password
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "furbo-hack/0.1 (personal use)"
        self.token: str | None = None
        self.device_id: str | None = None
        self._load_tokens()

    # ---------- token persistence so you're not logging in constantly ----------
    def _load_tokens(self) -> None:
        if TOKENS_FILE.exists():
            data = json.loads(TOKENS_FILE.read_text())
            self.token = data.get("token")
            self.device_id = data.get("device_id")

    def _save_tokens(self) -> None:
        TOKENS_FILE.write_text(
            json.dumps({"token": self.token, "device_id": self.device_id}, indent=2)
        )

    def _auth_headers(self) -> dict:
        if not self.token:
            raise FurboError("No token. Call login() or paste one from secrets.local.json.")
        # TODO: confirm the exact header name/format from captures (Bearer? raw? x-token?).
        return {"Authorization": f"Bearer {self.token}"}

    # ---------- the API surface (fill these in) ----------
    def login(self) -> None:
        """TODO: replicate the login request you captured.

        Watch for: is it a custom endpoint, OAuth, AWS Cognito, or Firebase? The response
        gives you a token (maybe + refresh token). Save it with self._save_tokens().
        """
        raise NotImplementedError("Fill in from the login flow in captures/.")

    def list_devices(self) -> list[dict]:
        """TODO: GET the device list; grab the Furbo's device id -> self.device_id."""
        raise NotImplementedError("Fill in from the device-list request in captures/.")

    def toss_treat(self) -> dict:
        """The money shot. TODO: replay the treat-toss request.

        Almost certainly POST {BASE_URL}/<something> with the device id + auth header.
        """
        raise NotImplementedError("Fill in from the treat-toss request in captures/.")

    def snapshot(self) -> bytes:
        """TODO (maybe feasible): request a still image. Full live video probably is NOT
        an HTTP call -- expect a P2P tunnel instead. Don't over-promise this one."""
        raise NotImplementedError("Fill in from the snapshot request, if one exists.")


if __name__ == "__main__":
    # Quick smoke test once you've filled things in:
    c = FurboClient()
    print("devices:", c.list_devices())
    time.sleep(1)
    print("toss:", c.toss_treat())
