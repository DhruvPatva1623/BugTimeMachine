"""Personal-data detection: by field name and by value pattern."""

from __future__ import annotations

import re

from bugtime.core.fakes import luhn_valid


def norm_key(key: str) -> str:
    """'X-Api-Key' -> 'xapikey', 'first_name' -> 'firstname'."""
    return re.sub(r"[^a-z0-9]", "", key.lower())


# --- secrets: dropped entirely (PRD "Never store secrets") ---------------------

_SECRET_EXACT = frozenset({
    "authorization", "proxyauthorization", "cookie", "cookies", "setcookie",
    "xapikey", "apikey", "xamzsecuritytoken", "xcsrftoken", "xxsrftoken",
    "pin", "otp", "cvv", "cvc", "cvv2", "mpin",
})
_SECRET_SUBSTR = ("password", "passwd", "passphrase", "secret", "token", "apikey",
                  "privatekey", "sessionid", "credential")
_SECRET_SUFFIX = ("pin", "otp", "cvv", "cvc")


def is_secret_key(key: str) -> bool:
    k = norm_key(key)
    if not k:
        return False
    return (k in _SECRET_EXACT
            or any(s in k for s in _SECRET_SUBSTR)
            or any(k.endswith(s) for s in _SECRET_SUFFIX))


# --- field-name rules -> kind of fake ------------------------------------------

_NAME_KEYS = frozenset({
    "name", "firstname", "lastname", "fullname", "middlename", "surname", "givenname",
    "username", "displayname", "nickname", "fathername", "mothername", "spousename",
    "customername", "holdername", "cardholdername", "accountname", "contactname",
})
_IP_KEYS = frozenset({"ip", "ipaddress", "sourceip", "clientip", "remoteaddr", "remoteip",
                      "xforwardedfor", "xrealip", "trueclientip", "cfconnectingip"})
_DATE_KEYS = frozenset({"dob", "dateofbirth", "birthdate", "birthday"})
_GEO_KEYS = frozenset({"lat", "lng", "lon", "latitude", "longitude", "geo", "location", "coordinates"})


def kind_for_key(key: str) -> str | None:
    k = norm_key(key)
    if not k:
        return None
    if "email" in k or k in ("mail", "emailid"):
        return "email"
    if any(s in k for s in ("phone", "mobile", "msisdn", "whatsapp", "contactno", "contactnumber")):
        return "phone"
    if any(s in k for s in ("aadhaar", "aadhar", "uidai")):
        return "aadhaar"
    if k in ("pan", "pannumber", "panno", "pancard"):
        return "pan"
    if any(s in k for s in ("cardnumber", "cardno", "ccnumber", "creditcard", "debitcard")):
        return "card"
    if "upi" in k or "vpa" in k:
        return "upi"
    if k in _IP_KEYS:
        return "ip"
    if k in _DATE_KEYS:
        return "date"
    if k in _NAME_KEYS:
        return "name"
    if "address" in k or k in ("street", "landmark", "pincode", "zipcode", "zip", "postcode", "postalcode"):
        return "address"
    if k in _GEO_KEYS:
        return "geo"
    if any(s in k for s in ("accountnumber", "accountno", "ifsc", "passport", "voterid", "licence", "license", "ssn", "gstin")):
        return "id"
    return None


# --- value patterns (priority order: earlier wins on overlap) ------------------

_PATTERNS: list[tuple[str, re.Pattern[str], object]] = [
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]*"), None),
    ("email", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"), None),
    ("card", re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)"),
     lambda s: luhn_valid(re.sub(r"\D", "", s))),
    ("aadhaar", re.compile(r"(?<!\d)[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?!\d)"), None),
    ("pan", re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"), None),
    ("upi", re.compile(r"\b[A-Za-z0-9._-]{2,}@[A-Za-z]{2,}\b(?!\.)"), None),
    ("phone", re.compile(r"(?<![\w+])(?:\+\d{1,3}[ -]?)?\d(?:[ -]?\d){8,11}(?!\w)"), None),
    ("ipv4", re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])"), None),
    ("ipv6", re.compile(r"(?<![0-9A-Fa-f:])(?:[0-9A-Fa-f]{1,4}:){7}[0-9A-Fa-f]{1,4}(?![0-9A-Fa-f:])"), None),
]


def find_pii(text: str) -> list[tuple[int, int, str]]:
    """Non-overlapping (start, end, kind) spans of personal data found in `text`."""
    taken: list[tuple[int, int]] = []
    hits: list[tuple[int, int, str]] = []
    for kind, rx, check in _PATTERNS:
        for m in rx.finditer(text):
            s, e = m.span()
            if check is not None and not check(m.group()):  # type: ignore[operator]
                continue
            if any(s < te and ts < e for ts, te in taken):
                continue
            taken.append((s, e))
            hits.append((s, e, kind))
    hits.sort()
    return hits


def full_match_kind(text: str) -> str | None:
    """Kind of personal data if the whole (stripped) string is one detected value."""
    stripped = text.strip()
    if not stripped:
        return None
    hits = find_pii(stripped)
    if len(hits) == 1 and hits[0][0] == 0 and hits[0][1] == len(stripped):
        return hits[0][2]
    return None
