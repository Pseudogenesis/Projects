# furbo-hack

Reverse-engineering the Furbo 3's cloud API to build a custom "better app" (treat-toss
on demand, scheduling, snapshots, event log). This is the control-plane hack, not the
video stream, which is a separate and much harder P2P problem.

> **Reality check, up front.** There is no official Furbo API. This works by capturing the
> app's private cloud traffic and replaying it. It violates Furbo's ToS, it can break the
> day they update the app, and it runs against your mom's real account, so there's a real
> (if small) risk of an account lockout. Go gentle: no tight polling loops, cache tokens,
> back off on errors. Fun project, not a production service.

## The plan in four phases

### Phase 0 - Build the capture lab
Goal: see the app's HTTPS traffic in plaintext.

1. **Android emulator or phone you control.** The account is already paired to the Furbo,
   so you just need to log in and drive the buttons; you don't need to re-pair hardware.
2. **Install mitmproxy** on this machine: `pip install -r requirements.txt`.
3. **Point the Android device's Wi-Fi proxy** at your machine's IP, port 8080.
4. **Install mitmproxy's CA cert** on Android (browse to `mitm.it` through the proxy).
   On Android 7+ a user-added cert isn't trusted by apps by default, which leads straight to...

### Phase 1 - Defeat certificate pinning (the step that stops everyone)
The Furbo app very likely **pins its certificate**, so even with the proxy + cert installed
you'll see TLS errors and empty bodies. Two ways through, easiest first:

- **No root: patch the APK.** Pull the Furbo APK, run [`apk-mitm`](https://github.com/shroudedcode/apk-mitm)
  on it, install the patched build. This rewrites the network-security config to trust your
  cert. Works surprisingly often. Breaks if the app does extra integrity checks.
- **Rooted emulator + Frida (robust).** Use a rooted AVD (Android Studio emulator image
  + Magisk, or `rootAVD`). Install [`frida`](https://frida.re) + [`objection`](https://github.com/sensepost/objection),
  then `objection -g com.furbo.PACKAGE explore` and run `android sslpinning disable`.
  This hooks the pinning at runtime and almost always wins.

> You'll need the app's package name (something like `com.furbo.android`; confirm it on the
> device). Put it where the client stub asks for it.

### Phase 2 - Capture the good stuff
1. Start the capture addon: `mitmdump -s mitm_furbo.py`
2. In the app, do ONE action at a time so it's easy to spot in the log:
   - log in
   - open device list
   - **toss a treat**  ← the prize
   - take a snapshot / open live view
3. Read `captures/session-*.txt`. The addon tags Furbo-looking hosts and stashes auth
   tokens into `secrets.local.json` (gitignored). Once you see the real hostname, add it to
   `FURBO_HOST_HINTS` in `mitm_furbo.py` to cut the noise.

### Phase 3 - Replay and build
1. Fill in the `TODO`s in `furbo_client.py` from your captures (base URL, auth header
   format, the treat-toss request shape).
2. Get `toss_treat()` returning success from plain Python. That's the "I hacked it" moment.
3. Then build the actual surprise on top. Realistic, reliable features:
   - **Scheduled auto-treats** (cron / a tiny scheduler) so the dog gets a treat at set times.
   - **One-tap web dashboard** or CLI the family can use.
   - **Snapshot-to-group-chat** if snapshots turn out to be a plain URL.
   - Stretch / probably-hard: live video (expect a P2P tunnel, not an HTTP stream).

## Before you start: TRY THE PRIOR ART FIRST
A working integration now exists, so don't reverse-engineer from scratch until you've ruled it out.

- **[willbeeching/ha-furbo](https://github.com/willbeeching/ha-furbo)** (MIT, actively developed) -
  a Home Assistant integration + local video bridge. Does treat toss, pan, live 1080p video,
  snapshots, and smart-alert/activity sensors. It reverse-engineered the Furbo cloud account
  API for control and republishes the proprietary P2P video stream as RTSP/WebRTC (via go2rtc).
  Nanny subscription only needed for the event/activity sensors; toss/pan/video work without it.
  Auth = Furbo email + password + emailed login code (token lasts ~1 day; the add-on re-logs in).
  - **CATCH:** verified on the **Furbo 360 (FB0030), NOT the Furbo 3.** Author says other models
    "on the same account API are expected to work but are unverified." Treat it as try-and-see.
  - **If the Furbo 3 binds:** you're basically done; this repo becomes unnecessary.
  - **If it doesn't:** THIS is where this scaffold earns its keep. Capture the Furbo 3's API
    (phases below), then fork or PR Furbo 3 support back to ha-furbo. Cooler flex, helps others.

- **[Somerset-Recon/furbo-research](https://github.com/Somerset-Recon/furbo-research)** -
  root exploits (CVE-2020-24918 RTSP overflow, CVE-2021-32452 command injection) for the
  **Furbo 2 / 2.5T**. Almost certainly patched on the Furbo 3, so not a direct path, but the
  included PDF "Hacking a Treat Tossing Dog Camera" is good background on how these cams work.

## Files
- `mitm_furbo.py` - mitmproxy addon: logs + pretty-prints Furbo traffic, stashes secrets safely.
- `furbo_client.py` - skeleton client you fill in from captures.
- `captures/`, `secrets.local.json`, `tokens.json` - all gitignored. They contain your mom's
  tokens. Keep them that way.
