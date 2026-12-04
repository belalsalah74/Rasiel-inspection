# Mobile setup: Shizuku + LSPatch

This guide is for using the already-built Rasiel bootstrap APK on an Android phone without root.

## Important compatibility note

The supplied Pokémon GO 0.439.0 package is an APKM split set containing:
- `base.apk`
- `split_config.arm64_v8a.apk`

Do not patch only `base.apk` and then install it by itself. The ARM64 split contains native game libraries. The split set must remain together and every APK in the set must be signed with the same certificate.

The classic LSPosed/LSPatch v0.6 project is archived. The maintained JingMatrix LSPatch fork documents optional Shizuku support for silent installation and supports both legacy Xposed modules (the Rasiel bootstrap is a legacy module) and integrated/manager modes:
https://github.com/JingMatrix/LSPatch/releases/latest

The original LSPosed/LSPatch v0.6 repository is archived; use the maintained fork's own release and avoid repackaged APKs.

## 1. Start Shizuku

On Android 11 or newer, Shizuku can be started entirely on the phone:

1. Open Shizuku and choose **Start via Wireless debugging**.
2. Open Android **Developer options → Wireless debugging** and enable it.
3. In Shizuku, tap **Pairing**.
4. In Wireless debugging, choose **Pair device with pairing code**.
5. Enter the displayed code in the Shizuku pairing notification.
6. Return to Shizuku and tap **Start**. Confirm that its status says **Running**.
7. When LSPatch asks for Shizuku access, authorize it.

Pairing is normally a one-time setup. The Shizuku service itself must be started again after a phone reboot. Keep Developer options and Wireless debugging enabled while using it.

Official guide: https://shizuku.rikka.app/guide/setup/

## 2. Install the Rasiel bootstrap APK

Download the **privacy-patched** `Rasiel-Bootstrap-debug` artifact from this run:
https://github.com/belalsalah74/Rasiel-inspection/actions/runs/47295777521

Extract the artifact if GitHub gives you a ZIP, then install `app-debug.apk`. This is the companion module APK, not a patched Pokémon GO APK. If Android rejects it as an update because the debug signing key differs, uninstall only the old Rasiel Bootstrap companion app, then install this one.

Keep this companion app installed: the bootstrap reads `menu.dex` and `libholomod.so` from its packaged assets at runtime. After installing this updated companion, re-run the LSPatch patch operation on Pokémon GO so the integrated module package contains the new payload.

## 3. Install the original split package first

The phone workflow is to install the complete APKM first, then choose the installed app in LSPatch. Do not feed only `base.apk` to LSPatch.

1. Install the supplied Pokémon GO APKM with APKMirror Installer or another split-aware installer. Keep both `base.apk` and `split_config.arm64_v8a.apk` selected.
2. Confirm Pokémon GO launches normally before patching.
3. Install the LSPatch manager from the maintained [JingMatrix releases](https://github.com/JingMatrix/LSPatch/releases/latest).
4. Open it and grant Shizuku access when prompted.

## 4. Patch the installed app

1. In LSPatch, choose the option to patch an **installed app** and select Pokémon GO.
2. Choose **Integrated mode**.
3. Add the Rasiel bootstrap module. If LSPatch offers **Select an installed app**, choose the installed Rasiel bootstrap companion APK.
4. Start patching and inspect the output summary. If LSPatch cannot process the installed split package, stop; do not install a base-only result.
5. Install the patched result through LSPatch/Shizuku if it offers that action.

The upstream LSPatch manager is designed around APK patching, and split-app handling can vary by version/device. This installed-app route is the best on-device path, but it has not yet been runtime-tested with this exact Pokémon GO APKM. If the manager refuses the split package, use the computer script in `scripts/patch_apkm.sh`, which explicitly handles the supplied base + ARM64 split pair.

## 5. First launch and diagnostics

- Grant **Display over other apps** to Pokémon GO if Android prompts for it.
- Launch Pokémon GO and check the LSPatch module/framework log for `RasielBootstrap`.
- The bootstrap waits for the Unity activity and `libil2cpp.so` mapping before loading the payload.
- If the game crashes or the overlay does not appear, collect the LSPatch log and Android logcat entries tagged `RasielBootstrap`.

## Critical install warning

A patched APK is signed with a different certificate from the Play Store/APKMirror original. Android normally will not install it as an update over the original. Uninstalling the original can erase local app data. Do not uninstall Pokémon GO until you have decided how to preserve anything local that matters and confirmed the patched split set is ready.

## What Shizuku does — and does not do

Shizuku gives an authorized app ADB-shell-level privileges for operations such as installing packages without the usual confirmation UI. It does not provide root, does not itself load Xposed modules, and does not bypass LSPatch's APK/split/signature requirements.
