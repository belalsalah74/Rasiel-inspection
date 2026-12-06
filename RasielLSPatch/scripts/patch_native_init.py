#!/usr/bin/env python3
"""Fail closed when the 0.439.0 native hook resolver returns an invalid pointer.

The supplied Morphe build previously resolved hook targets to the low pointer
0x2. The resolver only rejected NULL before reading the target's first
instruction, so it faulted at libholomod.so+0x311B0. Reports now show this for
more than one module/offset (module 2 + 0xA3EC and module 3 + 0xA37E).

The resolver already has an error path at VMA 0x31218 that logs the failed
lookup and returns -1. Every caller checks for -1 and skips that unavailable
hook while continuing initialization.

This patch replaces the NULL-only check + unsafe dereference with:
    cmp x20, #0x10000
    b.lo 0x31218

Real executable mappings in this 64-bit Android process are well above 64 KiB;
low values such as 0x2 are invalid and now take the existing safe error path.
"""
from __future__ import annotations

import hashlib
import struct
import sys
from pathlib import Path

ORIGINAL_SHA256 = "f6dd8f42cec06168316399b2d99e6037fe5cb2254a1f3da50846965a25cc2e53"
PATCHED_SHA256 = "359cf1b0d6fcc553c802eeedc06281472e6b030de629fb119e37da8d5298e6ec"

# PT_LOAD #2 maps VMA 0x21094 at file offset 0x11094 (delta 0x10000).
PATCH_VMA = 0x311AC
FILE_OFFSET = PATCH_VMA - 0x10000
EXPECTED = bytes.fromhex("740300b4890240b9")  # cbz x20, error; ldr w9, [x20]
PATCH = bytes.fromhex("9f4240f143030054")     # cmp x20, #0x10000; b.lo 0x31218

# Verify the two observed failing lookup callsites still use the resolver and
# have the caller's existing -1 handling before changing the shared resolver.
OBSERVED_CALLSITES = (
    (0x2BFD0, bytes.fromhex("43140094"), "module 2 / offset 0xA3EC"),
    (0x2C018, bytes.fromhex("31140094"), "module 3 / offset 0xA37E"),
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_offset(vma: int) -> int:
    return vma - 0x10000


def patch(path: Path) -> None:
    data = bytearray(path.read_bytes())
    current = sha256(data)

    if current == PATCHED_SHA256:
        print("Native low-pointer guard already applied.")
        return
    if current != ORIGINAL_SHA256:
        raise SystemExit(
            f"Unexpected libholomod.so SHA-256: {current}; "
            f"expected {ORIGINAL_SHA256} or already-patched {PATCHED_SHA256}"
        )
    if len(data) < FILE_OFFSET + len(EXPECTED):
        raise SystemExit("libholomod.so is truncated")
    if data[:4] != bytes((0x7F, 0x45, 0x4C, 0x46)):
        raise SystemExit("Expected an ELF shared library")
    if struct.unpack_from("<H", data, 18)[0] != 183:
        raise SystemExit("Expected an AArch64 ELF shared library")

    for vma, expected_call, description in OBSERVED_CALLSITES:
        offset = file_offset(vma)
        if data[offset:offset + 4] != expected_call:
            raise SystemExit(
                f"Unexpected resolver callsite for {description}: "
                f"{data[offset:offset + 4].hex()}"
            )
        if data[offset + 4:offset + 12] != bytes.fromhex("1f040031c0000054"):
            raise SystemExit(
                f"Caller no longer has the expected -1 skip path for {description}"
            )

    # The existing resolver's error block at 0x31218 must still return -1.
    error_offset = file_offset(0x31218)
    if data[error_offset:error_offset + 4] != bytes.fromhex("627e4093"):
        raise SystemExit("Unexpected native resolver error block at 0x31218")
    if data[file_offset(0x31230):file_offset(0x31234)] != bytes.fromhex("00008012"):
        raise SystemExit("Native resolver error path no longer returns -1")

    if data[FILE_OFFSET:FILE_OFFSET + len(EXPECTED)] != EXPECTED:
        raise SystemExit(
            "Native resolver guard bytes do not match the analyzed 0.439.0 payload: "
            + data[FILE_OFFSET:FILE_OFFSET + len(EXPECTED)].hex()
        )

    data[FILE_OFFSET:FILE_OFFSET + len(PATCH)] = PATCH
    result = bytes(data)
    actual = sha256(result)
    if actual != PATCHED_SHA256:
        raise SystemExit(f"Patched payload hash mismatch: {actual}")

    path.write_bytes(result)
    print("Added low-pointer guard to the shared native hook resolver.")
    print("Invalid lookup targets now return -1 and are skipped.")
    print("SHA-256:", actual)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: patch_native_init.py <libholomod.so>")
    patch(Path(sys.argv[1]))
