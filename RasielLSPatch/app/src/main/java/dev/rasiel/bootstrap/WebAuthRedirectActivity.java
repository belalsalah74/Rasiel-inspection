package dev.rasiel.bootstrap;

import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.net.Uri;
import android.os.Bundle;
import android.util.Log;

/**
 * Receives Google's custom-scheme OAuth redirect in the companion package, then forwards
 * the URI to the Unity Activity in the patched game. The target game APK's manifest does
 * not declare this redirect scheme, so the companion must own the intent filter.
 */
public final class WebAuthRedirectActivity extends Activity {
    private static final String TAG = "RasielWebRedirect";
    private static final String REDIRECT_SCHEME =
            "com.googleusercontent.apps.848232511240-dmrj3gba506c9svge2p9gq35p1fg654p";
    private static final String REDIRECT_PATH = "/oauth2redirect";
    private static final String REDIRECT_ACTION =
            "dev.rasiel.bootstrap.action.GOOGLE_REDIRECT";
    private static final String EXTRA_REDIRECT_URI =
            "dev.rasiel.bootstrap.extra.REDIRECT_URI";
    private static final String GAME_ACTIVITY =
            "com.nianticproject.holoholo.libholoholo.unity.UnityMainActivity";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        forward(getIntent());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        forward(intent);
    }

    private void forward(Intent incoming) {
        Uri uri = incoming == null ? null : incoming.getData();
        if (!isExpectedRedirect(uri)) {
            Log.w(TAG, "Rejected unexpected redirect URI: " + uri);
            finish();
            return;
        }

        String targetPackage = findTargetPackage();
        if (targetPackage == null) {
            Log.e(TAG, "Neither supported game package is installed; cannot forward OAuth code");
            finish();
            return;
        }

        Intent forwarded = new Intent(REDIRECT_ACTION);
        forwarded.setClassName(targetPackage, GAME_ACTIVITY);
        forwarded.setData(uri);
        forwarded.putExtra(EXTRA_REDIRECT_URI, uri.toString());
        forwarded.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                | Intent.FLAG_ACTIVITY_CLEAR_TOP
                | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        try {
            startActivity(forwarded);
            Log.i(TAG, "Forwarded OAuth redirect to " + targetPackage);
        } catch (Throwable error) {
            Log.e(TAG, "Could not forward redirect to Unity Activity", error);
            try {
                Intent launch = getPackageManager().getLaunchIntentForPackage(targetPackage);
                if (launch != null) {
                    launch.setAction(REDIRECT_ACTION);
                    launch.setData(uri);
                    launch.putExtra(EXTRA_REDIRECT_URI, uri.toString());
                    launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                            | Intent.FLAG_ACTIVITY_CLEAR_TOP
                            | Intent.FLAG_ACTIVITY_SINGLE_TOP);
                    startActivity(launch);
                }
            } catch (Throwable fallbackError) {
                Log.e(TAG, "Launch-intent fallback failed", fallbackError);
            }
        } finally {
            finish();
        }
    }

    private boolean isExpectedRedirect(Uri uri) {
        return uri != null
                && REDIRECT_SCHEME.equals(uri.getScheme())
                && REDIRECT_PATH.equals(uri.getPath());
    }

    private String findTargetPackage() {
        // Morphe/Rasiel is preferred because it is the package used by this installation.
        String[] candidates = {"com.niantic.rasiel", "com.nianticlabs.pokemongo"};
        for (String candidate : candidates) {
            try {
                PackageInfo ignored = getPackageManager().getPackageInfo(candidate, 0);
                return candidate;
            } catch (Throwable ignored) {
            }
        }
        return null;
    }
}
