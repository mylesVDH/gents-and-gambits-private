"""Address codes: a host's IPv4 address and port as a short code friends type instead of an IP.

Same Wi-Fi and router hosting show one of these in the lobby (the join-code server has its own 5-letter codes,
game/wsrelay.py). A code only hides the address: friends still need to reach it (same network, or an open port).

    default port 47474   8 letters  7KQM-2XA9        (32 address bits + 8 check bits)
    any other port      11 letters  R4WT-9HCK-Q2M    (48 address + port bits + 7 check bits)

The address is scrambled first, so two neighbouring addresses give unrelated codes, and the check bits catch
almost every typo (decode() returns None).
"""
import ipaddress
import zlib

from .net import DEFAULT_PORT

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I (same as the join-code server)
_IDX = {c: i for i, c in enumerate(ALPHABET)}
_M32 = 0xFFFFFFFF
_SALT, _K1, _K2 = 0x5A17C3E9, 0x9E3779B1, 0x85EBCA6B
_K1_INV, _K2_INV = pow(_K1, -1, 1 << 32), pow(_K2, -1, 1 << 32)
SHORT, LONG = 8, 11


def _mix(x):
    x ^= _SALT
    x = (x * _K1) & _M32
    x ^= x >> 16
    x = (x * _K2) & _M32
    return x ^ (x >> 16)


def _unmix(x):
    x ^= x >> 16
    x = (x * _K2_INV) & _M32
    x ^= x >> 16
    x = (x * _K1_INV) & _M32
    return x ^ _SALT


def _check(value, nbytes, bits):
    return zlib.crc32(value.to_bytes(nbytes, "big") + b"gents") & ((1 << bits) - 1)


def _letters(value, n):
    out = []
    for _ in range(n):
        out.append(ALPHABET[value & 31])
        value >>= 5
    return "".join(reversed(out))


def _group(s):
    return "-".join(s[i:i + 4] for i in range(0, len(s), 4))


def _clean(text):
    return "".join(ch for ch in str(text).upper() if ch not in "- ")


def encode(ip, port=DEFAULT_PORT):
    """The code for an IPv4 address and port."""
    x = _mix(int(ipaddress.IPv4Address(ip)))
    if int(port) == DEFAULT_PORT:
        return _group(_letters(x << 8 | _check(x, 4, 8), SHORT))
    v = x << 16 | (int(port) ^ (x & 0xFFFF))
    return _group(_letters(v << 7 | _check(v, 6, 7), LONG))


def looks_like(text):
    """True for something shaped like an address code (not a 5-letter join code, not an IP)."""
    c = _clean(text)
    return len(c) in (SHORT, LONG) and all(ch in _IDX for ch in c)


def decode(text):
    """(ip, port) for a code, or None when it isn't one (or has a typo)."""
    c = _clean(text)
    if not looks_like(c):
        return None
    v = 0
    for ch in c:
        v = v << 5 | _IDX[ch]
    if len(c) == SHORT:
        x, chk = v >> 8, v & 0xFF
        if _check(x, 4, 8) != chk:
            return None
        return str(ipaddress.IPv4Address(_unmix(x))), DEFAULT_PORT
    payload, chk = v >> 7, v & 0x7F
    if payload >> 48 or _check(payload, 6, 7) != chk:
        return None
    x = payload >> 16
    port = (payload & 0xFFFF) ^ (x & 0xFFFF)
    return str(ipaddress.IPv4Address(_unmix(x))), port
