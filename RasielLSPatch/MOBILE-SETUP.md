# Mobile setup: Shizuku + LSPatch

This guide is for using the already-built Rasiel bootstrap APK on an Android phone without root.

## Important compatibility note

The supplied Pokémon GO 0.439.0 package is an APKM split set containing:
- `base.apk`
- `split_config.arm64_v8a.apk`

Do not patch only `base.apk` and then install it by itself. The ARM64 split contains native game libraries. The split set must remain together and every APK in the set must be signed with the same certificate.

The classic LSPosed/LSPatch v0.6 project is archived. The maintained LSPatch-A15 fork documents optional Shizuku support for silent installation and supports both legacy Xposed modules (the Rasiel bootstrap is a legacy module) and integrated/manager modes:
https://github.com/konglongbt/LSPatch-A15

Use a trusted build/release from the project's own Releases page. Do not install random repackaged LSPatch APKs.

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

Download the successful GitHub Actions artifact named **Rasiel-Bootstrap-debug** from:
https://github.com/belalsalah74/Rasiel-inspection/actions

Extract the artifact if GitHub gives you a ZIP, then install the APK named `app-debug.apk`. This is the companion module APK, not a patched Pokémon GO APK.

Keep this companion app installed: the bootstrap reads `menu.dex` and `libholomod.so` from its packaged assets at runtime.

## 3. Patch Pokémon GO with LSPatch Manager

1. Install the LSPatch-A15 manager from its upstream Releases page.
2. Open it and grant Shizuku access when prompted.
3. Select Pokémon GO and choose the Rasiel bootstrap as its Xposed module.
4. Prefer **Integrated mode** if you want the patched game to carry its module configuration. Manager mode keeps a dependency on the LSPatch manager.
5. Before installing, verify that the manager is patching and reinstalling the complete split package (base plus ARM64 split), not just a standalone base APK.

### Split-package blocker

The current Rasiel project has a verified command-line workflow for the exact two-file APKM split set. I have not verified that the LSPatch-A15 phone manager can patch and reinstall this Pokémon GO split set as a unit. If its UI only offers a single APK or only the base APK, stop there; do not install that output. A successful Shizuku grant does not solve split-APK handling.

In that case, use the command-line workflow in `scripts/patch_apkm.sh` on a computer, which re-signs the ARM64 split with the same key as the patched base. Shizuku can still be used for phone-side management, but it is not a replacement for the split-aware patching step.

## 4. First launch and diagnostics

- Grant **Display over other apps** to Pokémon GO if Android prompts for it.
- Launch Pokémon GO and check the LSPatch module/framework log for `RasielBootstrap`.
- The bootstrap waits for the Unity activity and `libil2cpp.so` mapping before loading the payload.
- If the game crashes or the overlay does not appear, collect the LSPatch log and Android logcat entries tagged `RasielBootstrap`.

## Critical install warning

A patched APK is signed with a different certificate from the Play Store/APKMirror original. Android normally will not install it as an update over the original. Uninstalling the original can erase local app data. Do not uninstall Pokémon GO until you have decided how to preserve anything local that matters and confirmed the patched split set is ready.

## What Shizuku does — and does not do

Shizuku gives an authorized app ADB-shell-level privileges for operations such as installing packages without the usual confirmation UI. It does not provide root, does not itself load Xposed modules, and does not bypass LSPatch's APK/split/signature requirements.
