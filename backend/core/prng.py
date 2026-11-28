"""Deterministic PRNG helpers ported bit-for-bit from scripts/seed-sample-offers.ts
so seeded sample data matches the TS backend exactly."""

FNV_OFFSET = 0x811C9DC5
FNV_PRIME = 0x01000193
MASK32 = 0xFFFFFFFF


def fnv1a(s: str) -> int:
    """FNV-1a over UTF-16 code units (== Python code points for the BMP-only
    ids/titles this app uses), returned as unsigned 32-bit."""
    h = FNV_OFFSET
    for ch in s:
        h ^= ord(ch)
        h = (h * FNV_PRIME) & MASK32
    return h


def mulberry32(seed: int):
    """mulberry32 PRNG — exact port of the TS closure (Math.imul / >>> as 32-bit masks)."""
    a = seed & MASK32

    def rnd() -> float:
        nonlocal a
        a = (a + 0x6D2B79F5) & MASK32
        t = (a ^ (a >> 15)) & MASK32
        t = (t * (a | 1)) & MASK32
        inner = ((t ^ (t >> 7)) & MASK32) * ((t | 61) & MASK32)
        t = ((t + inner) & MASK32) ^ t
        t &= MASK32
        return ((t ^ (t >> 14)) & MASK32) / 4294967296

    return rnd
