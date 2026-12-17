"""Deterministic, shape-preserving fake values.

Rules (PRD "Keep the shape"):
- same input + same salt -> same fake, so equal fields stay equal inside a snapshot;
- digits stay digits, letters stay letters (case kept), separators and length kept;
- checksummed identifiers stay valid (cards pass Luhn, Aadhaar passes Verhoeff),
  so validation code still behaves the way it did in production.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import math
import random
import re
import string

_LOWER = string.ascii_lowercase
_UPPER = string.ascii_uppercase
_DIGITS = string.digits


def rng_for(salt: bytes, original: str) -> random.Random:
    digest = hmac.new(salt, original.encode("utf-8", "surrogatepass"), hashlib.sha256).digest()
    return random.Random(int.from_bytes(digest, "big"))


def shape(value: str, rng: random.Random, keep: int = 0) -> str:
    """Replace every letter/digit with a random one of the same class. First `keep` chars kept."""
    out: list[str] = []
    first_digit = True
    for i, ch in enumerate(value):
        if i < keep:
            out.append(ch)
            if ch.isdigit():
                first_digit = False
            continue
        if "0" <= ch <= "9":
            # Keep "leading digit is non-zero" so numbers keep their magnitude.
            out.append(rng.choice("123456789") if first_digit and ch != "0" else rng.choice(_DIGITS))
            first_digit = False
        elif "a" <= ch <= "z":
            out.append(rng.choice(_LOWER))
        elif "A" <= ch <= "Z":
            out.append(rng.choice(_UPPER))
        elif ch.isalpha():  # non-ASCII letters (e.g. Devanagari names)
            out.append(rng.choice(_LOWER))
        else:
            out.append(ch)
    return "".join(out)


def _replace_digits(template: str, digits: str) -> str:
    it = iter(digits)
    return "".join(next(it) if c.isdigit() else c for c in template)


# --- checksums -----------------------------------------------------------------

def luhn_check_digit(payload: str) -> str:
    total = 0
    for i, ch in enumerate(reversed(payload)):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return str((10 - total % 10) % 10)


def luhn_valid(number: str) -> bool:
    if not number.isdigit():
        return False
    total = 0
    for i, ch in enumerate(reversed(number)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


_VD = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
    [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
    [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2],
    [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
    [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]
_VP = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
    [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0],
    [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5],
    [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]
_VINV = [0, 4, 3, 2, 1, 5, 6, 7, 8, 9]


def verhoeff_check_digit(payload: str) -> str:
    c = 0
    for i, ch in enumerate(reversed(payload)):
        c = _VD[c][_VP[(i + 1) % 8][int(ch)]]
    return str(_VINV[c])


def verhoeff_valid(number: str) -> bool:
    if not number.isdigit():
        return False
    c = 0
    for i, ch in enumerate(reversed(number)):
        c = _VD[c][_VP[i % 8][int(ch)]]
    return c == 0


# --- per-kind fakes ------------------------------------------------------------

def fake_email(value: str, rng: random.Random) -> str:
    local, at, domain = value.rpartition("@")
    if not at:
        return shape(value, rng)
    labels = domain.split(".")
    new_domain = ".".join([shape(label, rng) for label in labels[:-1]] + labels[-1:])
    return f"{shape(local, rng)}@{new_domain}"


def fake_phone(value: str, rng: random.Random) -> str:
    # Keep the country code (+91) and the first national digit (6-9 for Indian mobiles),
    # so routing/validation logic sees the same kind of number.
    keep = 3 if value.startswith("+91") else (1 if value.startswith("+") else 0)
    i = keep
    while i < len(value) and not value[i].isdigit():
        i += 1
    return shape(value, rng, keep=min(i + 1, len(value)))


def fake_card(value: str, rng: random.Random) -> str:
    digits = re.sub(r"\D", "", value)
    if len(digits) < 2:
        return shape(value, rng)
    body = digits[0] + "".join(rng.choice(_DIGITS) for _ in range(len(digits) - 2))
    return _replace_digits(value, body + luhn_check_digit(body))


def fake_aadhaar(value: str, rng: random.Random) -> str:
    digits = re.sub(r"\D", "", value)
    if len(digits) != 12:
        return shape(value, rng)
    body = rng.choice("23456789") + "".join(rng.choice(_DIGITS) for _ in range(10))
    return _replace_digits(value, body + verhoeff_check_digit(body))


def fake_pan(value: str, rng: random.Random) -> str:
    out = shape(value, rng)
    if len(value) == 10:  # 4th char encodes holder type (P = person); keep it.
        out = out[:3] + value[3] + out[4:]
    return out


def fake_upi(value: str, rng: random.Random) -> str:
    local, at, handle = value.rpartition("@")
    if not at:
        return shape(value, rng)
    return f"{shape(local, rng)}@{handle}"  # PSP handle (okaxis, ybl) is not personal data


def fake_ip(value: str, rng: random.Random) -> str:
    try:
        ip = ipaddress.ip_address(value.strip())
    except ValueError:
        return shape(value, rng)
    if ip.version == 4:
        return f"10.{rng.randint(0, 255)}.{rng.randint(0, 255)}.{rng.randint(1, 254)}"
    return "fd00:" + ":".join(f"{rng.randint(0, 0xFFFF):x}" for _ in range(7))


_ISO_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(.*)$")
_DMY_DATE = re.compile(r"^(\d{2})([/-])(\d{2})\2(\d{4})(.*)$")


def fake_date(value: str, rng: random.Random) -> str:
    y, m, d = rng.randint(1950, 2005), rng.randint(1, 12), rng.randint(1, 28)
    iso = _ISO_DATE.match(value)
    if iso:
        return f"{y:04d}-{m:02d}-{d:02d}{iso.group(4)}"
    dmy = _DMY_DATE.match(value)
    if dmy:
        sep = dmy.group(2)
        return f"{d:02d}{sep}{m:02d}{sep}{y:04d}{dmy.group(5)}"
    return shape(value, rng)


def fake_number(value: int | float, rng: random.Random) -> int | float:
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        new = int(shape(str(abs(value)), rng))
        return -new if value < 0 else new
    if not math.isfinite(value):
        return value
    text = "".join(rng.choice(_DIGITS) if c.isdigit() else c for c in repr(abs(value)))
    new_f = float(text)
    return -new_f if value < 0 else new_f


_FAKERS = {
    "email": fake_email,
    "phone": fake_phone,
    "card": fake_card,
    "aadhaar": fake_aadhaar,
    "pan": fake_pan,
    "upi": fake_upi,
    "ip": fake_ip,
    "ipv4": fake_ip,
    "ipv6": fake_ip,
    "date": fake_date,
}


def fake_string(kind: str, value: str, rng: random.Random) -> str:
    faker = _FAKERS.get(kind)
    return faker(value, rng) if faker else shape(value, rng)
