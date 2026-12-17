"""Build dashboard/mock/snapshots.json from the real capture library.

Runs the redactor through `bugtime.capture.Capturer` so the demo data has the same
shape, fakes and manifest as production snapshots. Nothing here talks to AWS.

    uv run python dashboard/mock/generate.py
"""

from __future__ import annotations

import gzip
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from bugtime._version import VERSION  # noqa: E402
from bugtime.capture import Capturer  # noqa: E402
from bugtime.core.config import Config  # noqa: E402
from bugtime.core.signature import compute_signature  # noqa: E402

SALT = "bugtime-winter-demo-salt-2026"
APP_VERSION = "git:4e1b9c2"
SAFE_FIELDS = ("items[].sku", "currency", "status", "*.type")
ALLOWLIST = ("STAGE", "LOG_LEVEL")
BUCKET = "bugtime-snapshots-482913740561-ap-south-1"
BASE = datetime(2026, 12, 17, 14, 30, 0, tzinfo=timezone.utc)  # normalised by the local server


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


class FakeContext:
    def __init__(self, function_name: str, memory: int = 256):
        self.function_name = function_name
        self.function_version = "$LATEST"
        self.memory_limit_in_mb = memory

    def get_remaining_time_in_millis(self) -> int:
        return 9_800


def event(route: str, body: dict | None, query: str = "", extra_headers: dict | None = None) -> dict:
    method, _, path = route.partition(" ")
    ev = {
        "version": "2.0",
        "routeKey": route,
        "rawPath": path,
        "rawQueryString": query,
        "cookies": ["session=eyJhbGciOiJub25lIn0.eyJ1aWQiOiJ1c2VyLTQ4MiJ9.7f3c9a1d"],
        "headers": {
            "content-type": "application/json",
            "accept": "application/json",
            "accept-encoding": "gzip, br",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0",
            "authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ1c2VyLTQ4MiJ9.c2lnbmF0dXJl",
            "x-forwarded-for": "49.36.120.17, 10.0.0.1",
            "host": "abc123.execute-api.ap-south-1.amazonaws.com",
            **(extra_headers or {}),
        },
        "requestContext": {
            "accountId": "482913740561",
            "apiId": "abc123",
            "domainName": "abc123.execute-api.ap-south-1.amazonaws.com",
            "requestId": "Kq1x-req-1",
            "routeKey": route,
            "stage": "$default",
            "time": "17/Dec/2026:14:24:00 +0000",
            "timeEpoch": 1797517440000,
            "http": {"method": method, "path": path, "protocol": "HTTP/1.1",
                     "sourceIp": "49.36.120.17", "userAgent": "Mozilla/5.0 (Windows NT 10.0)"},
            "authorizer": {"jwt": {"claims": {"email": "priya.sharma@gmail.com", "sub": "user-482"}}},
        },
        "body": json.dumps(body) if body is not None else None,
        "isBase64Encoded": False,
    }
    if query:
        from urllib.parse import parse_qsl

        ev["queryStringParameters"] = dict(parse_qsl(query))
    return ev


PICKUP_ORDER = {
    "order_id": "ORD-2026-88412",
    "status": "CONFIRMED",
    "currency": "INR",
    "items": [
        {"sku": "WINTER-KURTA-42", "name": "Chikankari kurta", "qty": 1, "price": 2499, "type": "apparel"},
        {"sku": "SHAWL-PASH-01", "name": "Pashmina shawl", "qty": 1, "price": 3899, "type": "apparel"},
        {"sku": "CHAI-MASALA-250", "name": "Masala chai tin", "qty": 2, "price": 180, "type": "grocery"},
    ],
    "customer": {
        "name": "Ananya Iyer",
        "email": "ananya.iyer@example.in",
        "phone": "+91 98201 44573",
        "loyalty_id": "LOY-4471902",
    },
    "payment": {
        "method": "card",
        "card_number": "4111 1111 1111 1111",
        "card_holder": "Ananya Iyer",
        "upi_id": "ananya.iyer@okhdfcbank",
        "amount": 6758,
        "captured": True,
    },
    "delivery": {"type": "pickup", "store": "Indiranagar, Bengaluru", "slot": "Today 6 to 8 pm"},
    "note": "Please pack the shawl in a gift box. Call +91 98201 44573 before pickup.",
}

USER_SIGNUP = {
    "name": "Rohan Deshmukh",
    "email": "rohan.deshmukh@example.in",
    "phone": "+91 98765 43210",
    "password": "Winter@2026!",
    "address": {"line1": "Flat 402, Sunshine Residency", "city": "Pune", "pincode": "411001"},
    "dob": "1998-04-17",
    "pan": "ABCDE1234F",
    "aadhaar": "2345 6789 0123",
    "marketing_opt_in": True,
    "referral": None,
}

COUPON_CART = {
    "cart_id": "CART-91f2c7",
    "customer": {"name": "Meera Nair", "email": "meera.nair@example.in", "phone": "+91 99002 17834"},
    "items": [
        {"sku": "SWEATER-WOOL-M", "name": "Wool crew neck", "qty": 2, "price": 1599, "type": "apparel"},
        {"sku": "SOCKS-THERM-3", "name": "Thermal socks (3 pack)", "qty": 1, "price": 349, "type": "apparel"},
    ],
    "total": 3547,
    "coupon": {"code": None, "campaign": "winter-sale", "source": "instagram-story"},
    "address": {"line1": "14, Hill Road", "city": "Mumbai", "pincode": "400050"},
}

CHECKOUT_BODY = {
    "cart_id": "CART-71ab04",
    "customer": {"name": "Kabir Sethi", "email": "kabir.sethi@example.in", "phone": "+91 97110 65490"},
    "payment": {
        "method": "upi",
        "upi_id": "kabir.sethi@ybl",
        "card_number": "5555 5555 5555 4444",
        "amount": 8998,
        "emi": {"bank": "HDFC", "tenure_months": 3},
    },
    "shipping_address": {"line1": "C-19, Greater Kailash II", "city": "New Delhi", "pincode": "110048"},
    "items": [{"sku": "JACKET-DOWN-XL", "name": "Down jacket", "qty": 1, "price": 8998, "type": "apparel"}],
}

SPECS = [
    {
        "service": "orders-api", "env": "prod", "minutes_ago": 6,
        "route": "POST /orders", "body": {**PICKUP_ORDER, "delivery": PICKUP_ORDER["delivery"]},
        "exc": KeyError("shipping_address"),
        "frames": [("handler", 37), ("create_order", 19)],
        "function": "orders-api-CreateOrder",
        "group": {"state": "open", "count_total": 14, "count_captured": 5, "first_seen_hours_ago": 27.4},
        "replays": [{"offset_seconds": 174, "user": "tirup", "outcome": "reproduced", "duration_ms": 1840,
                     "likely_causes": [], "local_git_sha": "4e1b9c2"}],
    },
    {
        "service": "orders-api", "env": "prod", "minutes_ago": 41,
        "route": "POST /users", "body": USER_SIGNUP,
        "exc": ValueError("invalid literal for int() with base 10: '+91 98765 43210'"),
        "frames": [("handler", 41), ("register_user", 24)],
        "function": "orders-api-RegisterUser",
        "group": {"state": "open", "count_total": 9, "count_captured": 4, "first_seen_hours_ago": 19.8},
        "replays": [{"offset_seconds": 302, "user": "tirup", "outcome": "reproduced", "duration_ms": 1620,
                     "likely_causes": [], "local_git_sha": "4e1b9c2"}],
    },
    {
        "service": "orders-api", "env": "prod", "minutes_ago": 118,
        "route": "GET /discount", "query": "qty=0&code=WINTER25", "body": None,
        "exc": ZeroDivisionError("division by zero"),
        "frames": [("handler", 43), ("discount", 30)],
        "function": "orders-api-GetDiscount",
        "group": {"state": "regressed", "count_total": 23, "count_captured": 6, "first_seen_hours_ago": 73.2},
        "replays": [{"offset_seconds": 488, "user": "dhruv", "outcome": "reproduced", "duration_ms": 1310,
                     "likely_causes": [], "local_git_sha": "4e1b9c2"}],
    },
    {
        "service": "orders-api", "env": "prod", "minutes_ago": 167,
        "route": "POST /orders/apply-coupon", "body": COUPON_CART,
        "exc": KeyError("coupon_code"),
        "frames": [("handler", 45), ("apply_coupon", 57)],
        "function": "orders-api-ApplyCoupon",
        "group": {"state": "open", "count_total": 3, "count_captured": 2, "first_seen_hours_ago": 3.1},
        "replays": [],
    },
    {
        "service": "orders-api", "env": "prod", "minutes_ago": 311,
        "route": "POST /checkout", "body": CHECKOUT_BODY,
        "exc": TimeoutError("Task timed out after 15.00 seconds"),
        "frames": [("handler", 47), ("confirm_payment", 72)],
        "function": "orders-api-Checkout",
        "group": {"state": "open", "count_total": 6, "count_captured": 3, "first_seen_hours_ago": 9.6},
        "replays": [{"offset_seconds": 540, "user": "tirup", "outcome": "different_error", "duration_ms": 1280,
                     "likely_causes": ["unrecorded_dependency"], "observed_error": "ConnectionError",
                     "local_git_sha": "4e1b9c2"}],
    },
    {
        "service": "orders-api", "env": "prod", "minutes_ago": 2_940,
        "route": "POST /orders", "body": {**PICKUP_ORDER, "customer": {"name": "Sneha Kulkarni", "email": "sneha.k@example.in"}},
        "exc": TypeError("'NoneType' object is not subscriptable"),
        "frames": [("handler", 38), ("reserve_stock", 51)],
        "function": "orders-api-CreateOrder",
        "group": {"state": "resolved", "count_total": 7, "count_captured": 3, "first_seen_hours_ago": 68.0},
        "replays": [{"offset_seconds": 155, "user": "dhruv", "outcome": "reproduced", "duration_ms": 1690,
                     "likely_causes": [], "local_git_sha": "4e1b9c2"}],
    },
    {
        "service": "orders-api", "env": "staging", "minutes_ago": 1_140,
        "route": "POST /orders", "body": PICKUP_ORDER,
        "exc": KeyError("shipping_address"),
        "frames": [("handler", 37), ("create_order", 19)],
        "function": "orders-api-staging-CreateOrder",
        "group": {"state": "open", "count_total": 4, "count_captured": 2, "first_seen_hours_ago": 30.5},
        "replays": [{"offset_seconds": 420, "user": "dhruv", "outcome": "reproduced", "duration_ms": 1510,
                     "likely_causes": [], "local_git_sha": "4e1b9c2"}],
    },
]


def build() -> dict:
    snapshots = []
    for spec in SPECS:
        env, service = spec["env"], spec["service"]
        now = BASE - timedelta(minutes=spec["minutes_ago"])
        cfg = Config(service=service, env=env, bucket=BUCKET, salt=SALT, app_version=APP_VERSION,
                     env_allowlist=ALLOWLIST, safe_fields=SAFE_FIELDS, retention_days=7)
        uploaded: dict = {}

        class Sink:
            def put(self, key, body, tags):
                uploaded.update(key=key, body=body, tags=tags)

        environ = {
            "STAGE": "prod" if env == "prod" else "staging",
            "LOG_LEVEL": "INFO",
            "AWS_EXECUTION_ENV": "AWS_Lambda_python3.13",
            "AWS_REGION": "ap-south-1",
            "DB_URL": "postgresql://orders:secret@db.internal:5432/orders",
            "STRIPE_SECRET_KEY": "sk_live_51NxExampleSecretKey000",
            "POWERTOOLS_TRACE_DISABLED": "true",
        }
        cap = Capturer(cfg, uploader=Sink(), environ=environ, now=lambda n=now: n)
        ctx = FakeContext(spec["function"])
        ev = event(spec["route"], spec["body"], spec.get("query", ""))
        try:
            raise spec["exc"]
        except Exception as exc:  # noqa: BLE001
            cap.on_exception(ev, ctx, exc)

        snap = json.loads(gzip.decompress(uploaded["body"]))
        # Realistic in-app frames (this generator is not the app under test).
        frames = [{"file": "app.py", "fn": fn, "line": line} for fn, line in spec["frames"]]
        snap["error"]["frames"] = frames
        snap["signature"] = compute_signature(snap["error"]["type"], spec["route"], frames)
        snap["runtime"].update({"function": spec["function"], "memory_mb": 256, "arch": "arm64"})
        snap["captured_at"] = iso(now)
        snap["expires_at"] = int((now + timedelta(days=7)).timestamp())

        sig = snap["signature"]
        date = now.strftime("%Y/%m/%d")
        key = f"snapshots/{service}/{env}/{date}/{snap['snapshot_id']}.json.gz"
        replays = []
        for r in spec.get("replays", []):
            observed_sig = sig if r["outcome"] == "reproduced" else "9c41d0ae7b2f5e18"
            observed_error = snap["error"]["type"] if r["outcome"] == "reproduced" else r.get("observed_error", "Error")
            replays.append({
                "at": iso(now + timedelta(seconds=r["offset_seconds"])),
                "user": r["user"], "outcome": r["outcome"], "duration_ms": r["duration_ms"],
                "likely_causes": r["likely_causes"], "cli_version": VERSION,
                "local_git_sha": r["local_git_sha"], "expected_signature": sig,
                "observed_signature": observed_sig, "observed_error": observed_error,
            })

        snapshots.append({
            "snapshot": snap,
            "index": {
                "s3_bucket": BUCKET, "s3_key": key, "size_bytes": len(uploaded["body"]),
                "function": spec["function"], "arch": "arm64", "alerted": True,
                "indexed_after_ms": 700 + (len(snapshots) * 137) % 900,
            },
            "group": {
                "state": spec["group"]["state"],
                "count_total": spec["group"]["count_total"],
                "count_captured": spec["group"]["count_captured"],
                "first_seen": iso(now - timedelta(hours=spec["group"]["first_seen_hours_ago"])),
            },
            "replays": replays,
        })

    return {"generated_at": iso(BASE), "bugtime_lib": VERSION, "snapshots": snapshots}


if __name__ == "__main__":
    out = Path(__file__).with_name("snapshots.json")
    data = build()
    out.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {out} ({len(data['snapshots'])} snapshots, {out.stat().st_size} bytes)")
