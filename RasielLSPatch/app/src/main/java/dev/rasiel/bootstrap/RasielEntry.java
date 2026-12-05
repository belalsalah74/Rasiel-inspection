package dev.rasiel.bootstrap;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.security.MessageDigest;
import java.util.Locale;
import java.util.concurrent.atomic.AtomicBoolean;

import dalvik.system.DexClassLoader;
import de.robv.android.xposed.IXposedHookLoadPackage;
import de.robv.android.xposed.XC_MethodHook;
import de.robv.android.xposed.XposedBridge;
import de.robv.android.xposed.XposedHelpers;
import de.robv.android.xposed.callbacks.XC_LoadPackage;

public final class RasielEntry implements IXposedHookLoadPackage {
    private static final String TAG = "RasielBootstrap";
    private static final String[] TARGET_PACKAGES = {
            "com.nianticlabs.pokemongo",
            "com.niantic.rasiel"
    };
    private static final String MODULE_PACKAGE = "dev.rasiel.bootstrap";
    private static final String GOOGLE_REDIRECT_SCHEME =
            "com.googleusercontent.apps.848232511240-dmrj3gba506c9svge2p9gq35p1fg654p";
    private static final String GOOGLE_REDIRECT_PATH = "/oauth2redirect";
    private static final String EXTRA_REDIRECT_URI = "dev.rasiel.bootstrap.extra.REDIRECT_URI";
    private static final String REDIRECT_ACTION = "dev.rasiel.bootstrap.action.GOOGLE_REDIRECT";
    private static final String GAME_ACTIVITY =
            "com.nianticproject.holoholo.libholoholo.unity.UnityMainActivity";

    private static final String DEX_SHA256 =
            "3341888255e7a9fa312062dfcf78e5c8a35a55cc517f483687281ceb5068fd1d";
    private static final String SO_SHA256 =
            "f6dd8f42cec06168316399b2d99e6037fe5cb2254a1f3da50846965a25cc2e53";

    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static final AtomicBoolean TASK_QUEUED = new AtomicBoolean(false);
    private static final AtomicBoolean NATIVE_LOAD_STARTED = new AtomicBoolean(false);
    private static final AtomicBoolean AUTH_HOOK_INSTALLED = new AtomicBoolean(false);
    private static final AtomicBoolean REDIRECT_DISPATCHING = new AtomicBoolean(false);
    private static volatile Uri pendingRedirectUri;
    private static volatile String lastRedirectUri;
    private static volatile DexClassLoader payloadLoader;
    private static volatile Class<?> menuHostClass;
    private static volatile boolean nativeLoadAttempted;
    private static volatile boolean nativeLoadSucceeded;
    private static volatile boolean overlayInitSucceeded;

    @Override
    public void handleLoadPackage(final XC_LoadPackage.LoadPackageParam lpparam) throws Throwable {
        if (!isTargetPackage(lpparam.packageName)
                || !isTargetProcess(lpparam.packageName, lpparam.processName)) {
            return;
        }

        XposedBridge.log(TAG + ": attached to " + lpparam.packageName
                + " process=" + lpparam.processName);

        installGoogleWebLoginHook(lpparam.classLoader);
        installLegacyRedirectHook(lpparam.classLoader);

        XposedHelpers.findAndHookMethod(
                Instrumentation.class,
                "callActivityOnNewIntent",
                Activity.class,
                Intent.class,
                new XC_MethodHook() {
                    @Override
                    protected void afterHookedMethod(MethodHookParam param) {
                        Activity activity = (Activity) param.args[0];
                        if (activity != null && isTargetPackage(activity.getPackageName())) {
                            captureRedirect(activity, (Intent) param.args[1]);
                        }
                    }
                }
        );

        XposedHelpers.findAndHookMethod(
                Instrumentation.class,
                "callActivityOnResume",
                Activity.class,
                new XC_MethodHook() {
                    @Override
                    protected void afterHookedMethod(MethodHookParam param) {
                        Activity activity = (Activity) param.args[0];
                        if (activity == null || !isTargetPackage(activity.getPackageName())) {
                            return;
                        }
                        // Cold-start OAuth returns arrive in Activity.getIntent(); warm returns
                        // are captured by callActivityOnNewIntent above.
                        captureRedirect(activity, activity.getIntent());
                        if (!isGameActivity(activity) || overlayInitSucceeded) {
                            return;
                        }
                        if (TASK_QUEUED.compareAndSet(false, true)) {
                            log("Unity activity resumed: " + activity.getClass().getName());
                            MAIN.postDelayed(new BootstrapTask(activity), 1200L);
                        }
                    }
                }
        );
    }


    private static boolean isTargetPackage(String packageName) {
        if (packageName == null) {
            return false;
        }
        for (String target : TARGET_PACKAGES) {
            if (target.equals(packageName)) {
                return true;
            }
        }
        return false;
    }

    private static boolean isTargetProcess(String packageName, String processName) {
        // Accept the main process and named app subprocesses for either supported package.
        return processName != null
                && (processName.equals(packageName)
                || processName.startsWith(packageName + ":"));
    }

    /**
     * Niantic's native GoogleSignInClient flow is not the web OAuth flow expected by the
     * bundled Rasiel GoogleWebAuth implementation. Intercept the exact Kotlin callback
     * entrypoint and hand the same Function1 callback to GoogleWebAuth.
     */
    private static void installGoogleWebLoginHook(ClassLoader gameClassLoader) {
        if (!AUTH_HOOK_INSTALLED.compareAndSet(false, true)) {
            return;
        }
        try {
            Class<?> companion = XposedHelpers.findClass(
                    "com.nianticlabs.platform.authgooglesignin.SignInManager$Companion",
                    gameClassLoader);
            Class<?> googleSignInClient = XposedHelpers.findClass(
                    "com.google.android.gms.auth.api.signin.GoogleSignInClient",
                    gameClassLoader);
            Class<?> function1 = XposedHelpers.findClass(
                    "kotlin.jvm.functions.Function1", gameClassLoader);

            XposedHelpers.findAndHookMethod(
                    companion,
                    "signIn",
                    Activity.class,
                    googleSignInClient,
                    function1,
                    new XC_MethodHook() {
                        @Override
                        protected void beforeHookedMethod(MethodHookParam param) {
                            Activity activity = (Activity) param.args[0];
                            Object callback = param.args[2];
                            if (activity == null || callback == null) {
                                log("Google web-login hook received an empty Activity/callback; "
                                        + "leaving the original Google Sign-In flow intact");
                                return;
                            }
                            if (invokeGoogleWebSignIn(activity, callback)) {
                                // Do not launch Google Play Services' native SignInHub UI.
                                param.setResult(null);
                            }
                        }
                    }
            );
            log("Hooked SignInManager$Companion.signIn(Activity, GoogleSignInClient, Function1)");
        } catch (Throwable error) {
            AUTH_HOOK_INSTALLED.set(false);
            log("Could not install Google web-login hook; native Google Sign-In remains enabled",
                    error);
        }
    }

    private static boolean invokeGoogleWebSignIn(Activity activity, Object callback) {
        DexClassLoader loader = payloadLoader;
        if (loader == null) {
            log("Google sign-in requested before Rasiel payload was ready; using original flow");
            return false;
        }
        try {
            Class<?> webAuth = Class.forName("com.holomod.GoogleWebAuth", true, loader);
            Method signIn = webAuth.getMethod("signIn", Activity.class, Object.class);
            signIn.invoke(null, activity, callback);
            log("Google sign-in redirected to Rasiel's PKCE browser OAuth flow");
            return true;
        } catch (Throwable error) {
            log("Could not start Rasiel browser OAuth; using original Google Sign-In flow",
                    unwrapReflectionError(error));
            return false;
        }
    }

    private static Throwable unwrapReflectionError(Throwable error) {
        Throwable current = error;
        while (current instanceof java.lang.reflect.InvocationTargetException
                && ((java.lang.reflect.InvocationTargetException) current).getCause() != null) {
            current = ((java.lang.reflect.InvocationTargetException) current).getCause();
        }
        return current;
    }

    private static void installLegacyRedirectHook(ClassLoader gameClassLoader) {
        try {
            Class<?> boot = XposedHelpers.findClassIfExists("com.holomod.Boot", gameClassLoader);
            if (boot == null) {
                log("No legacy Boot redirect class in target; companion callback Activity will handle redirects");
                return;
            }
            XposedHelpers.findAndHookMethod(
                    boot,
                    "onRedirect",
                    Uri.class,
                    new XC_MethodHook() {
                        @Override
                        protected void beforeHookedMethod(MethodHookParam param) {
                            Uri uri = (Uri) param.args[0];
                            if (isGoogleRedirect(uri)) {
                                queueGoogleRedirect(uri);
                                // The legacy Boot reflection bridge is not initialized by this
                                // LSPatch bootstrap. Deliver directly to the loaded payload instead.
                                param.setResult(null);
                            }
                        }
                    }
            );
            log("Hooked legacy Boot.onRedirect(Uri) for browser callback compatibility");
        } catch (Throwable error) {
            log("Could not hook legacy Boot redirect; companion callback Activity remains available",
                    error);
        }
    }

    private static void captureRedirect(Activity activity, Intent intent) {
        if (activity == null || intent == null) {
            return;
        }
        Uri uri = intent.getData();
        if (uri == null) {
            String raw = intent.getStringExtra(EXTRA_REDIRECT_URI);
            if (raw != null) {
                try {
                    uri = Uri.parse(raw);
                } catch (Throwable ignored) {
                }
            }
        }
        queueGoogleRedirect(uri);
    }

    private static void queueGoogleRedirect(Uri uri) {
        if (!isGoogleRedirect(uri)) {
            return;
        }
        String value = uri.toString();
        synchronized (RasielEntry.class) {
            if (value.equals(lastRedirectUri)) {
                return;
            }
            lastRedirectUri = value;
            pendingRedirectUri = uri;
        }
        log("Captured Google OAuth redirect in game process");
        dispatchPendingRedirect();
    }

    private static boolean isGoogleRedirect(Uri uri) {
        return uri != null
                && GOOGLE_REDIRECT_SCHEME.equals(uri.getScheme())
                && GOOGLE_REDIRECT_PATH.equals(uri.getPath());
    }

    private static void dispatchPendingRedirect() {
        final Uri uri = pendingRedirectUri;
        final DexClassLoader loader = payloadLoader;
        if (uri == null || loader == null
                || !REDIRECT_DISPATCHING.compareAndSet(false, true)) {
            return;
        }
        try {
            Class<?> webAuth = Class.forName("com.holomod.GoogleWebAuth", true, loader);
            Method onRedirect = webAuth.getMethod("onRedirect", Uri.class);
            onRedirect.invoke(null, uri);
            pendingRedirectUri = null;
            log("Delivered Google OAuth redirect to GoogleWebAuth.onRedirect()");
        } catch (Throwable error) {
            log("Could not deliver Google OAuth redirect; it remains pending for retry",
                    unwrapReflectionError(error));
        } finally {
            REDIRECT_DISPATCHING.set(false);
        }
    }

    private static boolean isGameActivity(Activity activity) {
        if (activity == null || activity.isFinishing()) {
            return false;
        }
        for (Class<?> type = activity.getClass(); type != null; type = type.getSuperclass()) {
            String name = type.getName();
            if (GAME_ACTIVITY.equals(name)
                    || "com.unity3d.player.UnityPlayerActivity".equals(name)
                    || "com.unity3d.player.UnityPlayerGameActivity".equals(name)) {
                return true;
            }
        }
        Intent intent = activity.getIntent();
        return activity.isTaskRoot()
                && intent != null
                && Intent.ACTION_MAIN.equals(intent.getAction());
    }

    private static final class BootstrapTask implements Runnable {
        private final Activity activity;
        private int attempts;

        BootstrapTask(Activity activity) {
            this.activity = activity;
        }

        @Override
        public void run() {
            try {
                if (activity.isFinishing() || activity.isDestroyed()) {
                    TASK_QUEUED.set(false);
                    return;
                }

                if (!nativeLoadSucceeded && !isMapped("libil2cpp.so")) {
                    retryOrStop("libil2cpp.so has not appeared in /proc/self/maps yet");
                    return;
                }

                if (!nativeLoadSucceeded) {
                    startNativeLoad(activity);
                    return;
                }

                if (!overlayInitSucceeded) {
                    initializeOverlay(activity);
                }

                TASK_QUEUED.set(false);
            } catch (Throwable error) {
                log("Bootstrap failed", error);
                // Keep the already-loaded DEX/native state. A later Activity resume may retry O().
                TASK_QUEUED.set(false);
            }
        }

        private void startNativeLoad(final Activity activity) {
            if (!NATIVE_LOAD_STARTED.compareAndSet(false, true)) {
                return;
            }
            log("Starting MenuHost.hostLoad()/nativeInit() on a worker thread");
            Thread worker = new Thread(new Runnable() {
                @Override
                public void run() {
                    try {
                        loadPayload(activity);
                        MAIN.post(new Runnable() {
                            @Override
                            public void run() {
                                NATIVE_LOAD_STARTED.set(false);
                                try {
                                    if (!activity.isFinishing() && !activity.isDestroyed()
                                            && nativeLoadSucceeded && !overlayInitSucceeded) {
                                        initializeOverlay(activity);
                                    }
                                } catch (Throwable error) {
                                    log("Overlay initialization failed", error);
                                } finally {
                                    TASK_QUEUED.set(false);
                                }
                            }
                        });
                    } catch (final Throwable error) {
                        log("Background native load failed", error);
                        NATIVE_LOAD_STARTED.set(false);
                        TASK_QUEUED.set(false);
                    }
                }
            }, "Rasiel-NativeInit");
            worker.setDaemon(true);
            worker.start();
        }

        private void retryOrStop(String reason) {
            attempts++;
            if (attempts >= 90) {
                log("Giving up after 90 seconds: " + reason);
                TASK_QUEUED.set(false);
                return;
            }
            if (attempts == 1 || attempts % 10 == 0) {
                log(reason + " (attempt " + attempts + "/90)");
            }
            MAIN.postDelayed(this, 1000L);
        }
    }

    private static synchronized void loadPayload(Activity activity) throws Throwable {
        if (nativeLoadSucceeded) {
            return;
        }
        if (nativeLoadAttempted) {
            throw new IllegalStateException("Native load was already attempted and failed; see logcat");
        }

        Context app = activity.getApplicationContext();
        File root = new File(app.getCodeCacheDir(), "rasiel-bootstrap");
        File optimized = new File(root, "odex");
        if (!root.exists() && !root.mkdirs()) {
            throw new IllegalStateException("Cannot create payload directory: " + root);
        }
        if (!optimized.exists() && !optimized.mkdirs()) {
            throw new IllegalStateException("Cannot create DEX optimized directory: " + optimized);
        }

        File dexFile = new File(root, "menu.dex");
        File nativeFile = new File(root, "libholomod.so");
        copyVerifiedAsset(app, "menu.dex", dexFile, DEX_SHA256);
        copyVerifiedAsset(app, "libholomod.so", nativeFile, SO_SHA256);

        // Android 14+ rejects dynamically loaded DEX files that are writable.
        // Apply this even when the cached DEX already exists from a prior launch.
        makeDexReadOnly(dexFile);

        if (!android.os.Process.is64Bit()) {
            throw new IllegalStateException("This payload is ARM64-only; target process is not 64-bit");
        }

        DexClassLoader loader = new DexClassLoader(
                dexFile.getAbsolutePath(),
                optimized.getAbsolutePath(),
                root.getAbsolutePath(),
                app.getClassLoader()
        );
        Class<?> host = Class.forName("com.holomod.MenuHost", true, loader);

        // O() uses a1() and registers pl0505; seed the current Unity Activity first.
        Field currentActivity = host.getField("s");
        currentActivity.set(null, activity);

        Method hostLoad = host.getMethod("hostLoad", String.class);
        nativeLoadAttempted = true;
        hostLoad.invoke(null, nativeFile.getAbsolutePath());

        payloadLoader = loader; // retain the DexClassLoader for the lifetime of the process
        menuHostClass = host;
        nativeLoadSucceeded = true;
        dispatchPendingRedirect();
        log("menu.dex loaded; MenuHost.hostLoad() returned after System.load + nativeInit()");
    }

    private static synchronized void initializeOverlay(Activity activity) throws Throwable {
        if (overlayInitSucceeded || menuHostClass == null) {
            return;
        }
        Field currentActivity = menuHostClass.getField("s");
        currentActivity.set(null, activity);

        // MenuHost.O() is the actual UI/bootstrap entrypoint. It obtains the Application
        // Context through ActivityThread, sets MenuHost.b and MenuHost.a, builds the overlay,
        // registers pl0505 ActivityLifecycleCallbacks, and schedules pl2429 nativeReady polling.
        Method initialize = menuHostClass.getMethod("O");
        initialize.invoke(null);
        overlayInitSucceeded = true;

        int ready = 0;
        try {
            ready = ((Integer) menuHostClass.getMethod("nativeReady").invoke(null)).intValue();
        } catch (Throwable ignored) {
        }
        log("MenuHost.O() returned; nativeReady()=" + ready
                + "; overlay permission may still need to be granted by Android");
    }

    private static boolean isMapped(String libraryName) {
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(
                new FileInputStream("/proc/self/maps")))) {
            String line;
            while ((line = reader.readLine()) != null) {
                if (line.contains(libraryName)) {
                    return true;
                }
            }
        } catch (Throwable error) {
            log("Could not inspect /proc/self/maps", error);
        }
        return false;
    }


    private static void makeDexReadOnly(File dexFile) throws Exception {
        // 0444: owner/group/other can read; nobody can write.
        android.system.Os.chmod(dexFile.getAbsolutePath(), 0444);
        android.system.StructStat stat = android.system.Os.stat(dexFile.getAbsolutePath());
        if ((stat.st_mode & 0222) != 0 || dexFile.canWrite()) {
            throw new SecurityException("Could not make DEX read-only: " + dexFile);
        }
        log("DEX permissions set to read-only before DexClassLoader");
    }

    private static void copyVerifiedAsset(Context target, String name, File destination,
                                          String expectedSha256) throws Exception {
        if (destination.isFile() && expectedSha256.equals(sha256(destination))) {
            return;
        }
        File parent = destination.getParentFile();
        if (parent != null && !parent.exists() && !parent.mkdirs()) {
            throw new IllegalStateException("Cannot create " + parent);
        }

        InputStream input = openModuleAsset(target, name);
        if (input == null) {
            throw new IllegalStateException("Cannot open module asset " + name
                    + "; install the Rasiel Bootstrap companion APK as well as embedding it");
        }
        File temporary = new File(destination.getAbsolutePath() + ".tmp");
        try (InputStream in = input; FileOutputStream out = new FileOutputStream(temporary)) {
            byte[] buffer = new byte[16384];
            int count;
            while ((count = in.read(buffer)) != -1) {
                out.write(buffer, 0, count);
            }
            out.getFD().sync();
        }
        if (!expectedSha256.equals(sha256(temporary))) {
            temporary.delete();
            throw new SecurityException("SHA-256 mismatch for " + name);
        }
        if (destination.exists() && !destination.delete()) {
            temporary.delete();
            throw new IllegalStateException("Cannot replace " + destination);
        }
        if (!temporary.renameTo(destination)) {
            temporary.delete();
            throw new IllegalStateException("Cannot move payload into place: " + destination);
        }
        log("Copied and verified " + name + " (" + destination.length() + " bytes)");
    }

    private static InputStream openModuleAsset(Context target, String name) {
        try {
            Context module = target.createPackageContext(
                    MODULE_PACKAGE, Context.CONTEXT_IGNORE_SECURITY);
            return module.getAssets().open(name);
        } catch (Throwable ignored) {
        }
        try {
            ClassLoader loader = RasielEntry.class.getClassLoader();
            InputStream stream = loader.getResourceAsStream("assets/" + name);
            if (stream != null) {
                return stream;
            }
            return loader.getResourceAsStream(name);
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static String sha256(File file) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (InputStream in = new FileInputStream(file)) {
            byte[] buffer = new byte[16384];
            int count;
            while ((count = in.read(buffer)) != -1) {
                digest.update(buffer, 0, count);
            }
        }
        byte[] bytes = digest.digest();
        StringBuilder result = new StringBuilder(bytes.length * 2);
        for (byte value : bytes) {
            result.append(String.format(Locale.ROOT, "%02x", value & 0xff));
        }
        return result.toString();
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
