package dev.jotnar.edda;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.DownloadManager;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.text.InputType;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.Toast;

/** Edda's web interface, full screen. The address is asked once; the login is the usual cookie. */
public class MainActivity extends Activity {
    private static final int PICK_FILE = 1;
    private WebView web;
    private SharedPreferences prefs;
    private ValueCallback<Uri[]> fileCallback;
    private AlertDialog dialog;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = getPreferences(MODE_PRIVATE);
        FrameLayout root = new FrameLayout(this);
        web = new WebView(this);
        root.addView(web);
        web.setScrollBarSize(Math.round(2 * getResources().getDisplayMetrics().density)); // the page's own bar: a line
        // Android 15+ draws behind the system bars and the keyboard: keep the page out from under them.
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            Insets i = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
            v.setPadding(i.left, i.top, i.right, i.bottom);
            return WindowInsets.CONSUMED;
        });
        setContentView(root);
        if ((getResources().getConfiguration().uiMode & 0x30) != 0x20) {
            getWindow().getInsetsController().setSystemBarsAppearance(0x18, 0x18); // dark icons on the light background
        }

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri to = request.getUrl();
                Uri home = Uri.parse(address());
                if (String.valueOf(to.getAuthority()).equals(home.getAuthority())) return false;
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, to)); // MusicBrainz and other sites: the browser
                } catch (ActivityNotFoundException ignored) {
                }
                return true;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) unreachable(String.valueOf(error.getDescription()));
            }
        });
        web.setWebChromeClient(new WebChromeClient() { // also gives the page its confirm() dialogs
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (fileCallback != null) fileCallback.onReceiveValue(null);
                fileCallback = callback;
                try {
                    startActivityForResult(params.createIntent(), PICK_FILE);
                } catch (ActivityNotFoundException e) {
                    fileCallback = null;
                    return false;
                }
                return true;
            }
        });
        web.setDownloadListener((url, agent, disposition, mime, length) -> {
            if (!url.startsWith("http")) return;
            DownloadManager.Request r = new DownloadManager.Request(Uri.parse(url));
            String cookie = CookieManager.getInstance().getCookie(url);
            if (cookie != null) r.addRequestHeader("Cookie", cookie);
            r.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
            r.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, URLUtil.guessFileName(url, disposition, mime));
            ((DownloadManager) getSystemService(DOWNLOAD_SERVICE)).enqueue(r);
            Toast.makeText(this, R.string.downloading, Toast.LENGTH_SHORT).show();
        });

        if (address().isEmpty()) askAddress();
        else if (state == null || web.restoreState(state) == null) web.loadUrl(address());
    }

    private String address() {
        return prefs.getString("address", "");
    }

    private void askAddress() {
        EditText input = new EditText(this);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        input.setHint(R.string.address_hint);
        input.setText(address());
        FrameLayout box = new FrameLayout(this);
        int pad = Math.round(20 * getResources().getDisplayMetrics().density);
        box.setPadding(pad, pad / 2, pad, 0);
        box.addView(input);
        dialog = new AlertDialog.Builder(this).setTitle(R.string.address_title).setView(box).setCancelable(false)
                .setPositiveButton(R.string.connect, (d, w) -> {
                    String url = input.getText().toString().trim();
                    if (url.isEmpty()) {
                        askAddress();
                        return;
                    }
                    if (!url.contains("://")) url = "http://" + url;
                    prefs.edit().putString("address", url).apply();
                    web.loadUrl(url);
                }).show();
    }

    private void unreachable(String why) {
        if (dialog != null && dialog.isShowing()) return;
        dialog = new AlertDialog.Builder(this).setTitle(R.string.unreachable).setMessage(address() + "\n" + why)
                .setPositiveButton(R.string.retry, (d, w) -> web.loadUrl(address()))
                .setNegativeButton(R.string.change, (d, w) -> askAddress()).show();
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        if (request != PICK_FILE || fileCallback == null) return;
        fileCallback.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result, data));
        fileCallback = null;
    }

    @Override
    public void onBackPressed() {
        // an open dialog closes first, as the Escape key would
        web.evaluateJavascript("(()=>{const d=[...document.querySelectorAll('dialog[open]')].pop();"
                + "if(!d)return false;d.dispatchEvent(new Event('cancel',{cancelable:true}));return true})()", closed -> {
            if ("true".equals(closed)) return;
            if (web.canGoBack()) web.goBack();
            else finish();
        });
    }

    @Override
    protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        web.saveState(state);
    }

    @Override
    protected void onPause() {
        super.onPause();
        CookieManager.getInstance().flush(); // keep the login if the app is killed
    }
}
