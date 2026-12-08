package app.gridlab.viewer;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/**
 * 시장 알림을 휴대폰 알림으로 띄운다 (서버 없음).
 * 몇 시간마다 공개 자료 파일(alerts.json)을 받아 보고, 처음 보는 알림만 한 번 띄운다.
 * 이미 띄운 알림은 기억해 두고 다시 띄우지 않는다. 앱 안에서 '시장 알림 끄기'를 누르면 띄우지 않는다.
 * 휴대폰 안의 어떤 정보도 읽거나 보내지 않는다(자료 파일을 받기만 한다).
 */
public class AlertCheck extends JobService {
    static final String URL_ALERTS = "https://gmlckdqkr-star.github.io/1212/data/alerts.json";
    static final String CHANNEL = "market_alerts";
    static final String PREFS = "alerts";
    static final int JOB_ID = 1;
    static final long PERIOD_MS = 3L * 60L * 60L * 1000L;   // 3시간마다 (자료는 평일 아침에 한 번 바뀜)
    static final long MAX_AGE_MS = 7L * 24L * 60L * 60L * 1000L;   // 화면 카드와 같게, 생긴 지 7일 지난 알림은 띄우지 않음

    static boolean isOn(Context c) {
        return c.getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean("on", true);
    }

    static void setOn(Context c, boolean on) {
        c.getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean("on", on).apply();
    }

    static void ensureChannel(Context c) {
        if (Build.VERSION.SDK_INT < 26) return;
        NotificationManager nm = (NotificationManager) c.getSystemService(NOTIFICATION_SERVICE);
        if (nm == null || nm.getNotificationChannel(CHANNEL) != null) return;
        NotificationChannel ch = new NotificationChannel(CHANNEL, "시장 알림", NotificationManager.IMPORTANCE_HIGH);
        ch.setDescription("큰 움직임, 바닥·고점 징후가 새로 생기면 알려 줍니다");
        ch.enableVibration(true);
        nm.createNotificationChannel(ch);
    }

    /** 주기 확인을 예약한다. 이미 같은 예약이 있으면 그대로 둔다. */
    static void schedule(Context c) {
        JobScheduler js = (JobScheduler) c.getSystemService(JOB_SCHEDULER_SERVICE);
        if (js == null) return;
        for (JobInfo j : js.getAllPendingJobs()) {
            if (j.getId() == JOB_ID && j.getIntervalMillis() == PERIOD_MS) return;
        }
        JobInfo job = new JobInfo.Builder(JOB_ID, new ComponentName(c, AlertCheck.class))
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                .setPeriodic(PERIOD_MS)
                .setPersisted(true)                 // 휴대폰을 껐다 켜도 이어서
                .build();
        js.schedule(job);
    }

    @Override
    public boolean onStartJob(final JobParameters params) {
        new Thread(new Runnable() {
            @Override public void run() {
                boolean retry = false;
                try { check(AlertCheck.this); } catch (Exception e) { retry = true; }
                jobFinished(params, retry);
            }
        }).start();
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters params) {
        return true;
    }

    private static String fetch() throws Exception {
        HttpURLConnection h = (HttpURLConnection) new URL(URL_ALERTS).openConnection();
        h.setConnectTimeout(15000);
        h.setReadTimeout(15000);
        h.setUseCaches(false);
        h.setRequestProperty("Cache-Control", "no-cache");
        try {
            if (h.getResponseCode() != 200) throw new Exception("HTTP " + h.getResponseCode());
            InputStream in = h.getInputStream();
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            return out.toString("UTF-8");
        } finally {
            h.disconnect();
        }
    }

    private static long day(String s) {
        try {
            return new SimpleDateFormat("yyyy-MM-dd", Locale.US).parse(s).getTime();
        } catch (Exception e) {
            return -1L;
        }
    }

    /** 자료를 받아 새 알림이 있으면 하나로 묶어 띄운다. */
    static void check(Context c) throws Exception {
        JSONObject a = new JSONObject(fetch());
        JSONArray act = a.optJSONArray("active");
        if (act == null) return;
        long base = day(a.optString("asof", ""));
        SharedPreferences p = c.getSharedPreferences(PREFS, MODE_PRIVATE);
        Set<String> seen = new HashSet<String>(p.getStringSet("seen", new HashSet<String>()));
        Set<String> now = new HashSet<String>();
        List<JSONObject> fresh = new ArrayList<JSONObject>();
        for (int i = 0; i < act.length(); i++) {
            JSONObject x = act.optJSONObject(i);
            if (x == null) continue;
            String id = x.optString("key") + "@" + x.optString("since");
            now.add(id);
            if (seen.contains(id)) continue;
            long t = day(x.optString("since", ""));
            if (base > 0 && t > 0 && base - t > MAX_AGE_MS) continue;
            fresh.add(x);
        }
        // 기억은 지금 켜져 있는 알림만 남긴다(조건이 풀렸다 다시 생기면 날짜가 바뀌어 새 알림이 된다)
        Set<String> keep = new HashSet<String>();
        for (String s : seen) if (now.contains(s)) keep.add(s);
        keep.addAll(now);
        p.edit().putStringSet("seen", keep).apply();
        if (fresh.isEmpty() || !isOn(c)) return;
        show(c, fresh);
    }

    private static void show(Context c, List<JSONObject> list) {
        ensureChannel(c);
        NotificationManager nm = (NotificationManager) c.getSystemService(NOTIFICATION_SERVICE);
        if (nm == null) return;
        if (Build.VERSION.SDK_INT >= 24 && !nm.areNotificationsEnabled()) return;
        JSONObject first = list.get(0);
        String title = list.size() == 1 ? first.optString("title") : "CH바닥탐지 시장 알림 " + list.size() + "건";
        StringBuilder body = new StringBuilder();
        for (JSONObject x : list) {
            if (body.length() > 0) body.append('\n');
            body.append(list.size() == 1 ? x.optString("text") : "• " + x.optString("title"));
        }
        body.append("\n수리적 참고 자료이며 투자 조언이 아님");
        Intent open = new Intent(c, MainActivity.class);
        open.putExtra(MainActivity.EXTRA_HREF, list.size() == 1 ? first.optString("href", "#/") : "#/");
        open.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0);
        PendingIntent pi = PendingIntent.getActivity(c, 0, open, flags);
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(c, CHANNEL) : new Notification.Builder(c);
        b.setSmallIcon(R.drawable.ic_stat_alert)
                .setContentTitle(title)
                .setContentText(body.toString().split("\n")[0])
                .setStyle(new Notification.BigTextStyle().bigText(body.toString()))
                .setContentIntent(pi)
                .setAutoCancel(true)
                .setPriority(Notification.PRIORITY_HIGH)
                .setDefaults(Notification.DEFAULT_ALL);
        nm.notify((int) (System.currentTimeMillis() / 1000L), b.build());
    }
}
