package xyz.dalemdev.todolist;

import android.content.Context;
import android.graphics.Typeface;
import android.graphics.drawable.StateListDrawable;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkInfo;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.widget.Button;
import android.widget.TextView;

import androidx.core.content.res.ResourcesCompat;

import com.getcapacitor.BridgeActivity;
import com.getcapacitor.BridgeWebViewClient;

public class MainActivity extends BridgeActivity {

    private static final long LOAD_TIMEOUT_MS = 20000;

    private View offlineScreen;
    private boolean offlineVisible;
    private boolean mainFrameFailed;
    private boolean loading;
    private ConnectivityManager connectivityManager;
    private ConnectivityManager.NetworkCallback networkCallback;

    private final Runnable loadTimeout = new Runnable() {
        @Override
        public void run() {
            if (loading) {
                loading = false;
                showOffline();
            }
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        if (bridge == null) {
            return;
        }
        connectivityManager = (ConnectivityManager) getSystemService(Context.CONNECTIVITY_SERVICE);
        setupOfflineScreen();
        bridge.setWebViewClient(new OfflineAwareClient());
        if (!hasNetwork()) {
            showOffline();
        }
    }

    private void setupOfflineScreen() {
        ViewGroup root = findViewById(android.R.id.content);
        offlineScreen = getLayoutInflater().inflate(R.layout.offline_screen, root, false);
        root.addView(offlineScreen);
        offlineScreen.setVisibility(View.GONE);

        float density = getResources().getDisplayMetrics().density;
        View window = offlineScreen.findViewById(R.id.offline_window);
        window.setBackground(new Win95BorderDrawable(Win95BorderDrawable.WINDOW, density));

        Button retry = offlineScreen.findViewById(R.id.offline_retry);
        StateListDrawable states = new StateListDrawable();
        states.addState(new int[] {android.R.attr.state_pressed}, new Win95BorderDrawable(Win95BorderDrawable.BUTTON_PRESSED, density));
        states.addState(new int[0], new Win95BorderDrawable(Win95BorderDrawable.BUTTON, density));
        retry.setBackground(states);
        retry.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                retry();
            }
        });

        Typeface font = ResourcesCompat.getFont(this, R.font.press_start_2p);
        if (font != null) {
            ((TextView) offlineScreen.findViewById(R.id.offline_title)).setTypeface(font);
            ((TextView) offlineScreen.findViewById(R.id.offline_text)).setTypeface(font);
            retry.setTypeface(font);
        }
    }

    private boolean hasNetwork() {
        if (connectivityManager == null) {
            return true;
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            Network network = connectivityManager.getActiveNetwork();
            if (network == null) {
                return false;
            }
            NetworkCapabilities capabilities = connectivityManager.getNetworkCapabilities(network);
            return capabilities != null && capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET);
        }
        NetworkInfo info = connectivityManager.getActiveNetworkInfo();
        return info != null && info.isConnected();
    }

    private void showOffline() {
        offlineVisible = true;
        loading = false;
        offlineScreen.removeCallbacks(loadTimeout);
        offlineScreen.setVisibility(View.VISIBLE);
        offlineScreen.bringToFront();
    }

    private void hideOffline() {
        offlineVisible = false;
        offlineScreen.setVisibility(View.GONE);
    }

    private void retry() {
        if (!hasNetwork()) {
            showOffline();
            return;
        }
        reloadApp();
    }

    private void reloadApp() {
        WebView webView = bridge.getWebView();
        String url = bridge.getAppUrl();
        if (webView == null || url == null) {
            return;
        }
        loading = true;
        mainFrameFailed = false;
        offlineScreen.removeCallbacks(loadTimeout);
        offlineScreen.postDelayed(loadTimeout, LOAD_TIMEOUT_MS);
        webView.stopLoading();
        webView.loadUrl(url);
    }

    @Override
    public void onStart() {
        super.onStart();
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.N || connectivityManager == null || networkCallback != null) {
            return;
        }
        networkCallback = new ConnectivityManager.NetworkCallback() {
            @Override
            public void onAvailable(Network network) {
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        if (offlineVisible && !loading) {
                            reloadApp();
                        }
                    }
                });
            }
        };
        try {
            connectivityManager.registerDefaultNetworkCallback(networkCallback);
        } catch (RuntimeException ex) {
            networkCallback = null;
        }
    }

    @Override
    public void onStop() {
        super.onStop();
        if (connectivityManager != null && networkCallback != null) {
            try {
                connectivityManager.unregisterNetworkCallback(networkCallback);
            } catch (RuntimeException ignored) {
            }
            networkCallback = null;
        }
    }

    private final class OfflineAwareClient extends BridgeWebViewClient {

        OfflineAwareClient() {
            super(bridge);
        }

        @Override
        public void onPageStarted(WebView view, String url, android.graphics.Bitmap favicon) {
            super.onPageStarted(view, url, favicon);
            mainFrameFailed = false;
        }

        @Override
        @SuppressWarnings("deprecation")
        public void onReceivedError(WebView view, int errorCode, String description, String failingUrl) {
            super.onReceivedError(view, errorCode, description, failingUrl);
            if (Build.VERSION.SDK_INT < Build.VERSION_CODES.M) {
                mainFrameFailed = true;
                showOffline();
            }
        }

        @Override
        public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
            super.onReceivedError(view, request, error);
            if (request.isForMainFrame()) {
                mainFrameFailed = true;
                showOffline();
            }
        }

        @Override
        public void onReceivedHttpError(WebView view, WebResourceRequest request, WebResourceResponse errorResponse) {
            super.onReceivedHttpError(view, request, errorResponse);
            if (request.isForMainFrame()) {
                mainFrameFailed = true;
                showOffline();
            }
        }

        @Override
        public void onPageFinished(WebView view, String url) {
            super.onPageFinished(view, url);
            if (mainFrameFailed || url == null || url.startsWith("about:") || url.startsWith("chrome-error:")) {
                return;
            }
            String appUrl = bridge.getAppUrl();
            if (appUrl != null && url.startsWith(appUrl)) {
                loading = false;
                offlineScreen.removeCallbacks(loadTimeout);
                hideOffline();
            }
        }
    }
}
