#!/usr/bin/env python3
"""Fail closed for one invalid native hook target found in the 0.439.0 payload.

The original hook installer dereferences the value resolved for module 2,
offset 0xA3EC. On the supplied Morphe build it resolves to 0x2, then crashes
at libholomod.so+0x311B0. The nativeInit caller already treats -1 as a
non-fatal "hook unavailable" result and continues with the remaining hooks.

This script replaces only the BL at VMA 0x2BFD0 with 'mov w0, #-1'.
The caller's existing cmn/b.eq sequence then follows its failure path.
"""
from __future__ import annotations

import hashlib
import struct
import sys
from pathlib import Path

ORIGINAL_SHA256 = "f6dd8f42cec06168316399b2d99e6037fe5cb2254a1f3da50846965a25cc2e53"
PATCHED_SHA256 = "f2aa6cd1603a2f2b048b41f432ef8b36699d7eabf9c3689a39244b5834595e53"
# PT_LOAD #2 has p_offset=0x11094 and p_vaddr=0x21094 (delta 0x10000).
CALLSITE_VMA = 0x2BFD0
FILE_OFFSET = CALLSITE_VMA - 0x10000
EXPECTED = bytes.fromhex("43140094")  # bl 0x310dc
PATCH = bytes.fromhex("00008012")     # mov w0, #-1


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def patch(path: Path) -> None:
    data = bytearray(path.read_bytes())
    current = sha256(data)
    if current == PATCHED_SHA256:
        print("Native hook guard already applied.")
        return
    if current != ORIGINAL_SHA256:
        raise SystemExit(
            f"Unexpected libholomod.so SHA-256: {current}; "
            f"expected {ORIGINAL_SHA256} or already-patched {PATCHED_SHA256}"
        )
    if len(data) < FILE_OFFSET + 4:
        raise SystemExit("libholomod.so is truncated")
    if data[:4] != bytes((0x7F, 0x45, 0x4C, 0x46)) or struct.unpack_from("<H", data, 18)[0] != 183:
        raise SystemExit("Expected an AArch64 ELF shared library")
    if data[FILE_OFFSET:FILE_OFFSET + 4] != EXPECTED:
        raise SystemExit(
            "Hook callsite bytes do not match the analyzed 0.439.0 payload: "
            + data[FILE_OFFSET:FILE_OFFSET + 4].hex()
        )

    # The following caller code must remain intact: cmn w0, #1; b.eq 0x2bff0.
    if data[FILE_OFFSET + 4:FILE_OFFSET + 12] != bytes.fromhex("1f040031c0000054"):
        raise SystemExit("Unexpected nativeInit hook-failure handling at callsite")

    data[FILE_OFFSET:FILE_OFFSET + 4] = PATCH
    result = bytes(data)
    actual = sha256(result)
    if actual != PATCHED_SHA256:
        raise SystemExit(f"Patched payload hash mismatch: {actual}")
    path.write_bytes(result)
    print("Guarded module=2 hook at offset 0xA3EC; remaining hooks are unchanged.")
    print("SHA-256:", actual)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: patch_native_init.py <libholomod.so>")
    patch(Path(sys.argv[1]))
