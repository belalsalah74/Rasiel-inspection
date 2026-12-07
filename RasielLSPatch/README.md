# Rasiel LSPatch bootstrap — Pokémon GO 0.439.0 ARM64

This project packages the exact `menu.dex` and `libholomod.so` recovered from the supplied Rasiel payload and loads them inside either the official `com.nianticlabs.pokemongo` package or the Morphe package `com.niantic.rasiel` without root.

## Findings used by the bootstrap

- `MenuHost.hostLoad(String)` calls `System.load(path)` and then `nativeInit()`.
- `libholomod.so` exports `JNI_OnLoad`; the registration table contains **81** native methods for `com/holomod/MenuHost`.
- The correct Java startup entrypoint is `MenuHost.O()`, not `MenuHost.H()`.
- `MenuHost.O()` obtains the application context through `MenuHost.V()`, assigns `MenuHost.b`, obtains and assigns `MenuHost.a` from `getSystemService("window")`, builds the overlay, registers `pl0505` as `ActivityLifecycleCallbacks`, and schedules `pl2429` to poll `nativeReady()`.
- `pl0505` sets `MenuHost.s` on resume and handles `N4(true)` / optional `U1()`.
- The supplied native library is ARM64 and has no ELF `DT_NEEDED` entries. The game ARM64 split contains `libil2cpp.so`, so the module waits until that library is mapped before calling `hostLoad()`.

The bootstrap deliberately calls `MenuHost.O()` after `hostLoad()` and does **not** wait for `nativeReady()==1` first: `O()` itself schedules Rasiel's `pl2429` readiness polling. Waiting before `O()` would risk delaying the UI entrypoint unnecessarily.

## Privacy changes in the bundled DEX

The build runs `scripts/patch_privacy.py` on `menu.dex` before verifying payload hashes. It replaces the Rasiel server telemetry methods with no-ops/empty-string returns:

- `MenuHost.l0()` — periodic heartbeat POST (`/assets/st/s.json`) carrying the SHA-256 Android-ID-derived identifier and `payloadVersion`.
- `MenuHost.l5(int,String)` — catch/hunt POST (`/assets/st/n.json`) carrying the identifier, species, and local time.
- `MenuHost.r5()` — Android-ID hash reader, now returns an empty string.
- `MenuHost.s5()` — payload-version reader, now returns an empty string.

The patch disables these two Rasiel-server POST paths while preserving unrelated Rasiel functionality and the native resolver repair. The build updates the DEX SHA-256 pins in `RasielEntry.java` and `PAYLOAD_SHA256.txt` automatically. This does not disable unrelated Firebase/Google SDK telemetry.

## Build

Requirements: Android Studio or Gradle 8.9, Android SDK Platform 35, Build Tools 35.0.0, and internet access for the Xposed API dependency.

```bash
python3 scripts/patch_privacy.py app/src/main/assets/menu.dex
python3 scripts/patch_pogo_04390_resolver.py
gradle wrapper --gradle-version 8.9
gradle :app:assembleRelease
```

Output:

`app/build/outputs/apk/release/app-release.apk`

Install this companion APK on the phone as well as embedding it with LSPatch. The module uses its package assets as the reliable source for `menu.dex` and `libholomod.so`; it also has a classloader-resource fallback.

## Mobile setup with Shizuku + LSPatch Manager

See [MOBILE-SETUP.md](MOBILE-SETUP.md) for the phone-only setup, Shizuku pairing, module installation, and the split-APK limitation. Shizuku can authorize silent installs, but it does not itself patch APKs or make a split package patchable.

## Patch the supplied APKM split set

The supplied APKM contains exactly `base.apk` and `split_config.arm64_v8a.apk`. LSPatch's CLI patches individual APK paths, so the script patches the base and re-signs the ARM64 split with the **same** custom key. Android requires all APKs in one split install to share the same signer.

Requirements: Java/keytool, `lspatch.jar`, `zipalign`, `apksigner`, and a built module APK. `adb` is required only if you request automatic installation.

```bash
./scripts/patch_apkm.sh \
  /path/to/com.nianticlabs.pokemongo_0.439.0.apkm \
  /path/to/lspatch.jar \
  app/build/outputs/apk/release/app-release.apk
```

The script writes the patched base and signed split into `out/` and does not install anything by default. Add `INSTALL=1` before the command to install through ADB. The signing password is supplied through `KEYSTORE_PASS`; never commit it. Keep the generated keystore and the same password for future updates.

If the original Pokémon GO is already installed, Android will reject an update signed with the new patch key. Uninstall the original first (this removes its local app data), or use a signing identity that matches the installed package. Do not uninstall until you have backed up anything you need.

## Runtime requirements

- Supported host package names: `com.nianticlabs.pokemongo` and `com.niantic.rasiel` (Morphe clone).
- Android 9 or newer; this payload is ARM64-only.
- Pokémon GO's **Display over other apps** permission must be granted when Rasiel requests it.
- The module waits for the Unity main Activity and `libil2cpp.so` mapping before loading the payload.
- Bootstrap diagnostics are written to logcat under `RasielBootstrap` and to the Xposed/LSPatch log.

## Scope and limits

This is a source/build package, not a compiled patched game APK: this environment does not have Android SDK Build Tools or an LSPatch binary, so an installable APK could not be produced or runtime-tested here. The source and payload integrity are checked; runtime compatibility still needs a device test.


## Pokémon GO 0.439.0 native resolver repair

The checked-in `libholomod.so` is the pinned original input. Before a direct local Gradle build, run:

```bash
python3 scripts/patch_pogo_04390_resolver.py
```

The script accepts only the known original or already-repaired library hash, replaces the embedded 14-entry IL2CPP CodeGenModule range table, and updates the Java and payload SHA-256 pins. GitHub Actions performs this step automatically before payload verification and release compilation. The accompanying `RESOLVER-REPAIR-04390.md` documents the static analysis and target validation. Runtime testing on a device is still required.
