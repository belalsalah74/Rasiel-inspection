# Android build workflow

The repository currently contains reverse-engineering notes. The Android module source package must also be added before a build can succeed.

## Add the source package

Upload the previously prepared RasielLSPatch-source.zip to the repository root, or extract it and commit the RasielLSPatch/ directory. The project should include Gradle files, app source, AndroidManifest.xml, xposed_init, menu.dex, and libholomod.so.

The workflow verifies the payload SHA-256 hashes before compiling.

## Run a build

1. Open Actions → Android module build.
2. Choose Run workflow.
3. Download the Rasiel-Bootstrap-debug artifact when the run succeeds.

A push that changes RasielLSPatch/** or RasielLSPatch-source.zip also starts a build.

## Scope

The workflow builds the companion Xposed/LSPatch module APK only. It does not download, modify, sign, or distribute Pokémon GO APK/APKM files. The debug APK is for development/testing; production releases should use a dedicated signing configuration and protected GitHub Actions secrets.
