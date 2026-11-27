package com.example.slhub;

import android.app.Activity;
import android.graphics.Color;
import android.os.Build;
import android.view.Window;
import android.view.WindowManager;

import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsControllerCompat;

/**
 * 系统栏（状态栏 / 底部导航条）外观。
 * 主界面走沉浸式：系统栏透明，页面背景（渐变）铺满到栏后面，避让交给网页的 --sat / --sab；
 * 连接设置页仍用不透明纯色，表单背景与栏颜色一致。
 */
public final class SystemBars {

    /** 非沉浸页面（连接设置）的默认底色 */
    private static final int DEFAULT_COLOR = 0xFFF5F7FB;

    /** 非沉浸页面：不透明纯色系统栏 + 深色图标 */
    public static void applyBase(Activity activity) {
        Window window = activity.getWindow();
        window.setStatusBarColor(DEFAULT_COLOR);
        window.setNavigationBarColor(DEFAULT_COLOR);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            // 关掉系统在纯色栏上叠加的对比遮罩，颜色才和页面一致
            window.setStatusBarContrastEnforced(false);
            window.setNavigationBarContrastEnforced(false);
        }
        setLightIcons(activity, true, true);
    }

    /**
     * 启动/连接页：AmcdHub 风格深色沉浸。
     * 状态栏/导航栏透明，页面渐变铺到栏后面，图标用白色（深色底）。
     */
    public static void applyLogin(Activity activity) {
        Window window = activity.getWindow();
        window.addFlags(WindowManager.LayoutParams.FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS);
        WindowCompat.setDecorFitsSystemWindows(window, false);
        window.setStatusBarColor(Color.TRANSPARENT);
        window.setNavigationBarColor(Color.TRANSPARENT);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            window.setStatusBarContrastEnforced(false);
            window.setNavigationBarContrastEnforced(false);
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            WindowManager.LayoutParams lp = window.getAttributes();
            lp.layoutInDisplayCutoutMode =
                    WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
            window.setAttributes(lp);
        }
        // 深色渐变底 -> 白色状态栏/导航栏图标
        setLightIcons(activity, false, false);
    }

    /**
     * 沉浸式：系统栏透明，窗口铺满整屏（含刘海区），页面背景可直接延伸到栏后面。
     * 需要配合 WindowCompat.setDecorFitsSystemWindows(window, false) 使用；
     * 内容避让由网页读取 --sat / --sab 完成。
     */
    public static void applyImmersive(Activity activity) {
        Window window = activity.getWindow();
        window.addFlags(WindowManager.LayoutParams.FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS);
        // 只用现代 API 让 decor 不给系统栏让位（WebView 才能铺满整屏，含手势条区域）。
        // 注意：不要再手动 setSystemUiVisibility(LAYOUT_*) —— API 30+ 上旧标志会和
        // setDecorFitsSystemWindows(false) 互相打架，部分 ROM（ColorOS 等）上 WebView
        // 仍被截掉导航栏高度，底部露出一条底色带。WindowCompat 内部已按版本兼容：
        // API<30 会自动补设旧标志，API 30+ 走真正的 window.setDecorFitsSystemWindows。
        WindowCompat.setDecorFitsSystemWindows(window, false);
        window.setStatusBarColor(Color.TRANSPARENT);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O_MR1) {
            window.setNavigationBarColor(Color.TRANSPARENT);
        } else {
            // API 27 以下无法设置深色导航栏图标，透明底会变成「白图标压在浅色渐变上」看不见
            window.setNavigationBarColor(DEFAULT_COLOR);
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            // 关掉系统给透明栏叠的半透明遮罩（会变成一条灰带，破坏渐变连贯）
            window.setStatusBarContrastEnforced(false);
            window.setNavigationBarContrastEnforced(false);
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            // 允许背景画到刘海/挖孔区域，避免竖屏顶部出现一条被裁掉的白边
            WindowManager.LayoutParams lp = window.getAttributes();
            lp.layoutInDisplayCutoutMode =
                    WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
            window.setAttributes(lp);
        }
        // 页面渐变均为浅色，默认用深色图标
        setLightIcons(activity, true, true);
    }

    public static void setLightIcons(Activity activity, boolean lightStatus, boolean lightNav) {
        Window window = activity.getWindow();
        WindowInsetsControllerCompat c = WindowCompat.getInsetsController(window, window.getDecorView());
        c.setAppearanceLightStatusBars(lightStatus);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O_MR1) {
            c.setAppearanceLightNavigationBars(lightNav);
        }
    }

    /** 颜色是否偏亮（偏亮用深色图标） */
    public static boolean isLightColor(int color) {
        double luminance = (0.299 * Color.red(color) + 0.587 * Color.green(color) + 0.114 * Color.blue(color)) / 255.0;
        return luminance > 0.62;
    }
}
