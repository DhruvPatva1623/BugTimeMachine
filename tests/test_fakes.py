import re

from bugtime.core.fakes import (
    fake_aadhaar, fake_card, fake_email, fake_number, fake_pan, fake_phone,
    luhn_check_digit, luhn_valid, rng_for, shape, verhoeff_check_digit, verhoeff_valid,
)

SALT = b"test-salt"


def rng(v):
    return rng_for(SALT, v)


def test_luhn_known_values():
    assert luhn_valid("4111111111111111")
    assert not luhn_valid("4111111111111112")
    assert luhn_check_digit("7992739871") == "3"


def test_verhoeff_known_values():
    assert verhoeff_check_digit("236") == "3"
    assert verhoeff_valid("2363")
    assert not verhoeff_valid("2364")


def test_shape_keeps_classes_and_length():
    out = shape("Ab-12 x", rng("Ab-12 x"))
    assert len(out) == 7
    assert out[0].isupper() and out[1].islower() and out[2] == "-"
    assert out[3:5].isdigit() and out[3] != "0" and out[5] == " "


def test_deterministic():
    assert shape("hello", rng("hello")) == shape("hello", rng("hello"))
    assert shape("hello", rng_for(b"other", "hello")) != shape("hello", rng("hello"))


def test_card_stays_luhn_valid_and_same_layout():
    for card in ("4111 1111 1111 1111", "5500-0000-0000-0004", "378282246310005"):
        out = fake_card(card, rng(card))
        assert len(out) == len(card)
        assert re.sub(r"\d", "9", out) == re.sub(r"\d", "9", card)
        digits = re.sub(r"\D", "", out)
        assert luhn_valid(digits) and digits != re.sub(r"\D", "", card)
        assert digits[0] == re.sub(r"\D", "", card)[0]  # network prefix kept


def test_aadhaar_stays_verhoeff_valid():
    out = fake_aadhaar("2345 6789 0123", rng("x"))
    digits = out.replace(" ", "")
    assert len(digits) == 12 and digits[0] in "23456789" and verhoeff_valid(digits)
    assert out[4] == " "


def test_phone_keeps_country_code_and_first_digit():
    out = fake_phone("+91 98765 43210", rng("p"))
    assert out.startswith("+91 9") and len(out) == len("+91 98765 43210")
    assert out != "+91 98765 43210"


def test_email_keeps_structure():
    out = fake_email("priya.sharma@gmail.com", rng("e"))
    local, domain = out.split("@")
    assert len(local) == len("priya.sharma") and local[5] == "."
    assert domain.endswith(".com") and domain != "gmail.com"


def test_pan_keeps_holder_type():
    out = fake_pan("ABCPK1234Z", rng("pan"))
    assert re.fullmatch(r"[A-Z]{5}\d{4}[A-Z]", out) and out[3] == "P"


def test_number_keeps_magnitude_and_sign():
    out = fake_number(9876543210, rng("n"))
    assert len(str(out)) == 10
    assert fake_number(-123456789, rng("m")) < 0
    assert fake_number(True, rng("b")) is True
