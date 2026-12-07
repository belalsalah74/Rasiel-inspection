#!/usr/bin/env python3
"""Repair libholomod.so's embedded Il2CppCodeGenModule lookup table for GO 0.439.0 ARM64."""
from __future__ import annotations
import hashlib
import pathlib
import struct

ORIGINAL_SHA256 = "f6dd8f42cec06168316399b2d99e6037fe5cb2254a1f3da50846965a25cc2e53"
REPAIRED_SHA256 = "1fe6cd2ffbf5445ac3efaf78a5412a7656d268bc255f92521b4a67163aeab302"
TABLE_OFFSET = 0x2270
TABLE_END = 0x2350
RECORD_SIZE = 16
# (MethodDefinition start, MethodDefinition count, resolver offset)
# JNI_OnLoad uses an anchor at load_bias + 0x4000 and adds
# (method_key - method_start) * 8 before applying resolver_offset.
# Thus resolver_offset = CodeGenModule.methodPointers_VA - 0x4000.
DESCRIPTORS = (
    (0x00000, 0x124A2, 0x0EAAAA10),  # holo-game.dll
    (0x124A2, 0x0CE51, 0x0EB3E918),  # holo-protos.dll
    (0x2F07F, 0x00E9F, 0x0EAA3518),  # holo-game-vnext-battle.dll
    (0x2FF1E, 0x00CD4, 0x0F173B20),  # System.Data.dll
    (0x333C6, 0x00E11, 0x0F227900),  # Zenject.dll
    (0x38ED0, 0x00813, 0x0F22EA48),  # Zeppelin.dll
    (0x39CAD, 0x00842, 0x0EA81798),  # FMODUnity.dll
    (0x3E71B, 0x00380, 0x0EAA0718),  # holo-game-ui.dll
    (0x3EA9B, 0x002AE, 0x0F131B40),  # Niantic.Platform.Auth.Android.dll
    (0x3FA6D, 0x002BB, 0x0EA8AB10),  # holo-firstpass.dll
    (0x40695, 0x0035B, 0x0F134C78),  # Niantic.Platform.GameMapObject.dll
    (0x411DE, 0x00347, 0x0F19D9A0),  # Unity.Collections.dll
    (0x43276, 0x001E6, 0x0F19A900),  # UAP.dll
    (0x464B7, 0x0013B, 0x0F1330E0),  # Niantic.Platform.Auth.Core.dll
)

def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def replace_pin(path: pathlib.Path, old: str, new: str) -> None:
    content = path.read_text(encoding="utf-8")
    count = content.count(old)
    if count == 0 and new in content:
        return
    if count != 1:
        raise RuntimeError(f"Expected one {old!r} in {path}, found {count}")
    path.write_text(content.replace(old, new), encoding="utf-8")

def main() -> None:
    project = pathlib.Path(__file__).resolve().parents[1]
    asset = project / "app/src/main/assets/libholomod.so"
    data = asset.read_bytes()
    actual = digest(data)
    if actual == ORIGINAL_SHA256:
        if TABLE_OFFSET + len(DESCRIPTORS) * RECORD_SIZE != TABLE_END:
            raise RuntimeError("Unexpected resolver table size")
        patched = bytearray(data)
        for index, descriptor in enumerate(DESCRIPTORS):
            start, count, offset = descriptor
            if count <= 0:
                raise RuntimeError(f"Empty range at descriptor {index}")
            if 0x4000 + offset <= 0x4000:
                raise RuntimeError(f"Invalid base offset at descriptor {index}")
            struct.pack_into("<IIQ", patched, TABLE_OFFSET + index * RECORD_SIZE,
                             start, count, offset)
        data = bytes(patched)
        actual = digest(data)
        if actual != REPAIRED_SHA256:
            raise RuntimeError(f"Unexpected repaired SHA-256: {actual}")
        asset.write_bytes(data)
        print("Patched embedded resolver range table.")
    elif actual == REPAIRED_SHA256:
        print("Resolver table already repaired; no binary change needed.")
    else:
        raise RuntimeError(f"Unrecognized libholomod.so hash {actual}; refusing to patch.")

    # Verify the exact descriptor bytes and native resolver anchor relationship.
    for index, (start, count, offset) in enumerate(DESCRIPTORS):
        actual_descriptor = struct.unpack_from("<IIQ", data, TABLE_OFFSET + index * RECORD_SIZE)
        if actual_descriptor != (start, count, offset):
            raise RuntimeError(f"Descriptor {index} failed read-back verification")
    if TABLE_END > len(data):
        raise RuntimeError("Resolver table is outside the native library")

    java = project / "app/src/main/java/dev/rasiel/bootstrap/RasielEntry.java"
    manifest = project / "PAYLOAD_SHA256.txt"
    replace_pin(java, ORIGINAL_SHA256, REPAIRED_SHA256)
    replace_pin(manifest, ORIGINAL_SHA256 + "  libholomod.so",
                REPAIRED_SHA256 + "  libholomod.so")
    print(f"Repaired libholomod.so SHA-256: {REPAIRED_SHA256}")

if __name__ == "__main__":
    main()
