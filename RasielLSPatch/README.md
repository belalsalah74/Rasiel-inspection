# Rasiel LSPatch Bootstrap — Pokémon GO 0.441.0 (ARM64)

## Current status

**GPS location spoofing: working.** The user has confirmed that location spoofing works with the 0.441.0 location-hook build on-device.

- Active payload: the 0.441.0 `menu.dex` and `libholomod.so`.
- Bootstrap package: `dev.rasiel.bootstrap`.
- Bootstrap version: `0.441.0` (versionCode `2026120302`).
- Supported target packages: `com.nianticlabs.pokemongo` and `com.niantic.rasiel`.
- Architecture: ARM64; minimum Android version: Android 9 (API 28).
- Latest verified CI build: [GitHub Actions run #48481957303](https://github.com/belalsalah74/Rasiel-inspection/actions/runs/48481957303).

This is a device-confirmed result for GPS location spoofing. It does not claim that every Rasiel feature (for example joystick, teleport, or Adventure Sync) has been independently tested and confirmed.

## Location integration

The bootstrap installs hooks on Niantic's location pipeline:

- `NianticLocationManager.addLocationProvider()` captures the manager when the fused provider is registered.
- `NianticLocationManager.notifyLocationUpdate()` intercepts incoming location updates.
- When Rasiel's `spoofEnabled` flag is active, the hook replaces the incoming `Location` with the selected spoof coordinates before the native handoff.
- The manager is attached to `MenuHost` only after `MenuHost.O()` has completed overlay initialization. This avoids the startup stall caused by attaching too early.

The implementation and payload hashes are kept in the source fragments under `location-hook-source/`. The GitHub Actions workflow assembles those fragments, verifies the assembled-source SHA-256, verifies both runtime payload hashes, compiles the Android module, checks the compiled DEX for the location-hook symbols, verifies the companion APK signature, and uploads the APK artifact.

## Runtime payload integrity

The active 0.441.0 payload is pinned in `PAYLOAD_SHA256.txt` and checked against the constants in the assembled `RasielEntry.java`:

```text
181693af587e96d402c2853cbd503bfea187a6e3a84e8ea38e69513d048327b9  menu.dex
6319560aa422991e9d77ab05830d02018fcc5487cb8c5d7e4694e6eeb37d7445  libholomod.so
```

Do not update a hash merely to silence a failed verification. Replace the payload only with the matching files for the intended Rasiel version, then update and verify all corresponding pins.

## Archived 0.398 payload

The older 0.398 payload is preserved separately on the [`archive/rasiel-0.398-payload` branch](https://github.com/belalsalah74/Rasiel-inspection/tree/archive/rasiel-0.398-payload), under `RasielLSPatch/payloads/0.398/`. It is an archive and is not used by the active 0.441.0 build.

## Build

Requirements:

- JDK 17
- Gradle 8.9
- Android SDK Platform 35
- Android Build Tools 35.0.0
- Internet access for the Xposed API dependency

From the repository root:

```bash
gradle --no-daemon --stacktrace -p RasielLSPatch :app:assembleRelease
```

Output:

`RasielLSPatch/app/build/outputs/apk/release/app-release.apk`

The companion APK must be installed on the device and embedded into the Pokémon GO APK using LSPatch. Repatch the game after updating the companion module; an already-patched game contains its previously embedded bootstrap.

## Mobile setup

See [MOBILE-SETUP.md](MOBILE-SETUP.md) for Shizuku, LSPatch Manager, module installation, and split-APK notes.

## Diagnostics and known limits

- Bootstrap diagnostics use the `RasielBootstrap` log tag and are also written to the Xposed/LSPatch log.
- The confirmed location path is the in-game Niantic location callback. Adventure Sync uses a separate Android service/permission path and is not established by the GPS spoofing test.
- The repository builds a companion module APK; it does not publish a pre-patched Pokémon GO game APK.


## Auto Catch / Auto Spin native-hook work (in progress)

The 0.441.0 reference library has now been cross-checked against the exact Unity 6000.3.22f1 / IL2CPP metadata-v39 build. The native installer contains 301 hook calls; 206 are statically resolved by the inspection tool. This identifies the Auto Spin spinner/stop lifecycle and the Auto Catch encounter/capture pipeline, including `PoiItemSpinner.Initialize`/`Cleanup`, `BasePoiSpinner.Spin`, `MapPokemon.TryCapture`, `EncounterInteractionState.AttemptCapture`, and the Poké Ball interaction methods.

The Auto Spin dispatch path is now identified: it scans the tracked spinner objects, checks `BasePoiSpinner.get_CanSpin`, then calls `PoiItemSpinner.Spin` (with a base-method fallback) using the stored speed. This is still static reverse-engineering, not a completed replacement. The reference `libholomod.so` is stripped and the supplied source archive contains no native C/C++ source. A separate native implementation still needs verified ARM64 signatures, the toggle/trigger source, a hook backend, the Auto Catch state machine, and on-device validation.

- [Auto Catch / Auto Spin native-hook investigation](../native-hooks/auto-catch-spin-0.441.0.md)
- [Metadata-v39 target resolver](../tools/inspect_0441_targets.py)
- [Reference-library hook inspector](../tools/inspect_auto_hooks.py)
- [Full native hook-table inspector](../tools/inspect_0441_hook_table.py)

Run the inspectors against the exact 0.441.0 files before using any offsets or method indices. They reject mismatched metadata versions or a different reference-library hash by default.
