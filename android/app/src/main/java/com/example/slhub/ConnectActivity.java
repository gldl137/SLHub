package com.example.slhub;

import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import android.os.Bundle;
import android.text.TextUtils;
import android.text.method.HideReturnsTransformationMethod;
import android.text.method.PasswordTransformationMethod;
import android.view.Gravity;
import android.view.View;
import android.webkit.CookieManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ImageButton;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

import androidx.appcompat.app.AppCompatActivity;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowInsetsCompat;

import org.json.JSONObject;

import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

/**
 * 连接设置页（启动 Activity），AmcdHub 风格原生界面。
 * 填写「服务器地址」+「访问密码」，地址可达后自动登录并注入 Cookie。
 * 成功连接过的地址会保存到「已保存的服务」，点击可快速切换，右侧可删除。
 * 密码支持显示/隐藏切换；不再提供备用地址输入框。
 */
public class ConnectActivity extends AppCompatActivity {

    static final String PREF_PRIMARY = "primary_url";
    // 兼容旧版本：不再在界面上填备用地址，但保留常量供 MainActivity 读取历史值
    static final String PREF_BACKUP = "backup_url";
    static final String PREF_CURRENT = "server_current";
    static final String PREF_PASSWORD = "auth_password";
    static final String PREF_AUTH_COOKIE = "auth_cookie";
    private static final String PREF_SAVED_SERVERS = "saved_servers";

    private SharedPreferences prefs;
    private EditText etUrl, etPassword;
    private ImageButton btnEye;
    private TextView tvError, tvSavedTitle;
    private LinearLayout savedList;
    private ProgressBar progress;
    private Button btnConnect;

    /** 连接探测结果 */
    private static class ProbeResult {
        boolean ok;
        String url;
        String error;
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        SystemBars.applyLogin(this);
        prefs = SecurePrefs.get(this);

        // 已保存过可用地址且非强制进入：直接进主界面（主界面自己会做连通性回退）
        boolean force = getIntent() != null && getIntent().getBooleanExtra("force_settings", false);
        String saved = prefs.getString(PREF_CURRENT, "");
        if (!force && saved != null && !saved.isEmpty()) {
            startActivity(new Intent(this, MainActivity.class));
            finish();
            return;
        }

        setContentView(R.layout.activity_connect);
        applySystemBarPadding();

        etUrl = findViewById(R.id.etUrl);
        etPassword = findViewById(R.id.etPassword);
        btnEye = findViewById(R.id.btnEye);
        tvError = findViewById(R.id.tvError);
        tvSavedTitle = findViewById(R.id.tvSavedTitle);
        savedList = findViewById(R.id.savedList);
        progress = findViewById(R.id.progress);
        btnConnect = findViewById(R.id.btnConnect);

        // 禁用自动填充，避免部分 ROM 给输入框加黄色高亮背景
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            etUrl.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
            etPassword.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        }

        String lastUrl = prefs.getString(PREF_PRIMARY, "");
        if (lastUrl.isEmpty()) {
            List<String> servers = loadServers();
            if (!servers.isEmpty()) lastUrl = servers.get(0);
        }
        etUrl.setText(lastUrl);
        // 首次使用预填默认密码 admin（服务器首次启动会启用该密码），改过密码后按保存值回填
        etPassword.setText(prefs.getString(PREF_PASSWORD, "admin"));

        btnEye.setOnClickListener(v -> togglePasswordVisibility());
        btnConnect.setOnClickListener(v -> doConnect());
        renderSavedServers();
    }

    /**
     * 沉浸式页面不再由系统给内容让位：手动把状态栏 / 导航栏 / 输入法高度
     * 叠加到 ScrollView 的上下 padding，避免表单被栏或键盘盖住。
     */
    private void applySystemBarPadding() {
        View root = findViewById(R.id.connectRoot);
        if (root == null) return;
        float density = getResources().getDisplayMetrics().density;
        final int baseTop = Math.round(24 * density);
        final int baseBottom = Math.round(32 * density);
        final int statusFallback = systemBarHeight("status_bar_height", Math.round(24 * density));
        final int navFallback = systemBarHeight("navigation_bar_height", Math.round(16 * density));
        ViewCompat.setOnApplyWindowInsetsListener(root, (v, insets) -> {
            Insets bars = insets.getInsets(WindowInsetsCompat.Type.systemBars());
            Insets ime = insets.getInsets(WindowInsetsCompat.Type.ime());
            int top = baseTop + (bars.top > 0 ? bars.top : statusFallback);
            int bottom = baseBottom + (ime.bottom > 0 ? ime.bottom
                    : (bars.bottom > 0 ? bars.bottom : navFallback));
            v.setPadding(v.getPaddingLeft(), top, v.getPaddingRight(), bottom);
            return insets;
        });
    }

    private int systemBarHeight(String name, int fallback) {
        int id = getResources().getIdentifier(name, "dimen", "android");
        return id > 0 ? getResources().getDimensionPixelSize(id) : fallback;
    }

    /** 密码显示 / 隐藏切换 */
    private void togglePasswordVisibility() {
        boolean showing = etPassword.getTransformationMethod() instanceof HideReturnsTransformationMethod;
        if (showing) {
            etPassword.setTransformationMethod(PasswordTransformationMethod.getInstance());
            btnEye.setImageResource(R.drawable.ic_eye);
        } else {
            etPassword.setTransformationMethod(HideReturnsTransformationMethod.getInstance());
            btnEye.setImageResource(R.drawable.ic_eye_off);
        }
        etPassword.setSelection(etPassword.getText().length());
    }

    /** 补全协议头、去掉尾部斜杠；空串表示未填写 */
    static String normalize(String u) {
        u = (u == null ? "" : u.trim());
        if (u.isEmpty()) return "";
        if (!u.startsWith("http://") && !u.startsWith("https://")) u = "http://" + u;
        while (u.endsWith("/")) u = u.substring(0, u.length() - 1);
        return u;
    }

    private void doConnect() {
        final String server = normalize(etUrl.getText().toString());
        final String password = etPassword.getText().toString();

        if (server.isEmpty()) {
            showError("请填写服务器地址");
            return;
        }
        hideError();
        setLoading(true);

        new Thread(() -> {
            ProbeResult probe = probe(server);
            if (!probe.ok) {
                finishFail(probe.error != null ? probe.error : "无法连接，请检查地址与网络");
                return;
            }
            // 地址可达：服务器启用访问密码时先登录，拿到会话 Cookie 注入 WebView
            AuthResult auth = login(server, password);
            if (auth.ok) {
                finishOk(server, password, auth.cookie);
            } else {
                finishFail(auth.error != null ? auth.error : "登录失败");
            }
        }).start();
    }

    /**
     * 访问 /health 判断地址可用（SLHub 后端提供该接口，返回 {"status":"ok"}）。
     * 注意：Vite 开发服务器（如 5173 热更新端口）没有 /health 接口，
     * 这类 SPA 会把 /health 兜底成 index.html 返回 HTTP 200 + HTML，
     * 必须认作「可达」，否则会误报「服务端返回异常（HTTP 200）」。
     */
    private ProbeResult probe(String server) {
        ProbeResult r = new ProbeResult();
        r.url = server;
        HttpURLConnection conn = null;
        try {
            conn = (HttpURLConnection) new URL(server + "/health").openConnection();
            conn.setRequestMethod("GET");
            conn.setConnectTimeout(5000);
            conn.setReadTimeout(6000);
            conn.setInstanceFollowRedirects(false);
            int code = conn.getResponseCode();
            InputStream is = (code >= 200 && code < 400) ? conn.getInputStream() : conn.getErrorStream();
            String body = readAll(is);
            if (code == 200 && body.contains("ok")) {
                // 标准 SLHub 后端：/health 返回 {"status":"ok"}
                r.ok = true;
            } else if (code == 200 && looksLikeHtml(body)) {
                // 前端 dev server / 静态托管：/health 被 SPA fallback 成 index.html，说明主机端口可达
                r.ok = true;
            } else if (code == 404) {
                // 地址能连通但不像 SLHub（无 /health）：仍允许进入，前端会给出明确报错
                r.ok = true;
            } else {
                r.error = "服务端返回异常（HTTP " + code + "）：" + server;
            }
        } catch (Exception e) {
            r.ok = false;
            r.error = "无法连接 " + server + "（" + explain(e) + "）";
        } finally {
            if (conn != null) conn.disconnect();
        }
        return r;
    }

    /** 响应体是否是一张 HTML 页面（SPA fallback 的典型特征） */
    private static boolean looksLikeHtml(String body) {
        if (body == null || body.isEmpty()) return false;
        String head = body.length() > 2000 ? body.substring(0, 2000) : body;
        String lower = head.toLowerCase();
        return lower.contains("<!doctype") || lower.contains("<html")
                || lower.contains("<div id=\"app\"") || lower.contains("<div id=app");
    }

    /** 登录结果：ok=可直接进入；needPassword=需要（或错误）访问密码 */
    private static class AuthResult {
        boolean ok;
        boolean needPassword;
        String cookie = "";
        String error;
    }

    /**
     * 检查服务器是否启用访问密码，启用则用给定密码登录并取回会话 Cookie。
     * 未启用密码时直接返回 ok（cookie 为空），保持老用户免登录体验。
     */
    private AuthResult login(String server, String password) {
        AuthResult r = new AuthResult();
        try {
            boolean enabled = false;
            String statusBody = get(server + "/api/auth/status");
            try {
                enabled = new JSONObject(statusBody).optBoolean("enabled", false);
            } catch (Exception ignore) {
                // 非 JSON（Vite dev server 的 SPA fallback / 老版本没有该接口）：按未启用处理
            }
            if (!enabled) {
                r.ok = true;
                return r;
            }
            if (password == null || password.isEmpty()) {
                r.needPassword = true;
                r.error = "服务器已启用访问密码，请填写访问密码";
                return r;
            }
            HttpURLConnection conn = (HttpURLConnection) new URL(server + "/api/auth/login").openConnection();
            try {
                conn.setRequestMethod("POST");
                conn.setDoOutput(true);
                conn.setConnectTimeout(5000);
                conn.setReadTimeout(8000);
                conn.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                byte[] payload = ("{\"password\":" + JSONObject.quote(password) + "}")
                        .getBytes(StandardCharsets.UTF_8);
                conn.getOutputStream().write(payload);
                int code = conn.getResponseCode();
                if (code == 200) {
                    r.ok = true;
                    r.cookie = extractAuthCookie(conn);
                } else if (code == 401) {
                    r.needPassword = true;
                    r.error = "访问密码错误";
                } else {
                    r.error = "登录失败（HTTP " + code + "）";
                }
            } finally {
                conn.disconnect();
            }
        } catch (Exception e) {
            r.error = "登录请求失败（" + explain(e) + "）";
        }
        return r;
    }

    /** 从响应头取出 slhub_token=xxx 这一段（HttpOnly Cookie 原生请求能读到，网页 JS 读不到） */
    private static String extractAuthCookie(HttpURLConnection conn) {
        for (java.util.Map.Entry<String, java.util.List<String>> entry : conn.getHeaderFields().entrySet()) {
            if (entry.getKey() == null || !"Set-Cookie".equalsIgnoreCase(entry.getKey())) continue;
            for (String raw : entry.getValue()) {
                if (raw == null) continue;
                String pair = raw.split(";", 2)[0].trim();
                if (pair.startsWith("slhub_token=")) return pair;
            }
        }
        return "";
    }

    /** 把会话 Cookie 写进 WebView 的 CookieManager（网页同源请求会自动带上） */
    static void applyCookie(String server, String cookie) {
        if (server == null || server.isEmpty() || cookie == null || cookie.isEmpty()) return;
        try {
            CookieManager cm = CookieManager.getInstance();
            cm.setAcceptCookie(true);
            cm.setCookie(server, cookie);
            cm.flush();
        } catch (Exception ignore) {
            // CookieManager 不可用时忽略：进入页面后仍可在登录页手动输入密码
        }
    }

    private String get(String url) throws Exception {
        HttpURLConnection conn = (HttpURLConnection) new URL(url).openConnection();
        try {
            conn.setRequestMethod("GET");
            conn.setConnectTimeout(5000);
            conn.setReadTimeout(6000);
            int code = conn.getResponseCode();
            InputStream is = (code >= 200 && code < 400) ? conn.getInputStream() : conn.getErrorStream();
            return readAll(is);
        } finally {
            conn.disconnect();
        }
    }

    private void finishOk(String server, String password, String cookie) {
        prefs.edit()
                .putString(PREF_PRIMARY, server)
                .putString(PREF_BACKUP, "")
                .putString(PREF_CURRENT, server)
                .putString(PREF_PASSWORD, password == null ? "" : password)
                .putString(PREF_AUTH_COOKIE, cookie == null ? "" : cookie)
                .apply();
        saveServer(server);
        applyCookie(server, cookie);
        runOnUiThread(() -> {
            setLoading(false);
            startActivity(new Intent(this, MainActivity.class));
            finish();
        });
    }

    private void finishFail(String err) {
        runOnUiThread(() -> {
            setLoading(false);
            showError(err);
        });
    }

    /* ==================== 已保存的服务（AmcdHub 风格） ==================== */

    private List<String> loadServers() {
        List<String> list = new ArrayList<>();
        String raw = prefs.getString(PREF_SAVED_SERVERS, "");
        if (raw != null && !raw.isEmpty()) {
            for (String s : raw.split(",")) {
                s = normalize(s.trim());
                if (!s.isEmpty() && !list.contains(s)) list.add(s);
            }
        }
        if (list.isEmpty()) {
            String server = normalize(prefs.getString(PREF_CURRENT, ""));
            if (server.isEmpty()) server = normalize(prefs.getString(PREF_PRIMARY, ""));
            if (!server.isEmpty()) list.add(server);
        }
        return list;
    }

    private void saveServer(String server) {
        server = normalize(server);
        if (server.isEmpty()) return;
        List<String> list = loadServers();
        list.remove(server);
        list.add(0, server);
        writeServers(list);
    }

    private void deleteServer(String server) {
        List<String> list = loadServers();
        list.remove(server);
        writeServers(list);
        // 删掉当前地址时同步清掉自动进入用的地址，避免下次又直接跳回已删除服务
        if (server.equals(normalize(prefs.getString(PREF_CURRENT, "")))) {
            prefs.edit().remove(PREF_CURRENT).remove(PREF_AUTH_COOKIE).apply();
        }
        renderSavedServers();
    }

    private void writeServers(List<String> list) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < list.size() && i < 8; i++) {
            if (sb.length() > 0) sb.append(',');
            sb.append(list.get(i));
        }
        prefs.edit().putString(PREF_SAVED_SERVERS, sb.toString()).apply();
    }

    private void renderSavedServers() {
        if (savedList == null || tvSavedTitle == null) return;
        savedList.removeAllViews();
        List<String> servers = loadServers();
        boolean has = !servers.isEmpty();
        tvSavedTitle.setVisibility(has ? View.VISIBLE : View.GONE);
        savedList.setVisibility(has ? View.VISIBLE : View.GONE);
        for (String s : servers) {
            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setBackgroundResource(R.drawable.bg_glass_field);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, dp(62));
            lp.topMargin = dp(8);
            row.setLayoutParams(lp);
            int pad = dp(12);
            row.setPadding(pad, 0, pad, 0);

            ImageView icon = new ImageView(this);
            icon.setImageResource(R.drawable.ic_server);
            row.addView(icon, new LinearLayout.LayoutParams(dp(24), dp(24)));

            LinearLayout texts = new LinearLayout(this);
            texts.setOrientation(LinearLayout.VERTICAL);
            LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(
                    0, LinearLayout.LayoutParams.WRAP_CONTENT, 1);
            tlp.setMargins(dp(12), 0, dp(8), 0);
            texts.setLayoutParams(tlp);

            TextView name = new TextView(this);
            name.setText(hostOf(s));
            name.setTextColor(0xFFF2F0F5);
            name.setTextSize(14);
            texts.addView(name);

            TextView url = new TextView(this);
            url.setText(s);
            url.setTextColor(0xFF9C96B2);
            url.setTextSize(11);
            url.setSingleLine(true);
            url.setEllipsize(TextUtils.TruncateAt.END);
            texts.addView(url);
            row.addView(texts);

            ImageView del = new ImageView(this);
            del.setImageResource(R.drawable.ic_close);
            del.setContentDescription("删除该地址");
            del.setPadding(dp(6), dp(6), dp(6), dp(6));
            LinearLayout.LayoutParams dlp = new LinearLayout.LayoutParams(dp(36), dp(36));
            dlp.gravity = Gravity.CENTER_VERTICAL;
            del.setLayoutParams(dlp);
            final String picked = s;
            del.setOnClickListener(v -> deleteServer(picked));
            row.addView(del);

            row.setOnClickListener(v -> {
                etUrl.setText(picked);
                hideError();
            });
            savedList.addView(row);
        }
    }

    private String hostOf(String url) {
        try {
            String host = new URL(url).getHost();
            return host.isEmpty() ? url : host;
        } catch (Exception e) {
            return url;
        }
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    /** 把连接异常翻译成能指导排查的中文，避免只给出「无法连接」 */
    private static String explain(Exception e) {
        if (e instanceof java.net.UnknownHostException) return "域名解析失败，检查地址拼写";
        if (e instanceof java.net.ConnectException) return "连接被拒绝，端口未开放或服务未启动";
        if (e instanceof java.net.SocketTimeoutException) return "连接超时，网络不通或被防火墙拦截";
        if (e instanceof javax.net.ssl.SSLException) return "HTTPS 证书校验失败";
        if (e instanceof java.nio.channels.UnresolvedAddressException) return "地址无法解析";
        String m = e.getMessage();
        return m == null || m.isEmpty() ? e.getClass().getSimpleName() : m;
    }

    private String readAll(InputStream is) throws Exception {
        if (is == null) return "";
        byte[] buf = new byte[4096];
        StringBuilder sb = new StringBuilder();
        int n;
        while ((n = is.read(buf)) > 0) {
            sb.append(new String(buf, 0, n, StandardCharsets.UTF_8));
        }
        is.close();
        return sb.toString();
    }

    private void setLoading(boolean loading) {
        progress.setVisibility(loading ? View.VISIBLE : View.GONE);
        btnConnect.setEnabled(!loading);
        btnConnect.setText(loading ? "连接中…" : "连  接");
    }

    private void showError(String msg) {
        tvError.setText(msg);
        tvError.setVisibility(View.VISIBLE);
    }

    private void hideError() {
        tvError.setVisibility(View.GONE);
    }
}
