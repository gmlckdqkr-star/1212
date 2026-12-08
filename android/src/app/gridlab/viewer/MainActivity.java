package app.gridlab.viewer;

import android.app.Activity;
import android.app.NotificationManager;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.webkit.JavascriptInterface;
import android.graphics.Bitmap;
import android.net.Uri;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.ViewGroup;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

/**
 * 웹 화면을 그대로 감싸는 앱 틀.
 * 화면과 자료는 모두 아래 주소에서 불러오므로, 웹이 바뀌면 앱도 같이 바뀐다.
 * 이 앱은 휴대폰 안의 어떤 정보도 읽지 않는다. 인터넷과, 시장 알림을 띄우는 알림 권한만 쓴다.
 */
public class MainActivity extends Activity {
    private static final String HOST = "gmlckdqkr-star.github.io";
    private static final String PATH = "/1212/";
    private static final String HOME = "https://" + HOST + PATH;
    /** 웹 화면이 "앱으로 열렸다"는 것을 알아보는 표시 (site/app.js 의 IN_APK). */
    private static final String UA_MARK = " GridApp/1";
    /** 이만큼 쉬었다가 돌아오면 새 자료를 받도록 화면을 다시 불러온다. */
    private static final long STALE_MS = 30L * 60L * 1000L;
    /** 알림을 눌러 열 때 보여 줄 화면(#/t/SOXL 같은 앱 안 주소). */
    static final String EXTRA_HREF = "href";
    private static final String PERM_NOTIFY = "android.permission.POST_NOTIFICATIONS";

    private WebView web;
    private boolean offline = false;      // 지금 "연결 안 됨" 화면을 보여 주는 중인지
    private boolean loadFailed = false;   // 방금 불러오기가 실패했는지
    private long pausedAt = 0L;

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        web = new WebView(this);
        web.setBackgroundColor(getResources().getColor(R.color.bar));
        setContentView(web, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);      // 초대 코드, 보기 설정을 기억하는 데 필요
        s.setDatabaseEnabled(true);
        s.setTextZoom(100);                // 브라우저에서 보던 글자 크기와 같게
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setSupportMultipleWindows(false);
        s.setUserAgentString(s.getUserAgentString() + UA_MARK);

        web.setWebViewClient(new Client());
        web.addJavascriptInterface(new Bridge(), "GridApp");   // 화면의 '시장 알림 켜기/끄기'를 앱 알림에도 적용
        String start = hrefUrl(getIntent());
        if (start != null) web.loadUrl(start);
        else if (saved == null || web.restoreState(saved) == null) web.loadUrl(HOME);

        try {   // 알림 준비가 실패해도 화면은 열려야 한다
            AlertCheck.ensureChannel(this);
            AlertCheck.schedule(this);
            if (AlertCheck.isOn(this)) askNotifyPermission();
        } catch (Exception ignored) {
            // 알림 없이 계속
        }
    }

    /** 알림에서 넘어온 앱 안 주소(#/…)만 받아 들인다. */
    private static String hrefUrl(Intent i) {
        String h = i == null ? null : i.getStringExtra(EXTRA_HREF);
        if (h == null || !h.matches("#/[A-Za-z0-9/._\\-]*")) return null;
        return HOME + h;
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        setIntent(i);
        String u = hrefUrl(i);
        if (u != null && web != null) web.loadUrl(u);
    }

    /** 안드로이드 13부터는 알림을 띄우려면 한 번 허락을 받아야 한다. */
    private void askNotifyPermission() {
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(PERM_NOTIFY) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{PERM_NOTIFY}, 7);
        }
    }

    private String notifyState() {
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(PERM_NOTIFY) != PackageManager.PERMISSION_GRANTED) return "denied";
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        if (nm != null && !nm.areNotificationsEnabled()) return "denied";
        return "granted";
    }

    /** 웹 화면(site/app.js)이 부르는 작은 다리. 우리 주소의 화면만 앱 안에서 열리므로 다른 사이트는 부를 수 없다. */
    private final class Bridge {
        @JavascriptInterface
        public void setAlerts(final boolean on) {
            AlertCheck.setOn(MainActivity.this, on);
            if (on) runOnUiThread(new Runnable() { @Override public void run() { askNotifyPermission(); } });
        }

        @JavascriptInterface
        public boolean alertsOn() {
            return AlertCheck.isOn(MainActivity.this);
        }

        @JavascriptInterface
        public String notifyPermission() {
            return notifyState();
        }

        @JavascriptInterface
        public void openNotifySettings() {
            runOnUiThread(new Runnable() { @Override public void run() {
                try {
                    Intent i = new Intent("android.settings.APP_NOTIFICATION_SETTINGS");
                    i.putExtra("android.provider.extra.APP_PACKAGE", getPackageName());
                    startActivity(i);
                } catch (Exception ignored) {
                    // 설정 화면을 열 수 없으면 아무 일도 하지 않는다.
                }
            } });
        }
    }

    private static boolean isOurs(Uri u) {
        if (u == null) return false;
        String path = u.getPath();
        return "https".equalsIgnoreCase(u.getScheme())
                && HOST.equalsIgnoreCase(u.getHost())
                && path != null && path.startsWith(PATH);
    }

    private void showOffline() {
        offline = true;
        String html = "<!doctype html><html lang=\"ko\"><head><meta charset=\"utf-8\">"
                + "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"></head>"
                + "<body style=\"margin:0;background:#121314;color:#e8eaed;font-family:sans-serif;"
                + "display:flex;min-height:100vh;align-items:center;justify-content:center;text-align:center\">"
                + "<div style=\"padding:24px\"><p style=\"font-size:18px\">인터넷에 연결되지 않았습니다.</p>"
                + "<p style=\"color:#9aa0a6\">연결을 확인한 뒤 다시 시도해 주세요.</p>"
                + "<p><a href=\"" + HOME + "\" style=\"display:inline-block;margin-top:12px;padding:12px 22px;"
                + "border-radius:10px;background:#5aa9f0;color:#0b0c0d;text-decoration:none;font-weight:700\">"
                + "다시 시도</a></p></div></body></html>";
        web.loadDataWithBaseURL(null, html, "text/html", "UTF-8", null);
    }

    private final class Client extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
            Uri u = req.getUrl();
            if (isOurs(u)) return false;            // 우리 화면은 앱 안에서
            try {                                   // 바깥 주소(뉴스 등)는 브라우저로
                Intent i = new Intent(Intent.ACTION_VIEW, u);
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(i);
            } catch (Exception ignored) {
                // 열 수 있는 앱이 없으면 아무 일도 하지 않는다.
            }
            return true;
        }

        @Override
        public void onPageStarted(WebView view, String url, Bitmap favicon) {
            if (url != null && url.startsWith(HOME)) loadFailed = false;
        }

        @Override
        public void onPageFinished(WebView view, String url) {
            // 실패한 불러오기도 "끝났다"는 신호가 오므로, 성공했을 때만 표시를 지운다.
            if (url != null && url.startsWith(HOME) && !loadFailed) offline = false;
        }

        @Override
        public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError err) {
            if (req.isForMainFrame() && isOurs(req.getUrl())) {
                loadFailed = true;
                showOffline();
            }
        }

        @Override
        public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
            // 화면을 그리는 부분이 꺼졌을 때 앱이 같이 죽지 않게 새로 만든다.
            if (web != null) {
                ViewGroup parent = (ViewGroup) web.getParent();
                if (parent != null) parent.removeView(web);
                web.destroy();
                web = null;
            }
            recreate();
            return true;
        }
    }

    @Override
    public void onBackPressed() {
        if (!offline && web != null && web.canGoBack()) {
            web.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (web == null) return;
        web.onResume();
        if (pausedAt > 0L && SystemClock.elapsedRealtime() - pausedAt > STALE_MS) {
            if (offline) web.loadUrl(HOME); else web.reload();
        }
        pausedAt = 0L;
    }

    @Override
    protected void onPause() {
        pausedAt = SystemClock.elapsedRealtime();
        if (web != null) web.onPause();
        super.onPause();
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        if (web != null && !offline) web.saveState(out);
    }

    @Override
    protected void onDestroy() {
        if (web != null) {
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }
}
