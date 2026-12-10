#!/usr/bin/env python3
"""Verify Auto Catch/Auto Spin reference evidence in the Rasiel 0.441.0 ARM64 .so.

This is an inspection aid, not a patcher. It deliberately does not modify binaries
or assume that an observed string is itself an installed hook.
"""
from __future__ import annotations
import argparse
import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

EXPECTED_SHA256 = "6319560aa422991e9d77ab05830d02018fcc5487cb8c5d7e4694e6eeb37d7445"
STRINGS = {
    "onEncounterResult": 0x4962,
    "UseItemForEncounter": 0x5603,
    "BeginEncounter": 0x5617,
    "PoiItemSpinner": 0x578D,
    "CatchPokemonOutProto": 0x628F,
    "onEncounteredSpawn": 0x687A,
    "spin BasePoiSpinner.Spin": 0x6C79,
    "spin ckdn": 0x6D78,
    "spin PoiItemSpinner.Initialize": 0x7D64,
    "spinHalted": 0x8C80,
    "Auto Catch paused": 0x8CEA,
    "Spin Paused": 0x8D05,
    "StartEncounterButtonClicked": 0x8E53,
}
# The module base 70859 is inferred by matching slot 64's w22+0x643 key
# to the exact metadata-v39 index for BasePoiSpinner.Spin (72462). The other
# three slot keys independently land on the adjacent methods shown here.
WRAPPERS = {
    0x52408: "slot 64; key 70859+0x643=72462; holo-game.dll BasePoiSpinner.Spin",
    0x524E4: "slot 65; key 70859+0x740=72715; holo-game.dll PoiItemSpinner.coki",
    0x524F0: "slot 66; key 70859+0x741=72716; holo-game.dll PoiItemSpinner.cokj",
    0x52564: "slot 67; key 70859+0x745=72720; holo-game.dll .hgd.cojy",
}


def run(*args: str) -> str:
    p = subprocess.run(args, check=True, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return p.stdout


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("library", type=Path, help="0.441.0 libholomod.so")
    ap.add_argument("--allow-unpinned", action="store_true", help="inspect a different hash without failing")
    ap.add_argument("--objdump", default=shutil.which("llvm-objdump") or "llvm-objdump")
    args = ap.parse_args()
    data = args.library.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    print(f"SHA256 {digest}")
    if digest != EXPECTED_SHA256 and not args.allow_unpinned:
        print(f"ERROR: expected pinned 0.441.0 library {EXPECTED_SHA256}; refusing to interpret offsets", file=sys.stderr)
        return 2

    strings_out = run("strings", "-a", "-t", "x", str(args.library))
    found = {}
    for line in strings_out.splitlines():
        m = re.match(r"\s*([0-9a-fA-F]+)\s+(.*)$", line)
        if m:
            found[int(m.group(1), 16)] = m.group(2)
    for label, off in STRINGS.items():
        actual = found.get(off)
        if actual is None:
            print(f"MISSING STRING @ {off:#x}: {label}")
        else:
            print(f"STRING {off:#x}: {actual}")

    dis = run(args.objdump, "-d", "--arch=aarch64", str(args.library))
    lines = dis.splitlines()
    xrefs: dict[int, list[str]] = {off: [] for off in STRINGS.values()}
    for i, line in enumerate(lines):
        m = re.search(r"\\badrp\\s+(x\\d+),\\s*(0x[0-9a-fA-F]+)", line)
        if not m:
            continue
        reg = m.group(1)
        page = int(m.group(2), 16) & ~0xFFF
        for j in range(i + 1, min(i + 8, len(lines))):
            a = re.search(r"\\badd\\s+(x\\d+),\\s*" + re.escape(reg) + r",\\s*#(0x[0-9a-fA-F]+|\\d+)", lines[j])
            if a:
                addr = page + int(a.group(2), 0)
                if addr in xrefs:
                    xrefs[addr].append(f"{line.strip()} | {lines[j].strip()}")
                break
    for label, off in STRINGS.items():
        for ref in xrefs[off]:
            print(f"XREF {label} @ {off:#x}: {ref}")

    for address, description in WRAPPERS.items():
        print(f"WRAPPER {address:#x}: {description}")
        refs = []
        for i, line in enumerate(lines):
            m = re.search(r"\\badrp\\s+(x\\d+),\\s*(0x[0-9a-fA-F]+)", line)
            if not m:
                continue
            reg = m.group(1)
            page = int(m.group(2), 16) & ~0xFFF
            for j in range(i + 1, min(i + 8, len(lines))):
                a = re.search(r"\\badd\\s+(x\\d+),\\s*" + re.escape(reg) + r",\\s*#(0x[0-9a-fA-F]+|\\d+)", lines[j])
                if a:
                    if page + int(a.group(2), 0) == address:
                        refs.append(f"{line.strip()} | {lines[j].strip()}")
                    break
        for ref in refs:
            print(f"  INSTALL-REFERENCE: {ref}")
    print("NOTE: xrefs and wrapper pointers are static evidence only; runtime installation and behavior still require device validation.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
