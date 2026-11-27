package com.example.slhub;

import android.content.Context;
import android.content.SharedPreferences;

import androidx.security.crypto.EncryptedSharedPreferences;
import androidx.security.crypto.MasterKey;

import java.util.Map;

/**
 * 加密 SharedPreferences：服务器地址等配置以 AES256 加密存储，防 root 设备直接读取。
 * 旧的明文 prefs 首次访问时自动一次性迁移到加密文件。
 */
public final class SecurePrefs {
    private static boolean migrated = false;

    private SecurePrefs() {
    }

    public static SharedPreferences get(Context ctx) {
        Context app = ctx.getApplicationContext();
        SharedPreferences enc;
        try {
            MasterKey mk = new MasterKey.Builder(app)
                    .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
                    .build();
            enc = EncryptedSharedPreferences.create(
                    app, "app_prefs_secure", mk,
                    EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
                    EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM);
        } catch (Exception e) {
            // 极端情况（KeyStore 损坏等）退回明文 prefs，保证应用可用性；
            // 但先清掉明文里的敏感项（访问密码 / 会话 Cookie），避免凭据长期明文落盘，
            // 只保留服务器地址（重新登录一次即可恢复会话）。
            SharedPreferences plain = app.getSharedPreferences("app_prefs", Context.MODE_PRIVATE);
            try {
                plain.edit()
                        .remove("auth_password")
                        .remove("auth_cookie")
                        .apply();
            } catch (Exception ignored) {
            }
            return plain;
        }
        migrateLegacy(app, enc);
        return enc;
    }

    // 把旧明文 app_prefs 里的数据迁移到加密文件（仅一次）
    private static synchronized void migrateLegacy(Context app, SharedPreferences enc) {
        if (migrated) return;
        migrated = true;
        try {
            SharedPreferences old = app.getSharedPreferences("app_prefs", Context.MODE_PRIVATE);
            Map<String, ?> all = old.getAll();
            if (all.isEmpty()) return;
            SharedPreferences.Editor e = enc.edit();
            for (Map.Entry<String, ?> en : all.entrySet()) {
                Object v = en.getValue();
                if (v instanceof String) e.putString(en.getKey(), (String) v);
                else if (v instanceof Boolean) e.putBoolean(en.getKey(), (Boolean) v);
                else if (v instanceof Integer) e.putInt(en.getKey(), (Integer) v);
                else if (v instanceof Long) e.putLong(en.getKey(), (Long) v);
                else if (v instanceof Float) e.putFloat(en.getKey(), (Float) v);
            }
            e.apply();
            old.edit().clear().apply();
        } catch (Exception ignored) {
            // 迁移失败不影响使用，最多要求重新填写地址
        }
    }
}
