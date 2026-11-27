package com.example.slhub;

import android.annotation.SuppressLint;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.Rect;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.Message;
import android.provider.MediaStore;
import android.util.Log;
import android.view.GestureDetector;
import android.view.PixelCopy;
import android.view.MotionEvent;
import android.view.View;
import android.webkit.CookieManager;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import androidx.activity.OnBackPressedCallback;
import androidx.appcompat.app.AppCompatActivity;
import androidx.core.content.FileProvider;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowInsetsCompat;
import androidx.swiperefreshlayout.widget.SwipeRefreshLayout;

import java.io.File;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

/**
 * 主界面：全屏 WebView 承载 SLHub 前端（Vue SPA，history 模式）。
 *  - 服务器地址来自 ConnectActivity（主地址 / 备用地址），加载失败按候选地址回退；
 *  - 返回键：能后退就后退（SPA 真实 history），已到入口页时弹原生菜单
 *    （服务器设置 / 重新加载 / 退出应用），避免边缘手势误退出；
 *  - 左右滑动：右滑后退、左滑前进（走 WebView 历史栈，对应 Vue Router history）；
 *  - 系统栏：沉浸式（透明），页面渐变延伸到状态栏/手势条后面；
 *    内容避让用注入网页的 --sat / --sab，图标明暗按页面实际颜色自动切换；
 *  - 拍照上传：WebView 文件选择器附带系统相机（听写记录拍照是核心流程）。
 */
public class MainActivity extends AppCompatActivity {

    private static final String FILE_PROVIDER_AUTHORITY = "com.example.slhub.fileprovider";
    private static final int REQ_FILE_CHOOSER = 1001;
    /** 导出文件：系统「保存到」选择框（ACTION_CREATE_DOCUMENT） */
    private static final int REQ_SAVE_DOC = 1002;
    /** 页面加载超时：超时未加载完成即判定该地址不通，切换下一个候选地址 */
    private static final long LOAD_TIMEOUT_MS = 8000;

    private WebView webView;
    private ProgressBar progressBar;
    private SwipeRefreshLayout swipeRefresh;
    private View errorView;
    private TextView tvErrorDetail;
    private View rootView;
    /** 系统栏当前颜色（-1 表示还没设置过），避免重复设置造成闪烁 */
    private int barStatusColor = -1;
    private int barNavColor = -1;
    /** 系统栏真实高度（像素）：注入网页 CSS 变量 --sat / --sab 用 */
    private int sysStatusBarHeight = 0;
    private int sysNavBarHeight = 0;

    /** 屏幕取色刷新间隔：两次采样一致才生效，故响应约 1s */
    private static final long BAR_SAMPLE_INTERVAL = 500;
    private final Handler barsHandler = new Handler(Looper.getMainLooper());
    private Runnable barsRunnable;
    private boolean pixelBarsActive = false;
    // 哨兵用 0（透明）：采样到的像素都是不透明色，ARGB 为 0 才表示「还没有值」
    private int candTop = 0, candBottom = 0;
    private int stableTop = 0, stableBottom = 0;
    private int hitsTop = 0, hitsBottom = 0;

    private SharedPreferences prefs;
    private ValueCallback<Uri[]> filePathCallback;
    private Uri pendingCameraUri;
    /** 待写入的导出文件（等用户在系统选择框里选好保存位置后写入） */
    private String pendingSaveName;
    private String pendingSaveContent;

    private final List<String> candidates = new ArrayList<>();
    private int currentIndex = 0;
    private String currentLoaded = "";
    private boolean pageFinished = false;
    private boolean mainFrameError = false;
    private boolean connTrouble = false;
    private long lastNetRetryAt = 0;
    private ConnectivityManager.NetworkCallback networkCallback;

    /** 首页按返回键的计时：第一次只提示，2 秒内再按才打开原生菜单 */
    private long lastRootBackAt = 0;

    private final Handler loadWatchdog = new Handler(Looper.getMainLooper());
    private Runnable watchdogRunnable;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        // 沉浸式：网页内容延伸到透明状态栏 / 导航栏后面。
        // 实现见 SystemBars.applyImmersive：仅用 WindowCompat.setDecorFitsSystemWindows(window, false)，
        // 不要再手动 setSystemUiVisibility(LAYOUT_*)（旧标志与它在 API 30+ 上冲突）。
        // 安全区高度由原生注入 --sat / --sab 给前端避让。
        SystemBars.applyImmersive(this);

        prefs = SecurePrefs.get(this);

        rootView = findViewById(R.id.root);
        webView = findViewById(R.id.webview);
        progressBar = findViewById(R.id.progress);
        swipeRefresh = findViewById(R.id.swipeRefresh);
        errorView = findViewById(R.id.errorView);
        tvErrorDetail = findViewById(R.id.tvErrorDetail);
        Button btnRetry = findViewById(R.id.btnRetry);
        Button btnBackToConnect = findViewById(R.id.btnBackToConnect);

        // 系统栏高度：优先读系统资源（不依赖 inset 派发时机、与 ROM 无关），取不到按密度兜底，
        // 绝不为 0——LAYOUT_FULLSCREEN 下部分 ROM 的 statusBars()/navigationBars() inset 会返回 0，
        // 不兜底的话 --sat/--sab 会被冲成 0，页面直接被状态栏/手势条压住。
        float density = getResources().getDisplayMetrics().density;
        sysStatusBarHeight = getSystemBarDimension("status_bar_height");
        if (sysStatusBarHeight <= 0) sysStatusBarHeight = Math.round(24f * density);
        sysNavBarHeight = getSystemBarDimension("navigation_bar_height");
        if (sysNavBarHeight <= 0) sysNavBarHeight = Math.round(16f * density);
        injectSafeArea();

        installInsetsListener();

        // 下拉刷新默认关闭：SLHub 页面内有长列表/弹窗，容易误触导致整页重载
        swipeRefresh.setOnRefreshListener(() -> {
            if (pageFinished) {
                webView.reload();
            } else {
                loadServer();
            }
        });
        swipeRefresh.setEnabled(false);

        btnRetry.setOnClickListener(v -> {
            hideErrorView();
            loadServer();
        });
        btnBackToConnect.setOnClickListener(v -> {
            mainFrameError = false;
            startActivity(new Intent(this, ConnectActivity.class)
                    .putExtra("force_settings", true));
            finish();
        });

        registerNetworkWatcher();
        setupSwipeNavigation();

        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setDatabaseEnabled(true);
        // 安全加固：禁用 file 协议（content:// 上传不受影响）
        ws.setAllowFileAccess(false);
        ws.setAllowFileAccessFromFileURLs(false);
        ws.setAllowUniversalAccessFromFileURLs(false);
        // 听写朗读靠页面脚本自动播放 <audio>，必须关闭「需要用户手势」限制
        ws.setMediaPlaybackRequiresUserGesture(false);
        ws.setSupportMultipleWindows(true);
        ws.setJavaScriptCanOpenWindowsAutomatically(true);
        ws.setLoadWithOverviewMode(true);
        ws.setUseWideViewPort(true);
        ws.setSupportZoom(false);
        ws.setBuiltInZoomControls(false);
        ws.setTextZoom(100); // 忽略系统字体缩放，保持版式
        ws.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        // 前端使用 vite hash 资源名 + Service Worker，正常缓存即可
        ws.setCacheMode(WebSettings.LOAD_DEFAULT);
        webView.setBackgroundColor(getResources().getColor(R.color.slhub_page_bg));
        CookieManager.getInstance().setAcceptCookie(true);
        // 页面与接口同源，第三方 Cookie 无用途：关闭以缩小可跨站携带的凭据面
        CookieManager.getInstance().setAcceptThirdPartyCookies(webView, false);
        webView.addJavascriptInterface(new JsBridge(), "SLHubAndroid");

        webView.setWebViewClient(new WebViewClient() {
            // 只允许停留在应用自身站点；外部链接交给系统浏览器，避免主页面被带离
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                String url = request.getUrl().toString();
                if (!isAppUrl(url)) {
                    openInBrowser(url);
                    return true;
                }
                return false;
            }

            @Override
            @SuppressWarnings("deprecation")
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                if (!isAppUrl(url)) {
                    openInBrowser(url);
                    return true;
                }
                return false;
            }

            @Override
            public void onPageStarted(WebView view, String url, Bitmap favicon) {
                progressBar.setVisibility(View.VISIBLE);
                mainFrameError = false;
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                progressBar.setVisibility(View.GONE);
                swipeRefresh.setRefreshing(false);
                // 顶层 HTTP 错误已显示错误页，不再视作连通
                if (mainFrameError) return;
                if (url != null && isAppUrl(url)) {
                    pageFinished = true;
                    connTrouble = false;
                    loadWatchdog.removeCallbacks(watchdogRunnable);
                    // 记住本次真正连通的地址，下次启动优先使用（内外网切换时避免再探测）
                    if (!currentLoaded.equals(prefs.getString(ConnectActivity.PREF_CURRENT, ""))) {
                        prefs.edit().putString(ConnectActivity.PREF_CURRENT, currentLoaded).apply();
                    }
                    injectPageBootstrap();
                    injectSafeArea();
                    resetBarSamples();
                    hideErrorView();
                }
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    handleMainFrameError(error.getErrorCode());
                }
            }

            @Override
            public void onReceivedHttpError(WebView view, WebResourceRequest request,
                                            WebResourceResponse errorResponse) {
                if (request.isForMainFrame() && errorResponse != null
                        && errorResponse.getStatusCode() >= 500) {
                    mainFrameError = true;
                    loadWatchdog.removeCallbacks(watchdogRunnable);
                    showErrorView("服务端异常（HTTP " + errorResponse.getStatusCode() + "）");
                }
            }

            @Override
            @SuppressWarnings("deprecation")
            public void onReceivedError(WebView view, int errorCode, String description, String failingUrl) {
                handleMainFrameError(errorCode);
            }
        });

        webView.setWebChromeClient(new WebChromeClient() {
            // target=_blank / window.open：交系统浏览器打开，不污染主 WebView
            @Override
            public boolean onCreateWindow(WebView view, boolean isDialog, boolean isUserGesture, Message resultMsg) {
                WebView.WebViewTransport transport = (WebView.WebViewTransport) resultMsg.obj;
                WebView popup = new WebView(view.getContext());
                popup.setWebViewClient(new WebViewClient() {
                    @Override
                    public boolean shouldOverrideUrlLoading(WebView wv, String url) {
                        openInBrowser(url);
                        return true;
                    }

                    @Override
                    @SuppressWarnings("deprecation")
                    public boolean shouldOverrideUrlLoading(WebView wv, WebResourceRequest request) {
                        openInBrowser(request.getUrl().toString());
                        return true;
                    }
                });
                transport.setWebView(popup);
                resultMsg.sendToTarget();
                return true;
            }

            // 拍照 / 相册上传（听写记录、词库导入图片）
            @Override
            public boolean onShowFileChooser(WebView wv, ValueCallback<Uri[]> cb,
                                             FileChooserParams params) {
                if (filePathCallback != null) {
                    filePathCallback.onReceiveValue(null);
                }
                filePathCallback = cb;
                pendingCameraUri = null;

                try {
                    Intent contentIntent = params.createIntent();
                    boolean imageOnly = acceptsImage(params);
                    // 词库导入选的是 .txt，标题不能再写「图片」
                    Intent chooser = Intent.createChooser(contentIntent,
                            imageOnly ? "选择图片或拍照" : "选择文件");
                    if (imageOnly) {
                        Uri cameraUri = createCameraUri();
                        if (cameraUri != null) {
                            Intent capture = new Intent(MediaStore.ACTION_IMAGE_CAPTURE);
                            capture.putExtra(MediaStore.EXTRA_OUTPUT, cameraUri);
                            capture.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                                    | Intent.FLAG_GRANT_READ_URI_PERMISSION);
                            chooser.putExtra(Intent.EXTRA_INITIAL_INTENTS, new Intent[]{capture});
                            pendingCameraUri = cameraUri;
                        }
                    }
                    startActivityForResult(chooser, REQ_FILE_CHOOSER);
                    return true;
                } catch (ActivityNotFoundException | SecurityException e) {
                    filePathCallback = null;
                    pendingCameraUri = null;
                    toast("未找到可用的文件选择器");
                    return false;
                }
            }
        });

        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                if (filePathCallback != null) return; // 正在选文件
                if (errorView.getVisibility() == View.VISIBLE) {
                    showRootMenu();
                    return;
                }
                if (!pageFinished) {
                    toast("页面加载中…");
                    return;
                }
                // 先让网页自己处理：有弹窗就关弹窗（等价于按 ESC），没有再走历史后退
                webView.evaluateJavascript(
                        "(function(){try{return !!(window.__slhubBack&&window.__slhubBack());}"
                                + "catch(e){return false;}})()",
                        value -> {
                            if ("true".equals(value)) return;
                            if (webView.canGoBack()) {
                                webView.goBack();
                                return;
                            }
                            // 已经在首页：不再一按就弹菜单，只提示；2 秒内再按一次才打开原生菜单
                            long now = android.os.SystemClock.elapsedRealtime();
                            if (now - lastRootBackAt < 2000) {
                                lastRootBackAt = 0;
                                showRootMenu();
                            } else {
                                lastRootBackAt = now;
                                toast("已经在首页了");
                            }
                        });
            }
        });

        // 息屏/切后台被系统回收后恢复：保留原页面，不重新探测地址
        if (savedInstanceState != null) {
            webView.restoreState(savedInstanceState);
            pageFinished = true;
        } else {
            loadServer();
        }
    }

    /** 入口页返回：原生菜单，避免「误退出」同时提供修改服务器地址的入口 */
    private void showRootMenu() {
        final String[] items = {"服务器设置", "重新加载页面", "退出应用"};
        new AlertDialog.Builder(this)
                .setTitle("SLHub")
                .setItems(items, (dialog, which) -> {
                    if (which == 0) {
                        startActivity(new Intent(MainActivity.this, ConnectActivity.class)
                                .putExtra("force_settings", true));
                        finish();
                    } else if (which == 1) {
                        hideErrorView();
                        loadServer();
                    } else {
                        finish();
                    }
                })
                .setNegativeButton("取消", null)
                .show();
    }

    // ---------------- 服务器地址与连通性 ----------------

    private void loadServer() {
        progressBar.setVisibility(View.VISIBLE);
        String current = ConnectActivity.normalize(prefs.getString(ConnectActivity.PREF_CURRENT, ""));
        String primary = ConnectActivity.normalize(prefs.getString(ConnectActivity.PREF_PRIMARY, ""));
        String backup = ConnectActivity.normalize(prefs.getString(ConnectActivity.PREF_BACKUP, ""));

        candidates.clear();
        addCandidate(current);
        addCandidate(primary);
        addCandidate(backup);

        if (candidates.isEmpty()) {
            startActivity(new Intent(this, ConnectActivity.class).putExtra("force_settings", true));
            finish();
            return;
        }
        currentIndex = 0;
        loadCandidate();
    }

    private void addCandidate(String url) {
        if (url == null || url.isEmpty()) return;
        if (!candidates.contains(url)) candidates.add(url);
    }

    private void loadCandidate() {
        if (candidates.isEmpty() || currentIndex >= candidates.size()) {
            onAllFailed();
            return;
        }
        String url = candidates.get(currentIndex);
        currentLoaded = url;
        // 注入访问密码的会话 Cookie（连接时登录成功后保存），重启后免去再次输密码
        ConnectActivity.applyCookie(url, prefs.getString(ConnectActivity.PREF_AUTH_COOKIE, ""));
        armWatchdog(url);
        webView.loadUrl(url);
    }

    private void armWatchdog(String url) {
        loadWatchdog.removeCallbacks(watchdogRunnable);
        pageFinished = false;
        final String target = url;
        watchdogRunnable = () -> {
            if (!pageFinished && target.equals(currentLoaded)) {
                tryNext();
            }
        };
        loadWatchdog.postDelayed(watchdogRunnable, LOAD_TIMEOUT_MS);
    }

    private void tryNext() {
        loadWatchdog.removeCallbacks(watchdogRunnable);
        connTrouble = true;
        if (currentIndex + 1 < candidates.size()) {
            currentIndex++;
            toast("连接失败，正在切换地址…");
            loadCandidate();
        } else {
            onAllFailed();
        }
    }

    private void onAllFailed() {
        loadWatchdog.removeCallbacks(watchdogRunnable);
        pageFinished = false;
        connTrouble = true;
        showErrorView("已尝试：" + android.text.TextUtils.join("、", candidates)
                + "\n请检查服务端是否启动、手机与服务器是否在同一网络");
    }

    private void showErrorView(String msg) {
        pageFinished = false;
        progressBar.setVisibility(View.GONE);
        swipeRefresh.setRefreshing(false);
        tvErrorDetail.setText(msg);
        swipeRefresh.setVisibility(View.GONE);
        // WebView 被隐藏后不再覆盖根布局：把底部条带用的采样底色重置回默认，
        // 避免错误页边缘残留上一个页面的颜色
        if (rootView != null) {
            rootView.setBackgroundColor(getResources().getColor(R.color.slhub_page_bg));
        }
        errorView.setVisibility(View.VISIBLE);
    }

    private void hideErrorView() {
        errorView.setVisibility(View.GONE);
        swipeRefresh.setVisibility(View.VISIBLE);
    }

    private void handleMainFrameError(int code) {
        boolean connError = code == WebViewClient.ERROR_CONNECT
                || code == WebViewClient.ERROR_TIMEOUT
                || code == WebViewClient.ERROR_HOST_LOOKUP
                || code == WebViewClient.ERROR_UNKNOWN;
        if (!connError || pageFinished) return;
        tryNext();
    }

    // 网络切换（Wi-Fi ↔ 流量）后自动重试
    private void registerNetworkWatcher() {
        ConnectivityManager cm = (ConnectivityManager) getSystemService(CONNECTIVITY_SERVICE);
        if (cm == null) return;
        NetworkRequest req = new NetworkRequest.Builder()
                .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                .build();
        networkCallback = new ConnectivityManager.NetworkCallback() {
            @Override
            public void onAvailable(Network network) {
                runOnUiThread(() -> {
                    if (!connTrouble || pageFinished) return;
                    long now = android.os.SystemClock.elapsedRealtime();
                    if (now - lastNetRetryAt < 2000) return;
                    lastNetRetryAt = now;
                    toast("网络已切换，正在重新连接…");
                    currentIndex = 0;
                    loadCandidate();
                });
            }
        };
        try {
            cm.registerNetworkCallback(req, networkCallback);
        } catch (Exception e) {
            networkCallback = null; // 部分机型受限，静默降级为手动重试
        }
    }

    // ---------------- 左右滑动：右滑后退 / 左滑前进 ----------------

    /**
     * 全屏范围内快速横向滑动即切换历史页面（与浏览器手势一致）：右滑 → 后退，左滑 → 前进。
     * 不消费触摸事件（返回 false），WebView 的滚动/点击/长按完全不受影响；
     * 「是关弹窗还是退页面」交给网页脚本 __slhubSwipe 判定（与返回键同一套逻辑）。
     */
    private void setupSwipeNavigation() {
        final GestureDetector detector = new GestureDetector(this,
                new GestureDetector.SimpleOnGestureListener() {
                    private static final int SWIPE_MIN_DISTANCE = 150;   // 水平位移阈值(px)
                    private static final int SWIPE_MAX_OFF_PATH = 120;   // 垂直偏移上限，防斜滑误判
                    private static final int SWIPE_MIN_VELOCITY = 500;   // 速度阈值(px/s)

                    @Override
                    public boolean onFling(MotionEvent e1, MotionEvent e2, float vx, float vy) {
                        if (e1 == null || e2 == null) return false;
                        if (!pageFinished || filePathCallback != null) return false;
                        float dx = e2.getX() - e1.getX();
                        float dy = e2.getY() - e1.getY();
                        if (Math.abs(dx) < SWIPE_MIN_DISTANCE) return false;
                        if (Math.abs(dy) > SWIPE_MAX_OFF_PATH) return false;
                        if (Math.abs(dy) > Math.abs(dx)) return false;
                        if (Math.abs(vx) < SWIPE_MIN_VELOCITY) return false;
                        final boolean back = dx > 0; // 右滑=后退，左滑=前进
                        navigateBySwipe(e1.getX(), e1.getY(), back);
                        return false; // 不消费，WebView 继续正常处理
                    }
                });
        webView.setOnTouchListener((v, ev) -> {
            detector.onTouchEvent(ev);
            return false;
        });
    }

    /**
     * 把滑动意图交给网页判定：
     *  - 'handled'：网页已经关掉弹窗，原生什么都不做；
     *  - 'block'  ：手势落在横向滚动容器 / 弹窗上，交给页面自己处理；
     *  - 'nav'    ：按历史栈前进或后退。
     */
    private void navigateBySwipe(float viewX, float viewY, boolean back) {
        float density = getResources().getDisplayMetrics().density;
        int cssX = Math.max(0, Math.round(viewX / density));
        int cssY = Math.max(0, Math.round(viewY / density));
        webView.evaluateJavascript(
                "(function(){try{return (window.__slhubSwipe&&window.__slhubSwipe("
                        + cssX + "," + cssY + "," + back + "))||'nav';}catch(e){return 'nav';}})()",
                value -> {
                    if (value != null && (value.contains("handled") || value.contains("block"))) return;
                    if (back) {
                        if (webView.canGoBack()) {
                            webView.goBack();
                        } else {
                            toast("已经在首页了");
                        }
                    } else {
                        if (webView.canGoForward()) {
                            webView.goForward();
                        } else {
                            toast("已经是最新页面");
                        }
                    }
                });
    }

    // ---------------- 系统栏：图标明暗跟随页面颜色（栏本身透明，颜色由页面决定） ----------------

    /** 页面加载完成时注入一次：弹窗判定/关闭、滑动判定、系统栏颜色上报（低版本兜底） */
    private void injectPageBootstrap() {
        webView.evaluateJavascript(JS_BOOTSTRAP, null);
    }

    // ---------------- 安全区：把 insets 注入成网页的 --sat / --sab ----------------

    /**
     * 监听状态栏 / 手势条 / 输入法 insets：
     *  - 状态栏 + 手势条高度只在拿到非零值时覆盖（系统资源兜底值不被冲回 0）；
     *  - 输入法用「压缩 WebView 高度」处理（等价 adjustResize）：edge-to-edge 下窗口不再自动
     *    为键盘让位，不这么做键盘会盖住输入框。
     */
    private void installInsetsListener() {
        ViewCompat.setOnApplyWindowInsetsListener(swipeRefresh, (v, insets) -> {
            Insets bars = insets.getInsets(
                    WindowInsetsCompat.Type.statusBars() | WindowInsetsCompat.Type.navigationBars());
            Insets cutout = insets.getInsets(WindowInsetsCompat.Type.displayCutout());
            boolean changed = false;
            int top = Math.max(bars.top, cutout.top);
            if (top > 0 && top != sysStatusBarHeight) {
                sysStatusBarHeight = top;
                changed = true;
            }
            if (bars.bottom > 0 && bars.bottom != sysNavBarHeight) {
                sysNavBarHeight = bars.bottom;
                changed = true;
            }
            if (changed) injectSafeArea();

            Insets ime = insets.getInsets(WindowInsetsCompat.Type.ime());
            int imePad = insets.isVisible(WindowInsetsCompat.Type.ime()) ? ime.bottom : 0;
            if (rootView.getPaddingBottom() != imePad) {
                rootView.setPadding(0, 0, 0, imePad);
            }
            return insets;
        });
        ViewCompat.requestApplyInsets(swipeRefresh);
    }

    /** 从系统资源读系统栏尺寸（dimen），失败返回 0 */
    private int getSystemBarDimension(String name) {
        int resId = android.content.res.Resources.getSystem().getIdentifier(name, "dimen", "android");
        if (resId > 0) {
            int px = android.content.res.Resources.getSystem().getDimensionPixelSize(resId);
            if (px > 0) return px;
        }
        return 0;
    }

    /**
     * 把系统栏真实高度注入网页：--sat=状态栏高度，--sab=导航栏/手势条高度。
     * 注意 insets 是物理像素、CSS px 是逻辑像素，必须除以 density 换算，否则留白放大数倍。
     * 页面每次加载 documentElement 都是新的，onPageFinished 需重注入。
     */
    private void injectSafeArea() {
        if (webView == null) return;
        float density = getResources().getDisplayMetrics().density;
        int sat = Math.round(sysStatusBarHeight / density);
        int sab = Math.round(sysNavBarHeight / density);
        final String js = "(function(){var d=document.documentElement;if(!d)return;"
                + "d.style.setProperty('--sat','" + sat + "px');"
                + "d.style.setProperty('--sab','" + sab + "px');})()";
        Log.d("SLHub", "inject safe area: --sat=" + sat + "px --sab=" + sab + "px");
        webView.post(() -> {
            if (webView != null) webView.evaluateJavascript(js, null);
        });
    }

    /**
     * 采样页面最上/最下一行像素的平均色，用来决定系统栏图标明暗：
     * 首页渐变、听写播放弹窗（每换一个词换一次配色）、各种弹窗都能对上，不依赖页面 CSS 变量。
     * 需要 API 26+（PixelCopy）；低版本由网页上报的 CSS 颜色兜底。
     */
    private void startBarSampling() {
        if (barsRunnable != null) return;
        barsRunnable = () -> {
            sampleBarsOnce();
            barsHandler.postDelayed(barsRunnable, BAR_SAMPLE_INTERVAL);
        };
        barsHandler.postDelayed(barsRunnable, 350);
    }

    private void stopBarSampling() {
        if (barsRunnable != null) {
            barsHandler.removeCallbacks(barsRunnable);
            barsRunnable = null;
        }
    }

    private void sampleBarsOnce() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return;
        // 采样用 WebView 本身（而不是根布局）：拿的是页面最底一行的真实颜色；
        // 若采根布局，会把 WebView 下方露出的底色带一起采进去，颜色越采越灰（反馈回路）
        View v = webView != null ? webView : rootView;
        if (v == null || v.getWidth() <= 0 || v.getHeight() <= 4) return;
        int[] loc = new int[2];
        v.getLocationInWindow(loc);
        int w = v.getWidth();
        int topY = loc[1] + 2;
        int bottomY = loc[1] + v.getHeight() - 6;
        if (bottomY <= topY) return;
        // 取 4 行做平均，避免单行像素里的描边/抗锯齿影响
        requestStrip(new Rect(0, topY, w, topY + 4), true);
        requestStrip(new Rect(0, bottomY, w, bottomY + 4), false);
    }

    private void requestStrip(Rect rect, boolean top) {
        if (rect.width() <= 0 || rect.height() <= 0) return;
        // PixelCopy 要求目标 Bitmap 与源区域尺寸一致（不会自动缩放），必须按行宽建图
        final Bitmap bmp = Bitmap.createBitmap(rect.width(), rect.height(), Bitmap.Config.ARGB_8888);
        try {
            PixelCopy.request(getWindow(), rect, bmp, result -> {
                if (result != PixelCopy.SUCCESS) return;
                onStripSampled(averageColor(bmp), top);
            }, barsHandler);
        } catch (Exception ignored) {
            // 个别机型不支持，自动退化为网页上报的颜色
        }
    }

    /** 整行取平均（隔点采样，够快也够准） */
    private static int averageColor(Bitmap bmp) {
        long r = 0, g = 0, b = 0;
        int count = 0;
        int step = Math.max(1, bmp.getWidth() / 32);
        for (int y = 0; y < bmp.getHeight(); y++) {
            for (int x = 0; x < bmp.getWidth(); x += step) {
                int c = bmp.getPixel(x, y);
                r += Color.red(c);
                g += Color.green(c);
                b += Color.blue(c);
                count++;
            }
        }
        if (count == 0) return 0;
        return Color.rgb((int) (r / count), (int) (g / count), (int) (b / count));
    }

    /** 连续两次采样一致才生效：滚动/动画过程中不跟着跳色 */
    private void onStripSampled(int color, boolean top) {
        pixelBarsActive = true;
        if (top) {
            if (colorClose(color, candTop)) {
                hitsTop++;
            } else {
                candTop = color;
                hitsTop = 0;
            }
            if (hitsTop >= 1) stableTop = candTop;
        } else {
            if (colorClose(color, candBottom)) {
                hitsBottom++;
            } else {
                candBottom = color;
                hitsBottom = 0;
            }
            if (hitsBottom >= 1) stableBottom = candBottom;
        }
        if (stableTop == 0 || stableBottom == 0) return;
        if (!colorClose(stableTop, barStatusColor) || !colorClose(stableBottom, barNavColor)) {
            applyBarsColor(stableTop, stableBottom);
        }
    }

    private static boolean colorClose(int a, int b) {
        if (a == 0 || b == 0) return false;
        // 容差 12：容忍渐变/动画的细微变化，又不至于跟着滚动内容乱跳
        return Math.abs(Color.red(a) - Color.red(b)) <= 12
                && Math.abs(Color.green(a) - Color.green(b)) <= 12
                && Math.abs(Color.blue(a) - Color.blue(b)) <= 12;
    }

    private void resetBarSamples() {
        candTop = 0;
        candBottom = 0;
        stableTop = 0;
        stableBottom = 0;
        hitsTop = 0;
        hitsBottom = 0;
    }

    /**
     * 沉浸式下系统栏是透明的，这里不再设置栏颜色（涂色会在渐变上留下硬边），
     * 只按页面实际颜色切换图标明暗：浅色渐变用深色图标，深色主题用浅色图标。
     */
    private void applyBarsColor(int topColor, int bottomColor) {
        int top = (topColor | 0xFF000000);
        int bottom = (bottomColor | 0xFF000000);
        barStatusColor = top;
        barNavColor = bottom;
        SystemBars.setLightIcons(this, SystemBars.isLightColor(top), SystemBars.isLightColor(bottom));
        // 兜底上色：即使某台 ROM 不吃 edge-to-edge、WebView 没能铺到手势条后面，
        // 根布局露出的那条底色也直接涂成页面最底行的颜色——与页面渐变完全连续，
        // 不再出现突兀的灰带（WebView 铺满时此背景被盖住，无任何副作用）。
        if (rootView != null) {
            rootView.setBackgroundColor(bottom);
        }
    }

    /** 解析网页传来的 CSS 颜色（#rgb / #rrggbb / rgb() / rgba()） */
    private static int parseCssColor(String value) {
        if (value == null) return 0;
        String v = value.trim();
        if (v.isEmpty()) return 0;
        if (v.startsWith("#")) {
            try {
                return Color.parseColor(v);
            } catch (Exception e) {
                return 0;
            }
        }
        if (v.startsWith("rgb")) {
            int l = v.indexOf('(');
            int r = v.indexOf(')');
            if (l >= 0 && r > l) {
                String[] parts = v.substring(l + 1, r).split(",");
                if (parts.length >= 3) {
                    try {
                        int red = Math.round(Float.parseFloat(parts[0].trim()));
                        int green = Math.round(Float.parseFloat(parts[1].trim()));
                        int blue = Math.round(Float.parseFloat(parts[2].trim()));
                        return Color.rgb(clamp255(red), clamp255(green), clamp255(blue));
                    } catch (Exception e) {
                        return 0;
                    }
                }
            }
        }
        return 0;
    }

    private static int clamp255(int v) {
        return Math.max(0, Math.min(255, v));
    }

    /**
     * 注入到网页的脚本（幂等）：
     *  - 定义 __slhubBack：关闭最上层弹窗（先按 ESC，再点关闭按钮），没弹窗返回 false；
     *  - 定义 __slhubSwipe：判断滑动该由页面处理还是走历史前进后退；
     *  - 上报系统栏颜色：读页面主色变量（--bg / --bg-a / --bg-b）→ SLHubAndroid.setBarsColor，
     *    路由切换、页面主题（听写换词变色）、弹窗开合时自动重推。
     */
    private static final String JS_BOOTSTRAP =
            "(function(){"
                    + "if(window.__slhubInited)return;window.__slhubInited=true;"
                    + "function vis(e){if(!e)return false;var r=e.getBoundingClientRect();"
                    + "if(r.width<=0||r.height<=0)return false;var s=getComputedStyle(e);"
                    + "return s.visibility!=='hidden'&&s.display!=='none';}"
                    + "function overlays(){var l=[].slice.call(document.querySelectorAll("
                    + "'.el-overlay,.el-drawer,.el-image-viewer__wrapper'));return l.filter(vis);}"
                    + "window.__slhubBack=function(){try{"
                    + "if(!overlays().length)return false;"
                    + "document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',code:'Escape',"
                    + "keyCode:27,which:27,bubbles:true}));"
                    + "setTimeout(function(){var left=overlays();if(!left.length)return;"
                    + "var b=[].slice.call(document.querySelectorAll('.el-message-box__headerbtn,"
                    + ".el-dialog__headerbtn,.el-dialog__close,.el-drawer__close-btn,"
                    + ".el-image-viewer__close'));"
                    + "for(var i=b.length-1;i>=0;i--){if(vis(b[i])){b[i].click();return;}}},140);"
                    + "return true;}catch(e){return false;}};"
                    + "function inScrollX(x,y){try{var el=document.elementFromPoint(x,y);"
                    + "while(el&&el!==document.body&&el!==document.documentElement){"
                    + "var s=getComputedStyle(el);"
                    + "if((s.overflowX==='auto'||s.overflowX==='scroll')&&el.scrollWidth>el.clientWidth+4)"
                    + "return true;el=el.parentElement;}}catch(e){}return false;}"
                    + "window.__slhubSwipe=function(x,y,back){try{"
                    + "if(inScrollX(x,y))return 'block';"
                    + "if(overlays().length){if(back)return window.__slhubBack()?'handled':'block';return 'block';}"
                    + "return 'nav';}catch(e){return 'nav';}};"
                    // ---- 系统栏颜色：跟随页面主色 ----
                    + "function passVar(name,fb){try{var v=getComputedStyle(document.documentElement)"
                    + ".getPropertyValue(name);return (v&&v.trim())?v.trim():fb;}catch(e){return fb;}}"
                    + "function visGradient(el){try{if(!el)return false;var r=el.getBoundingClientRect();"
                    + "if(r.width<=0||r.height<=0)return false;var g=getComputedStyle(el).backgroundImage;"
                    + "return !!g&&g!=='none'&&g.indexOf('gradient')>=0;}catch(e){return false;}}"
                    + "function barColors(){try{"
                    + "var bg=passVar('--bg','#f5f7fb');"
                    + "var a=passVar('--bg-a',''),b=passVar('--bg-b','');"
                    + "var gradient=visGradient(document.getElementById('app'))"
                    + "||visGradient(document.body)||visGradient(document.querySelector('.layout'));"
                    + "if(!gradient){var dlg=document.querySelector("
                    + "'.dictation-dialog,.word-table-dialog,.word-order-dialog,.wt-add-dialog,.add-word-dialog');"
                    + "gradient=visGradient(dlg);}"
                    + "return {top:(gradient&&a)?a:bg,bottom:(gradient&&(b||a))?(b||a):bg};}"
                    + "catch(e){return {top:'#f5f7fb',bottom:'#f5f7fb'};}}"
                    + "function pushBars(){try{if(!window.SLHubAndroid||!window.SLHubAndroid.setBarsColor)return;"
                    + "var c=barColors();window.SLHubAndroid.setBarsColor(c.top,c.bottom);}catch(e){}}"
                    + "var barTimer=0;"
                    + "function scheduleBars(){clearTimeout(barTimer);barTimer=setTimeout(pushBars,160);}"
                    + "if(!window.__slhubBarsHooked){window.__slhubBarsHooked=true;try{"
                    + "var _push=history.pushState,_rep=history.replaceState;"
                    + "history.pushState=function(){var r=_push.apply(this,arguments);scheduleBars();return r;};"
                    + "history.replaceState=function(){var r=_rep.apply(this,arguments);scheduleBars();return r;};"
                    + "window.addEventListener('popstate',scheduleBars);"
                    + "document.addEventListener('visibilitychange',function(){"
                    + "if(!document.hidden)scheduleBars();});"
                    // 听写换词改的是 html 上的 --bg-a/b/c；弹窗开合是 body 子节点变化
                    + "new MutationObserver(scheduleBars).observe(document.documentElement,"
                    + "{attributes:true,attributeFilter:['style','class']});"
                    + "new MutationObserver(scheduleBars).observe(document.body,{childList:true,subtree:true});"
                    + "setInterval(scheduleBars,1500);}catch(e){}}"
                    + "scheduleBars();})();";

    // ---------------- 上传：相册 + 拍照 ----------------

    private boolean acceptsImage(WebChromeClient.FileChooserParams params) {
        String[] types = params.getAcceptTypes();
        if (types == null || types.length == 0) return true; // 未限制类型时也提供拍照入口
        for (String t : types) {
            if (t == null) continue;
            String lower = t.toLowerCase();
            if (lower.contains("image") || lower.contains(".jpg") || lower.contains(".png")
                    || lower.contains(".jpeg") || lower.contains(".webp")) {
                return true;
            }
        }
        return false;
    }

    private Uri createCameraUri() {
        try {
            File dir = new File(getCacheDir(), "captures");
            if (!dir.exists() && !dir.mkdirs()) return null;
            File file = new File(dir, "capture_" + System.currentTimeMillis() + ".jpg");
            return FileProvider.getUriForFile(this, FILE_PROVIDER_AUTHORITY, file);
        } catch (Exception e) {
            return null;
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_SAVE_DOC) {
            handleSaveDocumentResult(resultCode, data);
            return;
        }
        if (requestCode != REQ_FILE_CHOOSER) return;
        if (filePathCallback == null) return;

        Uri[] results = null;
        if (resultCode == RESULT_OK) {
            if (data != null && data.getClipData() != null) {
                ClipData clip = data.getClipData();
                results = new Uri[clip.getItemCount()];
                for (int i = 0; i < clip.getItemCount(); i++) {
                    results[i] = clip.getItemAt(i).getUri();
                }
            } else if (data != null && data.getData() != null) {
                results = new Uri[]{data.getData()};
            } else if (pendingCameraUri != null) {
                // 拍照返回：相机把图写到 EXTRA_OUTPUT，回调里 data.getData() 为 null
                results = new Uri[]{pendingCameraUri};
            } else if (data != null && data.getExtras() != null
                    && data.getExtras().get("data") instanceof Bitmap) {
                // 少数相机直接回传缩略图：没有可用文件，视为取消
                results = null;
            }
        }
        filePathCallback.onReceiveValue(results);
        filePathCallback = null;
        pendingCameraUri = null;
    }

    // ---------------- 导出文件：系统「保存到」选择框 ----------------

    /**
     * 弹出系统的保存位置选择框（ACTION_CREATE_DOCUMENT）。
     * WebView 不支持 blob: 下载（网页里 a[download] 点了没反应），所以导出统一走这里。
     */
    private void startSaveDocument(String filename, String content) {
        String name = (filename == null || filename.trim().isEmpty()) ? "SLHub.txt" : filename.trim();
        pendingSaveName = name;
        pendingSaveContent = content == null ? "" : content;
        try {
            Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
            intent.addCategory(Intent.CATEGORY_OPENABLE);
            intent.setType("text/plain");
            intent.putExtra(Intent.EXTRA_TITLE, name);
            startActivityForResult(intent, REQ_SAVE_DOC);
        } catch (Exception e) {
            pendingSaveName = null;
            pendingSaveContent = null;
            toast("当前系统没有可用的保存位置选择器");
        }
    }

    /** 用户选好保存位置后写入内容（UTF-8，txt 纯文本） */
    private void handleSaveDocumentResult(int resultCode, Intent data) {
        String name = pendingSaveName;
        String content = pendingSaveContent;
        pendingSaveName = null;
        pendingSaveContent = null;

        if (resultCode != RESULT_OK || data == null || data.getData() == null) {
            toast("已取消保存");
            return;
        }
        Uri uri = data.getData();
        OutputStream os = null;
        try {
            try {
                // "wt" 会截断已有文件；个别文档提供方不支持该模式，退回默认模式
                os = getContentResolver().openOutputStream(uri, "wt");
            } catch (Exception ignored) {
                os = getContentResolver().openOutputStream(uri);
            }
            if (os == null) throw new IllegalStateException("无法写入文件");
            os.write((content == null ? "" : content).getBytes(StandardCharsets.UTF_8));
            os.flush();
            toast("已保存：" + name);
        } catch (Exception e) {
            Log.w("SLHub", "导出保存失败: " + e.getMessage());
            toast("保存失败：" + e.getMessage());
        } finally {
            if (os != null) {
                try {
                    os.close();
                } catch (Exception ignored) {
                }
            }
        }
    }

    // ---------------- 站点判定 / 外部打开 ----------------

    private boolean isAppUrl(String url) {
        if (url == null || url.isEmpty()) return false;
        Uri u = Uri.parse(url);
        String scheme = u.getScheme();
        // 无 scheme 的 URL 不放行：scheme 语义不明的链接一律交给系统浏览器处理
        if (scheme == null) return false;
        scheme = scheme.toLowerCase();
        if (scheme.equals("about") || scheme.equals("data") || scheme.equals("blob")
                || scheme.equals("javascript")) {
            return true;
        }
        if (!scheme.equals("http") && !scheme.equals("https")) return false;
        String host = u.getHost();
        if (host == null || host.isEmpty()) return true;
        for (String c : candidates) {
            String ch = Uri.parse(c).getHost();
            if (ch != null && ch.equalsIgnoreCase(host)) return true;
        }
        String curHost = Uri.parse(currentLoaded).getHost();
        return curHost != null && curHost.equalsIgnoreCase(host);
    }

    private void openInBrowser(String url) {
        if (url == null || url.isEmpty()) return;
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
        } catch (Exception ignored) {
            toast("无可用应用打开该链接");
        }
    }

    private void toast(String msg) {
        Toast.makeText(this, msg, Toast.LENGTH_SHORT).show();
    }

    /** JS 桥：前端可调用 SLHubAndroid.openServerSettings() 打开原生连接设置 */
    private class JsBridge {
        /**
         * 桥方法安全闸：仅当当前页面属于应用自身站点（candidates 内 host）时才允许调用，
         * 防止 WebView 内被跳转到的第三方页面滥用桥能力（导出/登出/清 Cookie 等）。
         */
        private boolean allowed() {
            try {
                String url = webView != null ? webView.getUrl() : null;
                return url != null && isAppUrl(url)
                        && !"about".equalsIgnoreCase(Uri.parse(url).getScheme());
            } catch (Exception e) {
                return false;
            }
        }

        /**
         * 屏幕常亮：播放听写/学习音频时由网页开启，停止播放或退出播放界面时关闭。
         * 网页里的 navigator.wakeLock 在非 https 的 WebView 中不可用（不是安全上下文），
         * 所以这里用原生 FLAG_KEEP_SCREEN_ON 兜底，保证播放期间手机不自动息屏。
         */
        @android.webkit.JavascriptInterface
        public void setKeepScreenOn(final boolean on) {
            runOnUiThread(() -> {
                if (webView != null) webView.setKeepScreenOn(on);
            });
        }

        @android.webkit.JavascriptInterface
        public void openServerSettings() {
            runOnUiThread(() -> {
                if (!allowed()) return;
                startActivity(new Intent(MainActivity.this, ConnectActivity.class)
                        .putExtra("force_settings", true));
                finish();
            });
        }

        /**
         * 退出登录：清掉本机保存的会话 Cookie（prefs + CookieManager），
         * 直接回到连接设置页（地址与访问密码同屏），不显示网页的登录引导页。
         */
        @android.webkit.JavascriptInterface
        public void logout() {
            runOnUiThread(() -> {
                if (!allowed()) return;
                try {
                    prefs.edit().remove(ConnectActivity.PREF_AUTH_COOKIE).apply();
                    CookieManager.getInstance().removeAllCookies(null);
                    CookieManager.getInstance().flush();
                } catch (Exception ignore) {
                    // Cookie 清理失败不影响跳转，进连接页重新登录即可
                }
                startActivity(new Intent(MainActivity.this, ConnectActivity.class)
                        .putExtra("force_settings", true));
                finish();
            });
        }

        /**
         * 导出文本文件（词库 txt）：WebView 不支持 blob: 下载，
         * 由原生弹「保存到」选择框，用户自己选目录；返回 true 表示已接管。
         */
        @android.webkit.JavascriptInterface
        public boolean saveTextFile(String filename, String content) {
            if (!allowed()) return false;
            final String name = filename;
            final String text = content;
            runOnUiThread(() -> startSaveDocument(name, text));
            return true;
        }

        @android.webkit.JavascriptInterface
        public String appInfo() {
            PackageManager pm = getPackageManager();
            try {
                return pm.getPackageInfo(getPackageName(), 0).versionName;
            } catch (Exception e) {
                return "";
            }
        }

        /**
         * 网页上报页面主色：状态栏 / 底部导航条分别跟随（CSS 颜色字符串）。
         * 只作为兜底——屏幕取色可用时以实际像素为准，避免两套颜色互相覆盖造成闪动。
         */
        @android.webkit.JavascriptInterface
        public void setBarsColor(String topColor, String bottomColor) {
            final int top = parseCssColor(topColor);
            final int bottom = parseCssColor(bottomColor);
            runOnUiThread(() -> {
                if (pixelBarsActive) return;
                if (top != 0) {
                    applyBarsColor(top, bottom != 0 ? bottom : top);
                }
            });
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        stopBarSampling();
        webView.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        webView.onResume();
        resetBarSamples();
        startBarSampling();
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        webView.saveState(outState);
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        stopBarSampling();
        barsHandler.removeCallbacksAndMessages(null);
        loadWatchdog.removeCallbacks(watchdogRunnable);
        if (networkCallback != null) {
            ConnectivityManager cm = (ConnectivityManager) getSystemService(CONNECTIVITY_SERVICE);
            if (cm != null) cm.unregisterNetworkCallback(networkCallback);
            networkCallback = null;
        }
        // WebView 释放：移除 JS 桥并销毁，避免持有 Activity 引用泄漏
        if (webView != null) {
            try {
                webView.removeJavascriptInterface("SLHubAndroid");
                webView.loadUrl("about:blank");
                webView.destroy();
            } catch (Exception ignored) {
            }
            webView = null;
        }
        pendingSaveName = null;
        pendingSaveContent = null;
    }
}
