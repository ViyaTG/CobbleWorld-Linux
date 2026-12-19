"""Pure-Python cryptographic verification: SHA hashes and Minisign (Ed25519 + BLAKE2b-512)."""

from __future__ import annotations

import base64
import hashlib
from pathlib import Path
from typing import Iterable

# ---- Pure-Python RFC 8032 Ed25519 Verification ----
# Curve25519 constants
_P = 2**255 - 19
_L = 2**252 + 27742317777372353535851937790883648493
_D = (-121665 * pow(121666, _P - 2, _P)) % _P
_I = pow(2, (_P - 1) // 4, _P)


def _ed_xrecover(y: int) -> int:
    xx = (y * y - 1) * pow(_D * y * y + 1, _P - 2, _P) % _P
    x = pow(xx, (_P + 3) // 8, _P)
    if (x * x - xx) % _P != 0:
        x = (x * _I) % _P
    if (x * x - xx) % _P != 0:
        raise ValueError("Invalid Ed25519 point")
    if x % 2 != 0:
        x = _P - x
    return x


_BY = 4 * pow(5, _P - 2, _P) % _P
_BX = _ed_xrecover(_BY)
_B = (_BX, _BY, 1, (_BX * _BY) % _P)
_ZERO = (0, 1, 1, 0)


def _ed_add(p1: tuple[int, int, int, int], p2: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    x1, y1, z1, t1 = p1
    x2, y2, z2, t2 = p2
    a = ((y1 - x1) * (y2 - x2)) % _P
    b = ((y1 + x1) * (y2 + x2)) % _P
    c = (2 * t1 * t2 * _D) % _P
    d = (2 * z1 * z2) % _P
    e = (b - a) % _P
    f = (d - c) % _P
    g = (d + c) % _P
    h = (b + a) % _P
    return ((e * f) % _P, (g * h) % _P, (f * g) % _P, (e * h) % _P)


def _ed_mul(p: tuple[int, int, int, int], e: int) -> tuple[int, int, int, int]:
    acc = _ZERO
    addend = p
    while e > 0:
        if e & 1:
            acc = _ed_add(acc, addend)
        addend = _ed_add(addend, addend)
        e >>= 1
    return acc


def _ed_decode_point(raw: bytes) -> tuple[int, int, int, int]:
    if len(raw) != 32:
        raise ValueError("Ed25519 point must be 32 bytes")
    y_int = int.from_bytes(raw, "little")
    sign = (y_int >> 255) & 1
    y = y_int & ((1 << 255) - 1)
    if y >= _P:
        raise ValueError("Ed25519 y coordinate out of range")
    x = _ed_xrecover(y)
    if (x & 1) != sign:
        if x == 0:
            raise ValueError("Invalid Ed25519 sign bit for x=0")
        x = _P - x
    return (x, y, 1, (x * y) % _P)


def _ed_encode_point(p: tuple[int, int, int, int]) -> bytes:
    x, y, z, _ = p
    zi = pow(z, _P - 2, _P)
    x = (x * zi) % _P
    y = (y * zi) % _P
    val = y | ((x & 1) << 255)
    return val.to_bytes(32, "little")


def ed25519_verify(public_key: bytes, message: bytes, signature: bytes) -> bool:
    """Verify an RFC 8032 Ed25519 signature."""
    if len(public_key) != 32 or len(signature) != 64:
        return False
    try:
        r_bytes = signature[:32]
        s = int.from_bytes(signature[32:], "little")
        if s >= _L:
            return False
        a_pt = _ed_decode_point(public_key)
        r_pt = _ed_decode_point(r_bytes)
        h = int.from_bytes(hashlib.sha512(r_bytes + public_key + message).digest(), "little") % _L
        lhs = _ed_mul(_B, s)
        rhs = _ed_add(r_pt, _ed_mul(a_pt, h))
        return _ed_encode_point(lhs) == _ed_encode_point(rhs)
    except Exception:
        return False


def parse_minisign_pubkey(pubkey_b64: str) -> tuple[bytes, bytes]:
    """Return (key_id, ed25519_pubkey_32bytes) from a base64 minisign public key string."""
    raw = base64.b64decode(pubkey_b64.strip())
    if len(raw) != 42 or raw[:2] != b"Ed":
        raise ValueError("Invalid minisign public key")
    return raw[2:10], raw[10:42]


def verify_minisign(
    data: bytes,
    minisig_text: str,
    public_keys: Iterable[str],
    expected_trusted_comment: str | None = None,
) -> tuple[bool, str]:
    """Verify a Minisign signature (supports legacy 'Ed' and prehashed 'ED' BLAKE2b-512)."""
    lines = [ln.strip() for ln in minisig_text.strip().splitlines() if ln.strip()]
    if len(lines) != 4:
        return False, "Minisign signature must have 4 lines"
    if not lines[0].startswith("untrusted comment:"):
        return False, "Missing untrusted comment line"
    if not lines[2].startswith("trusted comment:"):
        return False, "Missing trusted comment line"

    trusted_comment = lines[2][len("trusted comment:"):].strip()
    if expected_trusted_comment is not None and trusted_comment != expected_trusted_comment:
        return False, f"Unexpected trusted comment: {trusted_comment!r}"

    try:
        sig_blob = base64.b64decode(lines[1])
        global_sig = base64.b64decode(lines[3])
    except Exception as exc:
        return False, f"Invalid base64 in signature: {exc}"

    if len(sig_blob) != 74 or len(global_sig) != 64:
        return False, "Invalid signature length"

    alg = sig_blob[:2]
    sig_key_id = sig_blob[2:10]
    signature = sig_blob[10:74]

    if alg == b"ED":
        payload = hashlib.blake2b(data, digest_size=64).digest()
    elif alg == b"Ed":
        payload = data
    else:
        return False, f"Unsupported minisign algorithm: {alg!r}"

    matched_key: bytes | None = None
    for pk_b64 in public_keys:
        key_id, pk_bytes = parse_minisign_pubkey(pk_b64)
        if key_id == sig_key_id:
            matched_key = pk_bytes
            break

    if matched_key is None:
        return False, "Signature key ID does not match any trusted CobbleWorld public key"

    if not ed25519_verify(matched_key, payload, signature):
        return False, "Primary Minisign Ed25519 signature verification failed"

    global_msg = signature + trusted_comment.encode("utf-8")
    if not ed25519_verify(matched_key, global_msg, global_sig):
        return False, "Global trusted comment signature verification failed"

    return True, trusted_comment


def file_hash(path: Path, algorithm: str = "sha256") -> str:
    """Compute hex digest of a file using streaming reads."""
    h = hashlib.new(algorithm)
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_file_hashes(path: Path, hashes: dict[str, str]) -> bool:
    """Verify a file against all provided hashes (prefers sha512/sha256/sha1)."""
    if not path.is_file():
        return False
    for alg in ("sha512", "sha256", "sha1"):
        expected = hashes.get(alg)
        if expected:
            actual = file_hash(path, alg)
            if actual.lower() != expected.lower():
                return False
    return True
