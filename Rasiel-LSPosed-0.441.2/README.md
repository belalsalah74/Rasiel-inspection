# Rasiel LSPosed module — Pokémon GO 0.441.2 candidate

This is a standalone root-LSPosed module APK project based on the existing Rasiel LSPatch bootstrap. It does not patch or repackage Pokémon GO; LSPosed injects the module into the selected app process.

## Add the two payload files manually

The two payload files are already present in this branch. I fetched both back from GitHub and independently verified their exact byte counts and SHA-256 hashes. If you replace either file, keep the paths and hashes below consistent:

- `app/src/main/assets/menu.dex`
- `app/src/main/assets/libholomod.so`

Expected SHA-256 values:

| File | Size | SHA-256 |
|---|---:|---|
| `menu.dex` | 629,216 bytes | `4d74dabd58b4452a821fb664a4f35d20dbb2604f024f95fa2b72400c7d71f502` |
| `libholomod.so` | 800,800 bytes | `a5ad56125336169cf8ba9f2e5f01cf270b71209753fb9ecc894a4a7a609dd224` |

The native library is AArch64/ARM64. The target Pokémon GO process must therefore be 64-bit ARM.

## Compatibility status

The project fetches the existing `RasielEntry` bootstrap and hook implementation from the repository's `main` branch, then pins it to the two payload hashes above. The existing implementation was tested against Pokémon GO 0.441.0; this is a 0.441.2 candidate, not a verified working 0.441.2 build.

A successful build proves packaging and compilation only. It does not prove that the native resolver, JNI registration, Unity hooks, or overlay work against Pokémon GO 0.441.2. That requires the exact 0.441.2 game APK/splits and an on-device test.

## Build

Requirements: JDK 17, Gradle 8.9, Android SDK platform 35, Build Tools 35.0.0, Python 3 and curl. The Xposed API dependency is resolved from `https://api.xposed.info/`.

From this directory:

```bash
bash ./prepare.sh
gradle --no-daemon --stacktrace :app:assembleRelease
```

Output: `app/build/outputs/apk/release/app-release.apk`.

The GitHub Actions workflow at the repository root builds this project and uploads the APK as an artifact. Both payload files are currently present and hash-verified in this branch.

## Install

1. Ensure the rooted device has a working LSPosed framework installed through Magisk/Zygisk.
2. Install `app-release.apk` as a normal Android app.
3. Open LSPosed Manager → Modules → enable **Rasiel LSPosed**.
4. Open its scope and select `com.nianticlabs.pokemongo` (and `com.niantic.rasiel` only if you use that app).
5. Reboot, then launch Pokémon GO and inspect the `RasielBootstrap` log.

This is an Xposed/LSPosed module APK, not a flashable Magisk module ZIP. Root is supplied by LSPosed; the module itself is installed normally. No LSPatch Manager or patched game APK is needed.

## Implementation notes

- Uses the legacy Xposed API (API 82) and `assets/xposed_init`; LSPosed supports legacy Xposed modules.
- Keeps package ID `dev.rasiel.bootstrap` because the bootstrap retrieves its own APK assets using `createPackageContext()`.
- The module APK contains both runtime payloads once you add them. The bootstrap extracts them into the target app's code-cache directory, verifies SHA-256, makes the DEX read-only, and loads the ARM64 library.
- No automatic compatibility claim is made for future Pokémon GO versions.
