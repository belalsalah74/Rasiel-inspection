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

The build workflow runs `scripts/patch_privacy.py` before verifying the payload hash and compiling the companion APK. It disables the periodic heartbeat (`MenuHost.l0`) and catch/hunt webhook (`MenuHost.l5`) that carried the stable Android-ID-derived hash. It also changes the identifier and payload-version readers (`MenuHost.r5` and `MenuHost.s5`) to return an empty string as a defensive guard. This stops those two telemetry POST paths; it does not disable unrelated Rasiel features or unrelated network services. The `v` field previously described as an app version is actually `payloadVersion` from `files/p/manifest.json`.

## Native-init compatibility guard

The inspected Pokémon GO 0.439.0 ARM64 process resolves one hook target (module index 2, offset `0xA3EC`) to the invalid low pointer value `0x2`. The original hook installer only rejects a null pointer, then dereferences this value at `libholomod.so+0x311B0`, producing the repeated `SIGSEGV` seen in the device tombstones.

The build workflow runs `scripts/patch_native_init.py` against the supplied `libholomod.so`. It verifies the exact original SHA-256, ELF/AArch64 header, callsite instruction, and the caller's existing error-handling instructions. It replaces only the call at VMA `0x2BFD0` for this one target with a return value of `-1`. The native initializer already treats `-1` as a non-fatal hook-install failure and continues with subsequent hooks.

This intentionally disables **one** unsupported hook; it does not rewrite the native hook resolver globally or claim that the affected game feature is fixed. In particular, GPS must be verified on-device after initialization succeeds. Other native hooks and their code remain unchanged. The bootstrap also makes the copied native library read-only before `System.load()` to avoid Android 15's writable-library warning.

## Android compatibility and upgrade behavior

The current companion package is `dev.rasiel.bootstrap.v2`, version code `2`, version name `1.1.0`, with `minSdk 28` and `targetSdk 35`. It is compatible with Android 9 and newer, including Android 15. The `.v2` application ID is intentionally separate from the earlier `dev.rasiel.bootstrap` package so it can be installed alongside it without requiring its old signing key. In LSPatch, enable the **new v2 module only** and disable the old bootstrap module.

The companion manifest now declares `android.permission.SYSTEM_ALERT_WINDOW`. This declaration alone cannot silently grant Android's special overlay access to the **host game package**. The patched game must also have that permission in its own manifest (LSPatch's Added permissions option). The 2026-12-06 device report already shows `android.permission.SYSTEM_ALERT_WINDOW` in Added perms, and the overlay AppOp became active.

## Stable signing for future updates

Do not commit a signing keystore to this public repository. The release build supports a persistent PKCS12 key through these GitHub Actions repository secrets:

- `RASIEL_KEYSTORE_BASE64`: base64-encoded PKCS12 file
- `RASIEL_KEYSTORE_PASSWORD`: keystore password
- `RASIEL_KEY_ALIAS`: key alias (defaults to `rasiel-bootstrap`)
- `RASIEL_KEY_PASSWORD`: private-key password (defaults to the keystore password)

When the first two secrets are set, the workflow builds and signs the release APK with that same key. Without them, it creates a debug build whose signature is not guaranteed to match a previous build. Keep a secure backup of the PKCS12 file and its passwords; losing the private key prevents future in-place updates of this package.

## Build

Requirements: Android Studio or Gradle 8.9, Android SDK Platform 35, Build Tools 35.0.0, and internet access for the Xposed API dependency.

```bash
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
