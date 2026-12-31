package dev.rasiel.bootstrap;

import android.util.Log;
import de.robv.android.xposed.IXposedHookLoadPackage;
import de.robv.android.xposed.IXposedHookZygoteInit;
import de.robv.android.xposed.XposedBridge;
import de.robv.android.xposed.callbacks.XC_LoadPackage;

public final class RasielDiagnostic implements IXposedHookZygoteInit, IXposedHookLoadPackage {
    private static final String TAG = "RasielDiagnostic";

    @Override
    public void initZygote(StartupParam startupParam) {
        log("INIT_ZYGOTE reached; module APK=" + startupParam.modulePath);
    }

    @Override
    public void handleLoadPackage(XC_LoadPackage.LoadPackageParam param) {
        log("LOAD_PACKAGE reached: package=" + param.packageName
                + " process=" + param.processName
                + " firstApplication=" + param.isFirstApplication);
        if ("com.nianticlabs.pokemongo".equals(param.packageName)) {
            log("POKEMON_GO_MATCH reached");
        }
    }

    private static void log(String message) {
        Log.i(TAG, message);
        XposedBridge.log(TAG + ": " + message);
    }
}
