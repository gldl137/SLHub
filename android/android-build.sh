#!/bin/sh
# SLHub Android 壳构建脚本（在 mingchen/android-build-box 容器内执行）
# 用法：把源码目录挂到 /project，然后：
#   docker run --rm -v <源码目录>:/project -w /project \
#     -v slhub-gradle-home:/root/.gradle mingchen/android-build-box sh android-build.sh
# 若项目缺少 gradlew，脚本会自动从国内镜像下载 Gradle 并生成 wrapper（bootstrap）
set -e

cd "$(dirname "$0")"

# 避免 Windows 版 local.properties 的 sdk.dir 干扰容器内 SDK 定位
if [ -n "$ANDROID_HOME" ] && [ -f local.properties ] && grep -q 'sdk.dir=[A-Za-z]:/' local.properties; then
  mv local.properties local.properties.bak
  echo "NOTE: moved Windows-style local.properties aside; using ANDROID_HOME=$ANDROID_HOME"
fi

echo "=== SLHub Android build ==="
echo "Project dir: $(pwd)"

# 签名文件缺失时按 build.gradle 中约定的 alias/密码自动生成（首次构建或克隆后未同步密钥）
if [ ! -f slhub.keystore ]; then
  echo "slhub.keystore not found -> generating ..."
  keytool -genkeypair -keystore slhub.keystore -alias slhub -keyalg RSA -keysize 2048 \
    -validity 10950 -storepass slhub2026 -keypass slhub2026 \
    -dname "CN=SLHub, OU=SLHub, O=SLHub, C=CN" -noprompt
fi
if [ ! -f debug.keystore ]; then
  echo "debug.keystore not found -> generating ..."
  keytool -genkeypair -keystore debug.keystore -alias androiddebugkey -keyalg RSA -keysize 2048 \
    -validity 10950 -storepass android -keypass android \
    -dname "CN=Android Debug, O=Android, C=US" -noprompt
fi

# 需要的 Gradle 版本（AGP 8.5.2 → Gradle 8.6~8.9）
GRADLE_VER=8.9
MIRROR="https://mirrors.cloud.tencent.com/gradle"

# 项目缺 gradlew 时：自动下载 Gradle 发行版并生成 wrapper（一次性 bootstrap）
if [ ! -f gradlew ]; then
  echo "gradlew not found -> bootstrapping Gradle wrapper (v$GRADLE_VER) ..."
  TMP_ZIP="/tmp/gradle-${GRADLE_VER}-bin.zip"
  TMP_DIR="/tmp/gradle-boot"

  if command -v curl >/dev/null 2>&1; then
    curl -fsSL -o "$TMP_ZIP" "$MIRROR/gradle-${GRADLE_VER}-bin.zip"
  elif command -v wget >/dev/null 2>&1; then
    wget -qO "$TMP_ZIP" "$MIRROR/gradle-${GRADLE_VER}-bin.zip"
  else
    echo "ERROR: neither curl nor wget found in container" >&2
    exit 1
  fi

  rm -rf "$TMP_DIR" && mkdir -p "$TMP_DIR"
  if command -v unzip >/dev/null 2>&1; then
    unzip -q "$TMP_ZIP" -d "$TMP_DIR"
  elif command -v busybox >/dev/null 2>&1; then
    busybox unzip -q "$TMP_ZIP" -d "$TMP_DIR"
  else
    echo "ERROR: no unzip available in container" >&2
    exit 1
  fi

  sh "$TMP_DIR/gradle-${GRADLE_VER}/bin/gradle" wrapper --gradle-version "$GRADLE_VER" --no-daemon
  sed -i 's#services.gradle.org/distributions#mirrors.cloud.tencent.com/gradle#g' gradle/wrapper/gradle-wrapper.properties
  rm -rf "$TMP_ZIP" "$TMP_DIR"
  echo "Gradle wrapper generated."
fi

# 修复 Windows SMB 可能带来的 CRLF 换行，并赋予执行权限
command -v dos2unix >/dev/null 2>&1 && dos2unix gradlew 2>/dev/null || true
chmod +x gradlew

W_VER=$(grep distributionUrl gradle/wrapper/gradle-wrapper.properties 2>/dev/null | sed -n 's/.*gradle-\([0-9][0-9.]*\)-\(bin\|all\).*/\1/p')
W_MAJOR=$(echo "$W_VER" | cut -d. -f1)
echo "Detected Gradle wrapper version: ${W_VER:-unknown}"
if [ "$W_MAJOR" != "8" ]; then
  echo "WARN: Gradle major is not 8 (AGP 8.5.2 needs 8.6~8.9). Regenerating wrapper ..."
  ./gradlew wrapper --gradle-version "$GRADLE_VER" --no-daemon
fi

# 清理上次的增量产物再编译：
# 项目目录常挂在 SMB / unraid shfs 上，文件时间戳与 Gradle 增量状态容易不同步，
# 表现为 mergeReleaseResources 抛 NullPointerException（Cannot invoke File.getName()
# because getParentFile() is null）。本项目很小，直接全量构建最稳。
rm -rf app/build build

# 编译 Release 包（正式签名 slhub.keystore，防调试附加）
./gradlew assembleRelease --no-daemon

# 读取版本号（gradle.properties）拼接 APK 路径
APP_VER=$(grep '^VERSION_NAME=' gradle.properties 2>/dev/null | head -1 | cut -d= -f2 | tr -d '\r ')
APK="$(pwd)/app/build/outputs/apk/release/SLHub-${APP_VER:-1.0.1}.apk"
if [ -f "$APK" ]; then
  echo "=== BUILD SUCCESS ==="
  echo "APK: $APK"
else
  echo "=== BUILD FAILED: APK not generated, check the errors above ==="
  exit 1
fi
