# Auto Catch / Auto Spin native-hook investigation — Pokémon GO 0.441.0 ARM64

**Status:** static reverse-engineering complete for the first Auto Spin hook cluster; Auto Catch target discovery is underway. No replacement native library or DEX has been built yet.

## Inputs and pins

- Pokémon GO package: `com.nianticlabs.pokemongo`
- Game version: `0.441.0`, version code `2026120302`
- Unity: `6000.3.22f1`
- IL2CPP metadata: version `39`
- `menu.dex` SHA-256: `181693af587e96d402c2853cbd503bfea187a6e3a84e8ea38e69513d048327b9`
- Reference `libholomod.so` SHA-256: `6319560aa422991e9d77ab05830d02018fcc5487cb8c5d7e4694e6eeb37d7445`

The reference library is the same 0.441.0 payload pinned by `RasielLSPatch/PAYLOAD_SHA256.txt`. Its native implementation is stripped; the decompiled source archive contains Java but no native C/C++ source. It is useful as a behavioral and hook-target reference, not as source code for a clean implementation.

## Java-side controls and state

Confirmed in the supplied `MenuHost.java`:

- `boxes[5]` is **Auto Spin**.
- `checkBoxArr[6]` is **Auto Catch**.
- Preferences are persisted under `autospin` and `autocatch` (around source lines 7473–7475) and restored from those keys (around 10349–10353).
- The UI click handler in `pl0632` calls `MenuHost.a4("Auto Spin")` or `MenuHost.a4("Auto Catch")` before allowing the control to change. This is the UI entitlement gate, not the native feature implementation.
- `MenuHost.onCaught(int)`, `onEncounterResult(int, ... eight ints)`, and `onEncounteredSpawn(long, int)` are Java callbacks used by the native runtime (around source lines 11054–11062).

## Auto Spin: exact 0.441.0 method IDs

The metadata-v39 parser validates these record sizes from the file itself: 297,167 method records at 32 bytes each, 47,074 type records at 82 bytes each, and 226 image records at 36 bytes each.

| Method index | Metadata token | Method |
|---:|---:|---|
| 72,462 | `0x06011b0f` | `Niantic.Holoholo.Map.BasePoiSpinner.Spin` |
| 72,709 | `0x06011c06` | `Niantic.Holoholo.Map.PoiItemSpinner.Initialize` |
| 72,712 | `0x06011c09` | `Niantic.Holoholo.Map.PoiItemSpinner.Spin` |
| 72,715 | `0x06011c0c` | `Niantic.Holoholo.Map.PoiItemSpinner.coki` |
| 72,716 | `0x06011c0d` | `Niantic.Holoholo.Map.PoiItemSpinner.cokj` |
| 72,720 | `0x06011c11` | `.hgd.cojy` |

### Installed hook cluster recovered from the reference binary

The hook installer uses wrapper pointers in `.text` and method keys relative to `w22`. Matching slot 64's key to the exact `BasePoiSpinner.Spin` metadata index yields `w22 = 70,859`. The next three keys independently resolve to the following method definitions, cross-checking that inferred base:

| Hook slot | Key expression | Resolved method index | Replacement wrapper VA | Result |
|---:|---:|---:|---:|---|
| 63 | `w22 + 0x73a` | 72,709 | `0x52140` | `PoiItemSpinner.Initialize(newMapPlace)` |
| 64 | `w22 + 0x643` | 72,462 | `0x52408` | `BasePoiSpinner.Spin(speed)` |
| 65 | `w22 + 0x740` | 72,715 | `0x524e4` | `PoiItemSpinner.coki()` |
| 66 | `w22 + 0x741` | 72,716 | `0x524f0` | `PoiItemSpinner.cokj()` |
| 67 | `w22 + 0x745` | 72,720 | `0x52564` | `.hgd.cojy(a)` |
| 78 | `w22 + 0x73b` | 72,710 | `0x62b00` | `PoiItemSpinner.Cleanup()` |

Installer callsites are at `0x3548c`, `0x354d4`, `0x3551c`, `0x35564`, `0x355a4`, and `0x358c4`. The initialization replacement at `0x52140` records `this` in a 16-entry native pointer table at `0x27c000 + 0x8f0..0x968`, ignores duplicate object pointers, and uses the first empty slot. The cleanup replacement at `0x62b00` scans the same table and clears the matching pointer. This establishes an object-lifecycle tracker for active `PoiItemSpinner` instances.

The `BasePoiSpinner.Spin` replacement at `0x52408` records the speed argument and spin state, then forwards to the original method pointer. The wrappers at `0x524f0` and `0x52564` also preserve and forward to their original methods.

### Auto Spin scheduler recovered

A separate native routine at `0x5ca68` / `0x5fbd4` scans the 16-entry spinner table. It resolves `BasePoiSpinner.get_CanSpin` (method index 72,455) and checks each tracked object after validating that it is a `PoiItemSpinner`. In the spin path at `0x604c0`–`0x60570`, it removes the selected object from the tracking table, checks the in-progress guard, resolves `PoiItemSpinner.Spin` (method index 72,712), and falls back to `BasePoiSpinner.Spin` (72,462) if the derived method is unavailable. It invokes the selected method on the spinner object with the stored float speed from `0x27c000 + 0x974`, while setting/resetting a re-entry guard at `0x27c000 + 0x970`. The in-progress flag at `0x27c000 + 0x978` prevents overlapping spin calls.

This is the actual Auto Spin dispatch path, not just instrumentation. The exact source of the enable flag and the timing/main-thread trigger still need to be isolated before reproducing the scheduler safely.

The same native hook table also covers the stop lifecycle: `MapPokestop.ProximityWakeUp` (slot 68), `ProximityGoToSleep` (69), `StartInteractiveMode` (83), `CompleteInteractiveMode` (84), `PokestopSpinnerInteractionGuiController.HandleOpen` (86), and `MapPokestop.OnTap` (87). This gives the separate implementation concrete entry points for nearby-stop tracking, spinner lifetime, and interaction state.

This is stronger than matching strings alone: the slot-relative keys resolve to exact method indices and metadata tokens in the supplied 0.441.0 build.

## Auto Catch: hook targets recovered from the native installer

The reference binary contains a dedicated encounter/catch hook cluster. These are not merely string references: their installer callsites pass the listed method-definition indices and replacement-wrapper addresses to the same native hook installer.

| Hook slot | Method index | Replacement VA | Method |
|---:|---:|---:|---|
| 1 | 38,989 | `0x38304` | `EncounterInteractionState.AttemptCapture(throwData)` |
| 2 | 38,844 | `0x38700` | `EncounterCaptureState.EnterState()` |
| 12 | 40,609 | `0x38d0c` | `EncounterNameplate.SetPokemonUI(mapPokemon, weatherCondition)` |
| 13 | 40,614 | `0x39138` | `EncounterNameplate.SetActiveBerry(item)` |
| 14 | 38,954 | `0x39198` | `EncounterInteractionState.set_ActiveBerry(value)` |
| 18 | 38,986 | `0x39590` | `EncounterInteractionState.EnterCaptureState()` |
| 20 | 38,978 | `0x398f8` | `EncounterInteractionState.PokemonCaptured(results)` |
| 21 | 38,977 | `0x39948` | `EncounterInteractionState.PokemonBrokeOut()` |
| 22 | 38,982 | `0x399e4` | `EncounterInteractionState.HandlePokemonFled(results, isError, errorMessage)` |
| 35 | 40,799 | `0x3a218` | `EncounterState.SetupEncounter(...)` |
| 37 | 40,500 | `0x3f44c` | `EncounterGuiController.ShowCaptureSucceeded(...)` |
| 38 | 40,505 | `0x3f598` | `EncounterGuiController.ShowPokemonBreakout(...)` |
| 39 | 40,507 | `0x3f6c4` | `EncounterGuiController.ShowPokemonFlee(...)` |
| 57 | 40,227 | `0x51c3c` | `Pokeball.bvmn(a)` |
| 70 | 39,316 | `0x5303c` | `EncounterPokemon.SetCanPerformActions(canPerformActions)` |
| 71 | 39,262 | `0x53058` | `EncounterPokemon.set_CanPerformActions(value)` |
| 72 | 39,306 | `0x53074` | `EncounterPokemon.Flee()` |
| 76 | 40,215 | `0x53958` | `Pokeball.Launch(flick)` |
| 80 | 40,213 | `0x62dd0` | `Pokeball.Drag(normalizedScreenPosition)` |
| 81 | 40,214 | `0x6306c` | `Pokeball.EndDrag()` |
| 85 | 71,819 | `0x6b938` | `MapPokemon.TryCapture(throwData, arEncounterValues)` |
| 149 | 40,821 | `0x6f0cc` | `EncounterState.CaptureCompleted(...)` |

Additional hooks cover `MapPokemon.OnEnable`, `OnDisable`, `OnTapped`, capture-camera lifecycle, encounter exit, and metamon reveal/result UI. The full statically resolved set is reproducible with `tools/inspect_0441_hook_table.py`. The Auto Catch wrapper bodies still need a full signature/argument audit before implementing the catch state machine.

The reference library contains native references to:

- `onEncounterResult` and `onEncounteredSpawn` — Java callbacks in `MenuHost`.
- `CatchPokemonOutProto` — native runtime type/member lookup used in several code paths.
- `UseItemForEncounter` — a game-side encounter-item method.
- `BeginEncounter` — the encounter-start method.
- `StartEncounterButtonClicked` — an encounter UI action.

Exact 0.441.0 metadata matches:

| Method index | Metadata token | Method |
|---:|---:|---|
| 16,770 | `0x06004183` | `IncidentCombatResolveGuiController.StartEncounterButtonClicked` |
| 241,988 | `0x060000c4` | `IItemBag.UseItemForEncounter` (interface) |
| 253,556 | `0x060001c0` | `ItemBagImpl.UseItemForEncounter` (implementation) |
| 243,129 | `0x06000539` | `INpcEncounterService.BeginEncounter` (interface) |
| 8,184 | `0x06001ff9` | `NpcEncounterService.BeginEncounter` (implementation) |
| 39,214 | `0x0600992f` | `CapturedPokemonInfo.get_CatchPokemonOutProto` |

The library's string references establish that these names participate in the runtime lookup/interaction flow. They do **not** yet establish which of these are installed as hooks, which are invoked directly, or the precise ARM64 signatures. That distinction is the next Auto Catch reverse-engineering gate.

## Reproducible inspection tools

- `tools/inspect_0441_targets.py` parses the 0.441.0 metadata-v39 sections and resolves the method indices/tokens above. It rejects other metadata versions or unexpected record widths.
- `tools/inspect_auto_hooks.py` checks the pinned `libholomod.so` hash, confirms the key native strings, and reports static string references and the Auto Spin installer/wrapper references.
- `tools/inspect_0441_hook_table.py` scans all 301 hook-installer calls and statically resolves 206 against the exact v39 metadata, including the Auto Catch and Auto Spin clusters.

Example:

```bash
python3 tools/inspect_0441_targets.py /path/to/global-metadata.dat
python3 tools/inspect_auto_hooks.py /path/to/libholomod.so
```

## Native implementation plan and remaining gates

1. Reproduce the method resolver for Unity metadata v39 and the matching `libil2cpp.so` CodeGenModule layout. Resolve each target to an executable method pointer; reject abstract/interface definitions without a concrete implementation.
2. Recover and verify the full signatures and call semantics for the Auto Spin cluster. The replacement must preserve the original call and calling convention, and avoid re-entry/recursive hooks.
3. Trace Auto Catch's runtime lookup callsites back to their callers and registration sites. Confirm the exact game method(s) that start an encounter, submit a catch, and report the result before installing hooks.
4. Implement the clean-room Auto Spin state machine from the tracked spinner/stop lifecycle, including main-thread scheduling and object-lifetime safety.
5. Implement the clean-room Auto Catch flow from the recovered encounter/capture hooks, after verifying all hidden IL2CPP arguments and the exact construction of `throwData`/`Flick` values.
6. Build a separate ARM64 native library from source using a maintained hook backend. Do not copy opaque native machine code or assume the proprietary library's internal global offsets are reusable.
7. Connect the new DEX's two toggles to explicit native setters and verify state transitions, catch/spin outcomes, and failure recovery on-device.

**Not yet done:** no original native hook source, new `.so`, feature-only DEX, APK, or device test exists from this investigation. The current evidence is static and tied to the exact hashes/version above.
