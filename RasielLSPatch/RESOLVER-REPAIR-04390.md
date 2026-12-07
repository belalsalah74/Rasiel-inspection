# Rasiel native resolver repair — Pokémon GO 0.439.0 ARM64

## Result

The embedded range table in the supplied `libholomod.so` was stale for the exact Pokémon GO 0.439.0 binary. Its entries caused the native resolver to index the wrong region of `libil2cpp.so` and interpret data values as function pointers.

- Game package/version: `com.nianticlabs.pokemongo`, `0.439.0`, version code `2026111602`
- Unity: `6000.3.22f1`
- Metadata: IL2CPP v39; SHA-256 `7463b16e774d8e3f8316b8e5b0142d5a5839cbd5688427766bbc67ce6f105986`
- Game `libil2cpp.so`: SHA-256 `5d1c398ae58becffe204cd470b51fb4277f439acac897f7aeb80c0b481f33ed5`; Build ID `744cf9e5cfc84c5b2f885fc475f443541512d2c8`
- Original `libholomod.so`: SHA-256 `f6dd8f42cec06168316399b2d99e6037fe5cb2254a1f3da50846965a25cc2e53`
- Repaired `libholomod.so`: SHA-256 `1fe6cd2ffbf5445ac3efaf78a5412a7656d268bc255f92521b4a67163aeab302`

## Resolver format and correction

The native resolver walks 14 fixed-width descriptors at file/VA offset `0x2270`. Each record is `<uint32 methodStart, uint32 methodCount, uint64 resolverOffset>`, totaling 224 bytes and ending at `0x2350`.

The live tombstone shows the resolver's common IL2CPP anchor is the mapping load bias plus `0x4000`. For a target method key, the resolver adds `(key - methodStart) * 8` and then the descriptor offset. Therefore each corrected descriptor offset is:

`CodeGenModule.methodPointers VA - 0x4000`

The 14 module ranges and pointer bases were recovered from the exact v39 metadata, matching CodeGenModules and the ELF relative relocations in the exact game `libil2cpp.so`. The full corrected table is:

| Module | Method start | Method count | Resolver offset | Method-pointer VA |
|---|---:|---:|---:|---:|
| holo-game.dll | 0x00000 | 0x124a2 | 0xeaaaa10 | 0xeaaea10 |
| holo-protos.dll | 0x124a2 | 0xce51 | 0xeb3e918 | 0xeb42918 |
| holo-game-vnext-battle.dll | 0x2f07f | 0xe9f | 0xeaa3518 | 0xeaa7518 |
| System.Data.dll | 0x2ff1e | 0xcd4 | 0xf173b20 | 0xf177b20 |
| Zenject.dll | 0x333c6 | 0xe11 | 0xf227900 | 0xf22b900 |
| Zeppelin.dll | 0x38ed0 | 0x813 | 0xf22ea48 | 0xf232a48 |
| FMODUnity.dll | 0x39cad | 0x842 | 0xea81798 | 0xea85798 |
| holo-game-ui.dll | 0x3e71b | 0x380 | 0xeaa0718 | 0xeaa4718 |
| Niantic.Platform.Auth.Android.dll | 0x3ea9b | 0x2ae | 0xf131b40 | 0xf135b40 |
| holo-firstpass.dll | 0x3fa6d | 0x2bb | 0xea8ab10 | 0xea8eb10 |
| Niantic.Platform.GameMapObject.dll | 0x40695 | 0x35b | 0xf134c78 | 0xf138c78 |
| Unity.Collections.dll | 0x411de | 0x347 | 0xf19d9a0 | 0xf1a19a0 |
| UAP.dll | 0x43276 | 0x1e6 | 0xf19a900 | 0xf19e900 |
| Niantic.Platform.Auth.Core.dll | 0x464b7 | 0x13b | 0xf1330e0 | 0xf1370e0 |

## Validation against all native hook callsites

A complete instruction-level scan found 279 calls to the native resolver across 14 modules. Each call was resolved against the exact target game's method metadata and CodeGenModule table.

- 260 targets resolve to non-zero pointers in executable ELF `PT_LOAD` segments.
- 19 entries are genuinely zero method pointers. The native resolver checks for null and returns its skip result; these are not patched into guessed addresses.
- 0 targets resolve to a non-executable non-zero pointer.
- 0 targets are out of range.
- Every callsite selects exactly one corrected module descriptor.

The December 7 tombstone #23 is reproduced by the old descriptor for slot 2 / key 41964: it reads the value `2` instead of the method pointer for `holo-game.dll::.elh::.ctor`. The corrected target is executable code at VA `0xad3c8e8`.

The December 6 tombstone #22 similarly mis-resolved slot 44 / key 266754. The correct target is `Unity.Collections.dll::Unity.Collections.AllocatorManager.CheckDelegate` at VA `0xd35f5d8`. The repaired descriptor resolves to that CodeGenModule entry.

## What this does and does not establish

The repair was applied only to the fallback descriptor table in `libholomod.so`; the supplied `menu.dex` and all native hook callsites are unchanged. The null entries remain null so Rasiel's existing skip handling remains in place.

This is static validation against the exact APKM, metadata, ELF relocations, and tombstone registers. It does **not** prove runtime hook installation, successful `mprotect`, overlay startup, or that the app will run without another crash. Those still require an on-device test with the repaired APK.
