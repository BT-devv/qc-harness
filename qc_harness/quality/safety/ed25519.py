"""
Pure Python RFC 8032 Ed25519 implementation using only Python standard library.
Provides asymmetric public-key signature creation and verification for approval authority isolation.
"""
import hashlib
import os
from typing import Tuple

# Curve25519 parameters
_P = 2**255 - 19
_Q = 2**252 + 27742317777372353535851937790883648493
_D = -121665 * pow(121666, -1, _P) % _P
_I = pow(2, (_P - 1) // 4, _P)


def _inv(z: int) -> int:
    return pow(z, _P - 2, _P)


def _xrecover(y: int) -> int:
    xx = (y * y - 1) * _inv(_D * y * y + 1)
    x = pow(xx, (_P + 3) // 8, _P)
    if (x * x - xx) % _P != 0:
        x = (x * _I) % _P
    if x % 2 != 0:
        x = _P - x
    return x


_BY = 4 * _inv(5) % _P
_BX = _xrecover(_BY)
_B = (_BX, _BY)


def _edwards_add(p1: Tuple[int, int], p2: Tuple[int, int]) -> Tuple[int, int]:
    x1, y1 = p1
    x2, y2 = p2
    denom_x = (1 + _D * x1 * x2 * y1 * y2) % _P
    denom_y = (1 - _D * x1 * x2 * y1 * y2) % _P
    x3 = (x1 * y2 + x2 * y1) * _inv(denom_x) % _P
    y3 = (y1 * y2 + x1 * x2) * _inv(denom_y) % _P
    return (x3, y3)


def _scalarmult(pt: Tuple[int, int], e: int) -> Tuple[int, int]:
    if e == 0:
        return (0, 1)
    q = _scalarmult(pt, e // 2)
    q = _edwards_add(q, q)
    if e & 1:
        q = _edwards_add(q, pt)
    return q


def _encodepoint(pt: Tuple[int, int]) -> bytes:
    x, y = pt
    b = bytearray(y.to_bytes(32, "little"))
    if x & 1:
        b[31] |= 0x80
    return bytes(b)


def _decodepoint(s: bytes) -> Tuple[int, int]:
    if len(s) != 32:
        raise ValueError("Invalid encoded point length")
    y = int.from_bytes(s[:32], "little") & ((1 << 255) - 1)
    x = _xrecover(y)
    if (x & 1) != ((s[31] >> 7) & 1):
        x = _P - x
    return (x, y)


def _clamp(k: bytes) -> int:
    b = bytearray(k)
    b[0] &= 248
    b[31] &= 127
    b[31] |= 64
    return int.from_bytes(b, "little")


def public_key_from_seed(seed: bytes) -> bytes:
    """Derive 32-byte Ed25519 public key from a 32-byte private key seed."""
    if len(seed) != 32:
        raise ValueError("Private key seed must be exactly 32 bytes.")
    h = hashlib.sha512(seed).digest()
    a = _clamp(h[:32])
    a_pt = _scalarmult(_B, a)
    return _encodepoint(a_pt)


def generate_keypair() -> Tuple[bytes, bytes]:
    """Generate a new random (private_seed, public_key) pair."""
    seed = os.urandom(32)
    pub = public_key_from_seed(seed)
    return seed, pub


def ed25519_sign(private_seed: bytes, message: bytes) -> bytes:
    """Sign message using 32-byte private seed. Returns 64-byte signature."""
    if len(private_seed) != 32:
        raise ValueError("Private key seed must be exactly 32 bytes.")
    h = hashlib.sha512(private_seed).digest()
    a = _clamp(h[:32])
    prefix = h[32:]
    a_bytes = _encodepoint(_scalarmult(_B, a))
    r = int.from_bytes(hashlib.sha512(prefix + message).digest(), "little") % _Q
    r_pt = _scalarmult(_B, r)
    r_bytes = _encodepoint(r_pt)
    k = int.from_bytes(hashlib.sha512(r_bytes + a_bytes + message).digest(), "little") % _Q
    s = (r + k * a) % _Q
    return r_bytes + s.to_bytes(32, "little")


def ed25519_verify(public_key: bytes, message: bytes, signature: bytes) -> bool:
    """Verify 64-byte signature against 32-byte public key and message."""
    if len(public_key) != 32 or len(signature) != 64:
        return False
    r_bytes = signature[:32]
    s = int.from_bytes(signature[32:], "little")
    if s >= _Q:
        return False
    try:
        a_pt = _decodepoint(public_key)
        r_pt = _decodepoint(r_bytes)
        k = int.from_bytes(hashlib.sha512(r_bytes + public_key + message).digest(), "little") % _Q
        lhs = _encodepoint(_scalarmult(_B, s))
        rhs = _encodepoint(_edwards_add(r_pt, _scalarmult(a_pt, k)))
        return lhs == rhs
    except Exception:
        return False
