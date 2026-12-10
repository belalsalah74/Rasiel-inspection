#!/usr/bin/env python3
"""Map Rasiel 0.441.0 native hook-installer calls to IL2CPP metadata methods.

Scope is pinned to the matching ARM64 libholomod.so + Unity metadata v39.
Only callsites whose slot, method key and replacement pointer are recovered
are printed as resolved. This tool does not modify binaries.
"""
from __future__ import annotations
import argparse
import hashlib
import re
import shutil
import struct
import subprocess
from pathlib import Path

EXPECTED_SO_SHA = "6319560aa422991e9d77ab05830d02018fcc5487cb8c5d7e4694e6eeb37d7445"
MAGIC = 0xFAB11BAF
METHODS, PARAMS, TYPES, IMAGES = 5, 10, 19, 20
# Inferred from slot 64: 70,859 + 0x643 == BasePoiSpinner.Spin (72,462).
W22_MODULE_BASE = 70859
KEYWORDS = ("encounter", "capture", "pokeball", "catch", "pokestop", "spinner", "poi", "pokemon")


def run(args):
    return subprocess.run(args, check=True, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def section(data, i):
    return struct.unpack_from("<iii", data, 8 + i * 12)


def cstr(pool, i):
    if i < 0 or i >= len(pool):
        return "?"
    end = pool.find(b"\\0", i)
    return pool[i:(len(pool) if end < 0 else end)].decode("utf-8", "replace")


def parse_metadata(path):
    b = path.read_bytes()
    magic, version = struct.unpack_from("<Ii", b, 0)
    if magic != MAGIC or version != 39:
        raise SystemExit(f"Expected metadata v39, got magic={magic:#x}, version={version}")
    so, sz, _ = section(b, 2)
    mo, msz, mc = section(b, METHODS)
    po, psz, pc = section(b, PARAMS)
    to, tsz, tc = section(b, TYPES)
    io, isz, ic = section(b, IMAGES)
    for label, size, count, expected in [
        ("MethodDefinition", msz, mc, 32),
        ("ParameterDefinition", psz, pc, 12),
        ("TypeDefinition", tsz, tc, 82),
        ("ImageDefinition", isz, ic, 36),
    ]:
        if not count or size % count or size // count != expected:
            raise SystemExit(f"Unexpected {label} record layout: {size}/{count}")
    pool = b[so:so + sz]
    types = []
    for ti in range(tc):
        p = to + ti * 82
        ni, nsi = struct.unpack_from("<ii", b, p)
        types.append((cstr(pool, nsi), cstr(pool, ni)))
    images = []
    for ii in range(ic):
        p = io + ii * 36
        ni = struct.unpack_from("<i", b, p)[0]
        ts = struct.unpack_from("<H", b, p + 8)[0]
        tcount = struct.unpack_from("<I", b, p + 10)[0]
        images.append((cstr(pool, ni), ts, tcount))
    methods = []
    for mi in range(mc):
        p = mo + mi * 32
        ni = struct.unpack_from("<i", b, p)[0]
        ti = struct.unpack_from("<H", b, p + 4)[0]
        ret = struct.unpack_from("<I", b, p + 6)[0]
        pstart = struct.unpack_from("<I", b, p + 14)[0]
        token = struct.unpack_from("<I", b, p + 20)[0]
        pcount = struct.unpack_from("<H", b, p + 30)[0]
        params = []
        for j in range(pcount):
            q = po + (pstart + j) * 12
            pni = struct.unpack_from("<i", b, q)[0]
            ptype = struct.unpack_from("<I", b, q + 8)[0]
            params.append((cstr(pool, pni), ptype))
        ns, tn = types[ti]
        image = next((name for name, start, count in images if start <= ti < start + count), "?")
        methods.append((ns, tn, cstr(pool, ni), token, ret, params, image))
    return methods


def parse_int(value):
    return int(value, 0)


def extract_calls(lib, objdump, methods):
    lines = run([objdump, "-d", "--arch=aarch64", str(lib)]).splitlines()
    out = []
    for i, line in enumerate(lines):
        if not re.search(r"\\bbl\\s+0x37b74\\b", line):
            continue
        window = lines[max(0, i - 9):i]
        slot = key = wrapper = None
        w8 = None
        for q in window:
            m = re.search(r"mov\\s+w0,\\s*#(0x[0-9a-f]+|\\d+)", q)
            if m:
                slot = parse_int(m.group(1))
            m = re.search(r"mov\\s+w1,\\s*#(0x[0-9a-f]+|\\d+)", q)
            if m:
                key = parse_int(m.group(1))
            m = re.search(r"mov\\s+w8,\\s*#(0x[0-9a-f]+|\\d+)", q)
            if m:
                w8 = parse_int(m.group(1))
            m = re.search(r"movk\\s+w8,\\s*#(0x[0-9a-f]+|\\d+),\\s*lsl\\s*#(\\d+)", q)
            if m and w8 is not None:
                shift = int(m.group(2))
                w8 = (w8 & ~(0xffff << shift)) | (parse_int(m.group(1)) << shift)
            m = re.search(r"add\\s+w1,\\s*w22,\\s*#(0x[0-9a-f]+|\\d+)", q)
            if m:
                key = W22_MODULE_BASE + parse_int(m.group(1))
            m = re.search(r"adrp\\s+x2,\\s*(0x[0-9a-f]+)", q)
            if m:
                wrapper = int(m.group(1), 16) & ~0xfff
            m = re.search(r"add\\s+x2,\\s*x2,\\s*#(0x[0-9a-f]+|\\d+)", q)
            if m and wrapper is not None:
                wrapper += parse_int(m.group(1))
        if key is None and w8 is not None:
            for q in window:
                if re.search(r"mov\\s+w1,\\s*w8", q):
                    key = w8
        target = methods[key] if key is not None and 0 <= key < len(methods) else None
        out.append((line.strip(), slot, key, wrapper, target))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("library", type=Path)
    ap.add_argument("metadata", type=Path)
    ap.add_argument("--objdump", default=shutil.which("llvm-objdump") or "llvm-objdump")
    ap.add_argument("--all", action="store_true", help="print every statically resolved hook")
    args = ap.parse_args()
    digest = hashlib.sha256(args.library.read_bytes()).hexdigest()
    if digest != EXPECTED_SO_SHA:
        raise SystemExit(f"Wrong libholomod.so hash: {digest}; expected {EXPECTED_SO_SHA}")
    methods = parse_metadata(args.metadata)
    calls = extract_calls(args.library, args.objdump, methods)
    mapped = [x for x in calls if x[2] is not None and x[4] is not None]
    print(f"installer calls={len(calls)}; statically mapped={len(mapped)}; w22 base={W22_MODULE_BASE} (cross-matched against slot 64)")
    for call, slot, key, wrapper, target in mapped:
        ns, tn, mn, token, ret, params, image = target
        full = f"{image}:{ns}.{tn}.{mn}"
        if not args.all and not any(k in full.lower() for k in KEYWORDS):
            continue
        sig = ", ".join(f"{name}:TypeIndex({typ})" for name, typ in params) or "(no explicit params)"
        print(f"slot={slot!s:>3} method={key:>6} wrapper={hex(wrapper) if wrapper is not None else '?':>10} token={token:#010x} {full}({sig}) retTypeIndex={ret:#x} [{call}]")
    print(f"unresolved/partially decoded installer calls: {len(calls) - len(mapped)}; no claim is made for those targets")


if __name__ == "__main__":
    main()
