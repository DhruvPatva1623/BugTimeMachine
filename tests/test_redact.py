"""Privacy tests: no original personal value may survive redaction."""

import base64
import json
import re

from conftest import apigw_v2_event

from bugtime.core.redact import Redactor
from bugtime.core.rescan import rescan

PII = {
    "name": "Priya Sharma",
    "email": "priya.sharma@gmail.com",
    "phone": "+91 98765 43210",
    "aadhaar": "2345 6789 0123",
    "pan": "ABCPK1234Z",
    "card": "4111 1111 1111 1111",
    "upi": "priya.s@okaxis",
    "address": "12 MG Road, Bengaluru",
    "dob": "1994-03-21",
    "ip": "49.36.120.17",
    "password": "hunter2!",
}

BODY = {
    "customer": {
        "name": PII["name"],
        "email": PII["email"],
        "mobile": PII["phone"],
        "aadhaar_no": PII["aadhaar"],
        "pan": PII["pan"],
        "dob": PII["dob"],
        "address": {"line1": PII["address"], "pincode": 560001},
    },
    "payment": {"card_number": PII["card"], "upi_id": PII["upi"], "cvv": "123"},
    "billing_contact": PII["email"],
    "note": f"call me on {PII['phone']} or mail {PII['email']}",
    "password": PII["password"],
    "items": [{"sku": "SKU-1", "qty": 2, "price": 499.0}, {"sku": "SKU-2", "qty": 1, "price": 99.5}],
    "status": "PENDING",
    "gift": False,
    "coupon": None,
}


def redact(event, safe=()):
    r = Redactor(b"salt", safe)
    out = r.redact_event(event)
    return out, r.manifest(), r


def all_text(obj) -> str:
    return json.dumps(obj, ensure_ascii=False)


def test_no_original_pii_survives():
    event = apigw_v2_event(json.dumps(BODY))
    out, manifest, _ = redact(event)
    dumped = all_text(out) + all_text(json.loads(out["body"]))
    for kind, value in PII.items():
        assert value not in dumped, f"{kind} leaked"
    assert "hunter2" not in dumped
    assert "abc123secret" not in dumped  # cookie
    assert "eyJhbGci" not in dumped  # bearer token
    assert "priya.sharma@gmail.com" not in all_text(manifest)


def test_secrets_dropped_not_faked():
    out, manifest, _ = redact(apigw_v2_event(json.dumps(BODY)))
    body = json.loads(out["body"])
    assert "authorization" not in out["headers"]
    assert "cookies" not in out
    assert "password" not in body and "cvv" not in body["payment"]
    dropped = {f["path"] for f in manifest["fired"] if f["action"] == "dropped"}
    assert {"headers.authorization", "cookies", "body.password", "body.payment.cvv"} <= dropped


def test_shape_preserved_so_bugs_still_reproduce():
    out, _, _ = redact(apigw_v2_event(json.dumps(BODY)))
    body = json.loads(out["body"])
    c = body["customer"]
    assert len(c["name"]) == len(PII["name"]) and c["name"][5] == " "
    assert c["mobile"].startswith("+91 9") and len(c["mobile"]) == len(PII["phone"])
    assert re.fullmatch(r"\d{4} \d{4} \d{4}", c["aadhaar_no"])
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", c["dob"])
    assert isinstance(c["address"]["pincode"], int) and len(str(c["address"]["pincode"])) == 6
    # structure, types, array lengths and non-sensitive numbers kept
    assert [i["qty"] for i in body["items"]] == [2, 1]
    assert [i["price"] for i in body["items"]] == [499.0, 99.5]
    assert body["gift"] is False and body["coupon"] is None
    assert list(body) == [k for k in BODY if k != "password"]


def test_same_value_gets_same_fake():
    out, _, _ = redact(apigw_v2_event(json.dumps(BODY)))
    body = json.loads(out["body"])
    assert body["customer"]["email"] == body["billing_contact"]
    assert body["customer"]["email"] in body["note"]  # free text scrubbed consistently
    # authorizer claim carries the same email -> same fake
    assert out["requestContext"]["authorizer"]["jwt"]["claims"]["email"] == body["customer"]["email"]


def test_safe_fields_kept_but_still_pattern_scrubbed():
    out, _, _ = redact(apigw_v2_event(json.dumps(BODY)), safe=("status", "items[].sku", "note"))
    body = json.loads(out["body"])
    assert body["status"] == "PENDING"
    assert [i["sku"] for i in body["items"]] == ["SKU-1", "SKU-2"]
    assert body["note"].startswith("call me on +91 9") and PII["email"] not in body["note"]


def test_structural_fields_verbatim_and_headers():
    out, _, _ = redact(apigw_v2_event(json.dumps(BODY)))
    assert out["routeKey"] == "POST /orders"
    assert out["requestContext"]["accountId"] == "123456789012"
    assert out["requestContext"]["http"]["method"] == "POST"
    assert out["headers"]["content-type"] == "application/json"
    assert out["headers"]["user-agent"] == "Mozilla/5.0"
    assert "49.36.120.17" not in out["headers"]["x-forwarded-for"]
    assert out["requestContext"]["http"]["sourceIp"].startswith("10.")


def test_path_params_and_query_consistent():
    event = apigw_v2_event("", route="GET /users/{email}", path="/users/priya.sharma@gmail.com",
                           query="phone=9876543210&page=2", path_params={"email": PII["email"]})
    out, _, _ = redact(event)
    fake_email = out["pathParameters"]["email"]
    assert fake_email != PII["email"]
    assert out["rawPath"] == f"/users/{fake_email}"
    assert out["requestContext"]["http"]["path"] == f"/users/{fake_email}"
    assert out["queryStringParameters"]["phone"] in out["rawQueryString"]
    assert "9876543210" not in out["rawQueryString"]


def test_form_and_base64_bodies():
    form = apigw_v2_event("email=priya.sharma%40gmail.com&qty=3&token=abc",
                          headers={"content-type": "application/x-www-form-urlencoded"})
    out, _, _ = redact(form)
    assert "priya.sharma" not in out["body"] and "token" not in out["body"] and "qty=3" in out["body"]

    b64 = apigw_v2_event(base64.b64encode(json.dumps({"email": PII["email"]}).encode()).decode())
    b64["isBase64Encoded"] = True
    out, _, _ = redact(b64)
    decoded = json.loads(base64.b64decode(out["body"]))
    assert decoded["email"] != PII["email"] and "@" in decoded["email"]


def test_multipart_and_binary_dropped():
    mp = apigw_v2_event("--x\r\nfile bytes", headers={"content-type": "multipart/form-data; boundary=x"})
    assert redact(mp)[0]["body"] == ""
    binary = apigw_v2_event(base64.b64encode(b"\xff\xfe\x00binary").decode())
    binary["isBase64Encoded"] = True
    assert redact(binary)[0]["body"] == ""


def test_error_message_scrubbed_with_request_values():
    _, _, r = redact(apigw_v2_event(json.dumps(BODY)))
    msg = r.scrub_message(f"user {PII['name']} has invalid email {PII['email']}")
    assert PII["name"] not in msg and PII["email"] not in msg


def test_env_allowlist_and_secret_names():
    r = Redactor(b"salt")
    env = r.redact_env({"STAGE": "prod", "DB_PASSWORD": "x", "AWS_SESSION_TOKEN": "t", "OTHER": "v"},
                       ["STAGE", "DB_PASSWORD"])
    assert env["values"] == {"STAGE": "prod"}
    assert set(env["names_only"]) == {"DB_PASSWORD", "AWS_SESSION_TOKEN", "OTHER"}


def test_rescan_clean_after_redaction_and_catches_leaks():
    out, manifest, _ = redact(apigw_v2_event(json.dumps(BODY)), safe=("status", "note"))
    snap = {"request": {"event": out}, "redaction": manifest, "error": {"message": "x"}}
    assert rescan(snap) == []
    # a raw email somewhere the redactor never touched must be caught
    out["headers"]["x-debug"] = "leak priya.sharma@gmail.com"
    findings = rescan(snap)
    assert findings == [{"path": "headers.x-debug", "kinds": ["email"]}]
