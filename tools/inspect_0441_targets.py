#!/usr/bin/env python3
"""Resolve Auto Catch/Auto Spin method IDs from Unity 6000.3 / metadata v39.

This parser intentionally handles only the Pokémon GO 0.441.0 metadata-v39
layout used here. It validates section record widths before reading any indices.
"""
from __future__ import annotations
import argparse
import struct
from pathlib import Path

MAGIC = 0xFAB11BAF
METHODS_SECTION = 5
TYPE_DEFS_SECTION = 19
IMAGES_SECTION = 20

TARGETS = [
    ("Niantic.Holoholo.Map", "BasePoiSpinner", "get_CanSpin"),
    ("Niantic.Holoholo.Map", "BasePoiSpinner", "Spin"),
    ("Niantic.Holoholo.Map", "PoiItemSpinner", "Initialize"),
    ("Niantic.Holoholo.Map", "PoiItemSpinner", "Cleanup"),
    ("Niantic.Holoholo.Map", "PoiItemSpinner", "Spin"),
    ("Niantic.Holoholo.Map", "PoiItemSpinner", "coki"),
    ("Niantic.Holoholo.Map", "PoiItemSpinner", "cokj"),
    ("", "hgd", "cojy"),
    ("Niantic.Holoholo.Pokestop", "MapPokestop", "ProximityWakeUp"),
    ("Niantic.Holoholo.Pokestop", "MapPokestop", "ProximityGoToSleep"),
    ("Niantic.Holoholo.Pokestop", "MapPokestop", "StartInteractiveMode"),
    ("Niantic.Holoholo.Pokestop", "MapPokestop", "CompleteInteractiveMode"),
    ("Niantic.Holoholo.Pokestop", "MapPokestop", "OnTap"),
    ("Niantic.Holoholo.Map", "MapPokemon", "OnEnable"),
    ("Niantic.Holoholo.Map", "MapPokemon", "OnDisable"),
    ("Niantic.Holoholo.Map", "MapPokemon", "OnTapped"),
    ("Niantic.Holoholo.Map", "MapPokemon", "TryCapture"),
    ("Niantic.Holoholo.Encounter", "EncounterInteractionState", "AttemptCapture"),
    ("Niantic.Holoholo.Encounter", "EncounterInteractionState", "EnterCaptureState"),
    ("Niantic.Holoholo.Encounter", "EncounterInteractionState", "PokemonCaptured"),
    ("Niantic.Holoholo.Encounter", "EncounterInteractionState", "PokemonBrokeOut"),
    ("Niantic.Holoholo.Encounter", "EncounterInteractionState", "HandlePokemonFled"),
    ("Niantic.Holoholo.Encounter", "Pokeball", "Launch"),
    ("Niantic.Holoholo.Encounter", "Pokeball", "Drag"),
    ("Niantic.Holoholo.Encounter", "Pokeball", "EndDrag"),
    ("Niantic.Holoholo", "IItemBag", "UseItemForEncounter"),
    ("Niantic.Holoholo.Internal", "ItemBagImpl", "UseItemForEncounter"),
    ("Niantic.Holoholo.Incident", "IncidentCombatResolveGuiController", "StartEncounterButtonClicked"),
    ("Niantic.Holoholo.NpcEncounter", "INpcEncounterService", "BeginEncounter"),
    ("Niantic.Holoholo.NpcEncounter", "NpcEncounterService", "BeginEncounter"),
    ("", "CapturedPokemonInfo", "get_CatchPokemonOutProto"),
]


def section(data: bytes, index: int) -> tuple[int, int, int]:
    return struct.unpack_from("<iii", data, 8 + index * 12)


def cstr(pool: bytes, index: int) -> str:
    if index < 0 or index >= len(pool):
        raise ValueError(f"String index outside pool: {index}")
    end = pool.find(b"\0", index)
    if end < 0:
        end = len(pool)
    return pool[index:end].decode("utf-8", "replace")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("metadata", type=Path, help="global-metadata.dat extracted from Pokémon GO 0.441.0")
    args = ap.parse_args()
    data = args.metadata.read_bytes()
    magic, version = struct.unpack_from("<Ii", data, 0)
    if magic != MAGIC or version != 39:
        raise SystemExit(f"Expected IL2CPP metadata v39; got magic={magic:#x}, version={version}")

    string_off, string_size, _ = section(data, 2)
    method_off, method_size, method_count = section(data, METHODS_SECTION)
    type_off, type_size, type_count = section(data, TYPE_DEFS_SECTION)
    image_off, image_size, image_count = section(data, IMAGES_SECTION)
    if method_count == 0 or method_size // method_count != 32 or method_size % method_count:
        raise SystemExit("Unexpected v39 MethodDefinition record size")
    if type_count == 0 or type_size // type_count != 82 or type_size % type_count:
        raise SystemExit("Unexpected v39 TypeDefinition record size")
    if image_count == 0 or image_size // image_count != 36 or image_size % image_count:
        raise SystemExit("Unexpected v39 ImageDefinition record size")

    pool = data[string_off:string_off + string_size]
    types: dict[int, tuple[str, str, int, int]] = {}
    for ti in range(type_count):
        p = type_off + ti * 82
        name_idx, namespace_idx = struct.unpack_from("<ii", data, p)
        method_start = struct.unpack_from("<I", data, p + 30)[0]
        method_count_for_type = struct.unpack_from("<H", data, p + 58)[0]
        types[ti] = (cstr(pool, namespace_idx), cstr(pool, name_idx), method_start, method_count_for_type)

    images = []
    for ii in range(image_count):
        p = image_off + ii * 36
        name_idx = struct.unpack_from("<i", data, p)[0]
        type_start = struct.unpack_from("<H", data, p + 8)[0]
        type_count_for_image = struct.unpack_from("<I", data, p + 10)[0]
        images.append((cstr(pool, name_idx), type_start, type_count_for_image))

    method_map = {}
    for ti, (namespace, type_name, start, count) in types.items():
        if start == 0xFFFFFFFF:
            continue
        for mi in range(start, start + count):
            p = method_off + mi * 32
            name_idx = struct.unpack_from("<i", data, p)[0]
            declaring_type = struct.unpack_from("<H", data, p + 4)[0]
            token = struct.unpack_from("<I", data, p + 20)[0]
            method_map[(namespace, type_name, cstr(pool, name_idx))] = (mi, token, declaring_type)

    for namespace, type_name, method_name in TARGETS:
        key = (namespace, type_name, method_name)
        found = method_map.get(key)
        if found is None and type_name:
            found = next((v for (ns, tn, mn), v in method_map.items()
                          if tn == type_name and mn == method_name and (not namespace or ns == namespace)), None)
        if found is None:
            print(f"NOT FOUND: {namespace}.{type_name}.{method_name}")
            continue
        method_index, token, declaring_type = found
        ns, tn, _, _ = types[declaring_type]
        image_name = next((name for name, start, count in images if start <= declaring_type < start + count), "<image-unresolved>")
        print(f"{method_index:6d} token={token:#010x} {image_name}: {ns}.{tn}.{method_name}")

    print(f"Validated metadata v{version}: methods={method_count} (32-byte records), types={type_count} (82-byte records), images={image_count} (36-byte records)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
