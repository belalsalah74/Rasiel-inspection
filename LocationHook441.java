package dev.rasiel.bootstrap;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.location.Location;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.Log;

import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicLong;

import de.robv.android.xposed.IXposedHookLoadPackage;
import de.robv.android.xposed.XC_MethodHook;
import de.robv.android.xposed.XposedBridge;
import de.robv.android.xposed.XposedHelpers;
import de.robv.android.xposed.callbacks.XC_LoadPackage;

/** Additive 0.441.0 GPS bridge. The original bootstrap stays untouched. */
public final class LocationHook441 implements IXposedHookLoadPackage {
    private static final String TAG = "RasielLocation441";
    private static final String MANAGER = "com.nianticlabs.nia.location.NianticLocationManager";
    private static final String PROVIDER = "com.nianticlabs.nia.location.NianticLocationProvider";
    private static final String STATUS = "com.nianticlabs.nia.contextservice.ServiceStatus";
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static final AtomicBoolean PROVIDER_HOOKED = new AtomicBoolean(false);
    private static final AtomicBoolean UPDATE_HOOKED = new AtomicBoolean(false);
    private static final AtomicBoolean RESUME_HOOKED = new AtomicBoolean(false);
    private static final AtomicBoolean ATTACH_QUEUED = new AtomicBoolean(false);
    private static final AtomicLong CALLBACKS = new AtomicLong(0L);
    private static final AtomicLong REPLACED = new AtomicLong(0L);

    private static volatile Context appContext;
    private static volatile Object nianticManager;
    private static volatile Object attachedManager;
    private static volatile Class<?> menuHost;
    private static volatile int attachAttempts;

    @Override
    public void handleLoadPackage(final XC_LoadPackage.LoadPackageParam p) {
        if (p.packageName == null || p.processName == null
                || !(p.processName.equals(p.packageName)
                || p.processName.startsWith(p.packageName + ":"))
                || !(p.packageName.equals("com.nianticlabs.pokemongo")
                || p.packageName.equals("com.niantic.rasiel"))) {
            return;
        }
        log("attached to " + p.packageName + " process=" + p.processName);
        installGameHooks(p.classLoader);
        if (RESUME_HOOKED.compareAndSet(false, true)) {
            try {
                XposedHelpers.findAndHookMethod(Instrumentation.class,
                        "callActivityOnResume", Activity.class, new XC_MethodHook() {
                    @Override protected void afterHookedMethod(MethodHookParam param) {
                        Activity a = (Activity) param.args[0];
                        if (a != null) {
                            appContext = a.getApplicationContext();
                            if (!PROVIDER_HOOKED.get() || !UPDATE_HOOKED.get()) {
                                installGameHooks(p.classLoader);
                            }
                            queueAttach();
                        }
                    }
                });
                log("installed Activity resume/context hook");
            } catch (Throwable t) {
                RESUME_HOOKED.set(false);
                log("failed to install Activity resume hook", t);
            }
        }
    }

    private static synchronized void installGameHooks(ClassLoader loader) {
        try {
            final Class<?> managerClass = XposedHelpers.findClass(MANAGER, loader);
            final Class<?> providerClass = XposedHelpers.findClass(PROVIDER, loader);
            final Class<?> statusClass = XposedHelpers.findClass(STATUS, loader);

            if (PROVIDER_HOOKED.compareAndSet(false, true)) {
                try {
                    XposedHelpers.findAndHookMethod(managerClass, "addLocationProvider",
                            providerClass, new XC_MethodHook() {
                        @Override protected void afterHookedMethod(MethodHookParam param) {
                            try {
                                Object provider = param.args[0];
                                Object name = XposedHelpers.callMethod(provider, "getProviderName");
                                if (name != null && "fused".equalsIgnoreCase(name.toString())) {
                                    nianticManager = param.thisObject;
                                    attachAttempts = 0;
                                    log("captured Niantic manager after fused provider registration");
                                    queueAttach();
                                }
                            } catch (Throwable t) { log("provider callback failed", t); }
                        }
                    });
                    log("hooked NianticLocationManager.addLocationProvider");
                } catch (Throwable t) {
                    PROVIDER_HOOKED.set(false);
                    throw t;
                }
            }

            if (UPDATE_HOOKED.compareAndSet(false, true)) {
                try {
                    XposedHelpers.findAndHookMethod(managerClass, "notifyLocationUpdate",
                            String.class, Location.class, statusClass, new XC_MethodHook() {
                        @Override protected void beforeHookedMethod(MethodHookParam param) {
                            long n = CALLBACKS.incrementAndGet();
                            String provider = param.args[0] == null ? "" : param.args[0].toString();
                            if ("fused".equalsIgnoreCase(provider)) {
                                nianticManager = param.thisObject;
                                queueAttach();
                            }
                            if (n == 1 || n % 120 == 0) {
                                log("Niantic location callback provider=" + provider + " count=" + n);
                            }
                            applySpoof(param, provider);
                        }
                    });
                    log("hooked NianticLocationManager.notifyLocationUpdate");
                } catch (Throwable t) {
                    UPDATE_HOOKED.set(false);
                    throw t;
                }
            }
        } catch (Throwable t) {
            log("Niantic 0.441.0 hook install attempt failed", t);
        }
    }

    private static void applySpoof(XC_MethodHook.MethodHookParam param, String provider) {
        try {
            Class<?> host = getMenuHost();
            if (host == null || param.args[1] == null) return;
            if (!host.getField("spoofEnabled").getBoolean(null)) return;
            double lat = host.getField("spoofLat").getDouble(null);
            double lon = host.getField("spoofLng").getDouble(null);
            if (Double.isNaN(lat) || Double.isInfinite(lat) || lat < -90 || lat > 90
                    || Double.isNaN(lon) || Double.isInfinite(lon) || lon < -180 || lon > 180) {
                log("ignored invalid spoof coordinate values");
                return;
            }
            Location replacement = new Location((Location) param.args[1]);
            replacement.setLatitude(lat);
            replacement.setLongitude(lon);
            replacement.setAccuracy(5.0f);
            replacement.setTime(System.currentTimeMillis());
            replacement.setElapsedRealtimeNanos(SystemClock.elapsedRealtimeNanos());
            param.args[1] = replacement;
            long n = REPLACED.incrementAndGet();
            if (n == 1 || n % 120 == 0) {
                log("spoof Location substituted before native handoff; provider="
                        + provider + " replacements=" + n);
            }
        } catch (Throwable t) { log("spoof substitution failed", t); }
    }

    private static Class<?> getMenuHost() {
        Class<?> cached = menuHost;
        if (cached != null) return cached;
        try {
            ClassLoader moduleLoader = LocationHook441.class.getClassLoader();
            Class<?> bootstrap = Class.forName("dev.rasiel.bootstrap.RasielEntry", false, moduleLoader);
            Field loaderField = bootstrap.getDeclaredField("payloadLoader");
            loaderField.setAccessible(true);
            Object loader = loaderField.get(null);
            if (!(loader instanceof ClassLoader)) return null;
            cached = Class.forName("com.holomod.MenuHost", true, (ClassLoader) loader);
            menuHost = cached;
            return cached;
        } catch (Throwable ignored) { return null; }
    }

    private static void queueAttach() {
        final Object target = nianticManager;
        if (target == null || target == attachedManager || appContext == null
                || !ATTACH_QUEUED.compareAndSet(false, true)) return;
        MAIN.postDelayed(new Runnable() {
            @Override public void run() {
                ATTACH_QUEUED.set(false);
                if (nianticManager != target || attachedManager == target) return;
                try {
                    Class<?> host = getMenuHost();
                    if (host != null) {
                        int ready = ((Integer) host.getMethod("nativeReady").invoke(null)).intValue();
                        if (ready == 1) {
                            Method attach = host.getMethod("onLocationManager", Object.class, Context.class);
                            attach.invoke(null, target, appContext);
                            attachedManager = target;
                            log("attached Niantic manager to MenuHost.onLocationManager");
                            return;
                        }
                    }
                } catch (Throwable t) { log("MenuHost manager attach attempt failed", t); }
                if (++attachAttempts < 180) queueAttach();
            }
        }, 400L);
    }

    private static void log(String message) {
        Log.i(TAG, message);
        XposedBridge.log(TAG + ": " + message);
    }
    private static void log(String message, Throwable error) {
        Log.e(TAG, message, error);
        XposedBridge.log(TAG + ": " + message + " - " + Log.getStackTraceString(error));
    }
}
