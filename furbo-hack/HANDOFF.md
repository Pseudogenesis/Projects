# Furbo 3 software extension project — scouting report & action handoff

A project to extend our Furbo 360 with custom software features (on-demand/scheduled treats,
a nicer dashboard, live video) by building on an existing open-source integration rather than
the stock app.

**Status:** Scouted the existing open-source project `willbeeching/ha-furbo` (MIT-licensed). It
already provides a complete, interoperable client for the Furbo cloud + P2P API covering the
exact camera family we have. **This changes the plan from "build a client from scratch" to
"reuse/deploy an existing, tested implementation."** The local-capture scaffold in this repo is
now a fallback, not the main path.

All findings below were read directly from the ha-furbo source (cloned read-only at
`/home/user/willbeeching/ha-furbo`, commit `cac8858`). File:line references are to that repo.

---

## TL;DR verdict

- **Our device ("Furbo 3") is almost certainly the Furbo 360, product id `FB0030`** — the exact
  model ha-furbo was developed and hardware-verified against. The box says `MODEL: Furbo3`,
  product code `FD030SSG500`, branded "Furbo 360°", 360° rotation, made 2021.
- **Treat toss is a plain cloud HTTPS call**, no video stack needed. This is the fastest route
  to a "wow mom" demo and is very likely model-agnostic.
- **Live 1080p video, pan, volume, night vision, etc.** work over a TUTK/Kalay P2P tunnel that
  ha-furbo fully implements — *verified on FB0030 firmware 108.*
- **One residual unknown:** our unit's exact cloud `ProductId`. The code defaults unknown ids to
  the wrong (v2) protocol. Confirmable with a single API call (see Step 1 below). If it comes
  back `FB0030`/`FB0035`/etc., we're on the fully-supported happy path.

---

## 1. What the device actually is

| Box evidence (photo of the label) | Meaning |
| --- | --- |
| `MODEL: Furbo3` | Tomofun's internal name |
| Branded "Furbo 360°", "360° View", rotating base | The retail Furbo 360 |
| Product code `FD030SSG500` | "030" family echoes `FB0030` |
| Made in Indonesia, © 2021 | Matches the FB0030 generation |
| FCC ID `2AIBVTFFBV4` | (not conclusive on its own) |

ha-furbo's protocol map (`furbo-bridge/src/furbo_p2p.py:188-204`) classifies camera families by
cloud `ProductId`:

- **V3 opcode set (modern, what we want):** `FB0030`, `FB0035`, `FBC0030`, `FBC0035`, `MC0020`, `MC0030`
  (Furbo 360 / 360 CAT / Mini 2 / Mini 3)
- **V2 opcode set (legacy):** `FB001`, `FB002`, `FB0025`, `MC0010` (original Furbo, Furbo 2/2.5T)

The verified device is `FB0030` firmware 108 (`HARDWARE_VERIFICATION.md:8-20`). Our "Furbo 3" is
the Furbo 360, so it should land in the V3 group. **This must be confirmed, not assumed** — the
code falls back to v2 for any `ProductId` not in the table (`furbo_p2p.py:971`), which would
break video/controls if our unit reports a 360-family id that isn't listed yet. Adding a new id
to that dict is a one-line fix.

## 2. Architecture of ha-furbo

Two cooperating pieces:

1. **The HA integration** (`custom_components/furbo/`) — talks to the Furbo **cloud** for
   account, device list, smart-alert settings, subscription state, and the AI pet calendar.
   Pure HTTPS, no native deps. Self-contained cloud client at `custom_components/furbo/api.py`.
2. **The "Furbo Bridge" add-on** (`furbo-bridge/`) — holds the **P2P** (TUTK/Kalay) session to
   the camera on the LAN, and exposes:
   - an HTTP JSON API (state + controls) the integration calls, and
   - an RTSP/WebRTC stream via **go2rtc** that the HA camera entity points at.
   Needs `host_network: true` (TUTK hole-punches UDP) and HA OS / Supervised to run as an add-on,
   or you run it by hand (`furbo-bridge/config.yaml`).

The bridge's cloud client is a near-twin at `furbo-bridge/src/furbo_cloud.py`, and it is the one
that implements **treat toss** (the integration's copy deliberately doesn't — see below).

## 3. Cloud API reference (the useful, model-agnostic part)

Documented against a real FB0030 on 2026-09-05 and cross-checked against the Furbo app's own API
definitions (`custom_components/furbo/api.py:10-15`).

**Hosts** (`api.py:38-44`):
- `https://product.furbo.co` — account, devices, alerts, subscription
- `https://pet-gpt.furbo.co` — AI calendar (events, summaries, activity)
- `https://event-handler.furbo.co` — diary, event list, clip links
- Runtime host config the app reads: `https://dh1mqkcjivi9n.cloudfront.net/config/TF_FQDN.json`

**Auth** (`api.py:65-72`, `furbo_cloud.py:289-376`):
- Static client credential shipped in the app: `Authorization: Basic dG9tb2Z1bnJkOmhhcHB5UGV0MTIz`
  (decodes to a baked-in client id/pw, *not* a user secret).
- Password is RSA-PKCS1v15 encrypted with an app-embedded public key before login.
- Login: `POST /v5/account/read/login` → if 2FA on, returns code `12101` (MFA required) →
  `POST /v4/account/mfa/login/send-code` (emails code) → `POST /v4/account/mfa/verify` →
  `POST /v2/account/login` → returns `AccountId` + `CognitoToken`.
- **Authenticated calls carry `{AccountId, CognitoToken}` in the JSON body.**
- **No refresh token exists.** Token lasts ~a day. ha-furbo works around re-prompting by storing
  the `MfaAuthCode` from the login response and replaying it so the account isn't challenged
  every time (`furbo_cloud.py:358-376`). Important nuance for any custom client.

**Key endpoints:**
- `POST /v2/account/{AccountId}/device` → device list; each has `Id`, `DeviceName`, `ProductId`,
  `FirmwareVersion` (`api.py:445-458`, `furbo_p2p.py:628`)
- **`POST /v3/account/control_device`** with `{..., DeviceId, Action}` → `{"Success": true}`
  (`furbo_cloud.py:465-478`):
  - `Action: "TossTreat"` → dispenses a treat **← the money shot, pure cloud call**
  - `Action: "PlayTreatTossingSound"` → plays the treat sound
  - ⚠️ Caveat: returns `Success` for *any* action string, so it's not a proof of delivery; the
    integration's own client refuses to expose it for that reason (`api.py:13-16`). The bridge
    client uses it anyway and it's verified to physically toss a treat on FB0030.
- `POST /v5/device/alert-setting` / `.../update` → 40 smart-alert flags + cooldowns
- `POST /v3/service/license` → Furbo Nanny subscription + days left
- `POST /v5/device/p2p_connection/get` → `AuthKey`, `P2PAccountId`, `P2PAccountKey` for TUTK
  (all null on legacy FB002, which auths from its device record instead) (`furbo_cloud.py:449-463`)
- Calendar (pet-gpt, form-encoded): notable-events, daily-summary, activity-report

## 4. The P2P / video layer (the hard part, already solved)

`furbo-bridge/src/furbo_p2p.py` (~1900 lines) speaks TUTK/Kalay exactly as the app does, following
the Furbo app's own protocol (`furbo_p2p.py:1-38`):

- TUTK SDK **4.x** shared library required. ha-furbo pulls it at add-on build time; standalone you
  point `FURBO_TUTK_LIB`/`--lib` at one (the docstring notes docker-wyze-bridge's `lib.amd64` works).
- The TUTK license key the app uses is included in the code (`furbo_p2p.py:91`).
- Flow: `IOTC_Connect_ByUIDEx` (P2PUuid + 8-char AuthKey) → `avClientStartEx` (security_mode 1,
  DTLS PSK-AES128) → Furbo IOCTRL opcodes.
- **Two opcode sets**: V2 (`CMD`, `furbo_p2p.py:108-137`) for legacy, V3 (`CMD3`,
  `furbo_p2p.py:143-187`) for the 360 family. V3 includes `TOSS: 131079`, `PAN: 131081`,
  `SET_VOLUME`, `SET_NIGHT_VISION`, `SET_AUTO_TRACKING`, `SET_AUTO_ZOOM`, etc.
- Video: `0x1FF` start with quality slot. V3 quality map (`furbo_p2p.py:224`):
  `1080p=0, 720p=1, 360p=2, 1440p=3`. Verified 1920×1080 @ 25fps H.264 on FB0030.
- Standalone CLI exists (no HA needed): `furbo_p2p.py login | status | p2p-status |
  p2p-set --toss --volume 5 | stream | serve | talk` (`furbo_p2p.py:29-37`).

## 5. Deployment paths, ranked (pick based on the goal)

**Path A — Cloud-only treat-toss MVP (fastest magic, zero native deps).**
A ~30-line script importing `furbo_cloud.FurboClient`: log in, `get_devices()`, `toss_treat(id)`.
Works from any machine, no TUTK lib, no Home Assistant. Wrap it in a web button / scheduled job /
voice trigger and you have a demo tonight. Best first milestone.

**Path B — Standalone P2P CLI (adds live video + pan without full HA).**
Get a TUTK 4.x `.so`, run `furbo_p2p.py stream | ffmpeg ...` and `p2p-set --toss/--pan`. Proves the
whole stack against *our* camera and surfaces any ProductId/opcode gap early.

**Path C — Full Home Assistant deployment (the polished "smart home" surprise).**
HA (Docker is fine for the integration; the add-on wants HA OS/Supervised, else run the bridge by
hand) → add the repo via HACS → install the Furbo integration + Furbo Bridge add-on → live camera,
treat button, pan, sensors on a dashboard. Most setup, best end result.

## 6. Prerequisites, gotchas & account safety

- **MFA on every login** was observed on the test account (`HARDWARE_VERIFICATION.md:8`). Mom will
  get an emailed code at setup; the stored `MfaAuthCode` avoids repeat prompts afterward.
- **No token refresh** — sessions die after ~a day; plan to re-login, not refresh.
- **`DeviceBindingLimit`**: each login registers a `MobileId` against an account limit; too many
  clients evict each other (`furbo_cloud.py:358-371`). If our client keeps logging mom's phone out,
  that's why. Use a stable `MobileId` and don't spin up many sessions.
- **Account safety**: it's mom's real account. Don't hammer endpoints (pet-gpt rate-limits repeats
  ~10s, code `80002`). Go gentle; this is a toy, not a service.
- **Subscription**: only the event/activity *sensors* need Furbo Nanny. Treat toss, pan, video do not.

---

## 7. ACTION PLAN — handoff for the next agent

Goal: get from "box on a shelf" to a working custom treat-toss (then optional video) against our
Furbo 3 / Furbo 360, reusing ha-furbo rather than reinventing it.

**Step 0 — Prereqs.** Have mom's Furbo email + password, the physical camera online on Wi-Fi, and
access to the email inbox for the MFA code. Python 3.13+ with `aiohttp` + `cryptography`.

**Step 1 — Confirm the ProductId (the one open question). CRITICAL, do this first.**
Write a tiny script using `furbo-bridge/src/furbo_cloud.py` `FurboClient`: run the login/MFA flow,
then `get_devices()`, and print each device's `Id`, `ProductId`, `FirmwareVersion`.
- If `ProductId` is `FB0030` (or any id in `PROTO_BY_PRODUCT`) → happy path, proceed.
- If it's an unlisted 360-family id → note it; it'll need adding to `PROTO_BY_PRODUCT` as `"v3"`
  before the P2P/video path works. Treat-toss (cloud) should still work regardless.

**Step 2 — Path A MVP: toss a treat from code.**
Call `control_device(device_id, "TossTreat")` (or `toss_treat(device_id)`). Confirm a treat
physically drops. That's the core win. Keep calls gentle.

**Step 3 — Decide depth with Sam/the user:**
- Just want the magic trick + automation? Build a small web/CLI/scheduled wrapper around Step 2.
- Want live video + pan? Go to Step 4.

**Step 4 — Path B/C: video + controls.**
Obtain a TUTK 4.x shared lib, get `furbo_p2p.py stream` running against our camera, verify 1080p +
pan + treat over P2P. Then, for the polished result, stand up Home Assistant and install the
integration + bridge via HACS (`furbo-bridge/DOCS.md`, `README.md`).

**Step 5 — Consider contributing back.** If Step 1 found a new 360-family `ProductId`, a one-line
PR to `PROTO_BY_PRODUCT` (plus a note in `HARDWARE_VERIFICATION.md`) helps the next person. Cooler
flex than a private fork.

**Licensing notes for the handoff:** ha-furbo is MIT (reuse freely, keep the license). It connects
to Furbo's own cloud service with mom's account, the same way the official app does, so keep the
account-safety notes above in mind. Don't redistribute the TUTK binary or the bundled license key.

### Reference paths
- Read-only clone of ha-furbo: `/home/user/willbeeching/ha-furbo` (commit `cac8858`)
- Cloud client to reuse for Steps 1-2: `furbo-bridge/src/furbo_cloud.py`
- P2P/video for Step 4: `furbo-bridge/src/furbo_p2p.py`
- Hardware verification matrix: `HARDWARE_VERIFICATION.md`
- This repo's mitmproxy scaffold (fallback only): `mitm_furbo.py`, `furbo_client.py`, `README.md`
