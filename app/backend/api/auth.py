"""访问密码（单用户口令）。

设计目标：局域网自建场景的「进门密码」，不是多用户账号体系。
  - 未设置密码时全部放行，保持原有免登录体验（不会把用户锁在外面）；
  - 设置密码后，除 /api/auth/* 与 /health、静态页面外，所有 API 都需要登录；
  - 登录态用 HttpOnly Cookie 保存（前端 JS 读不到，降低 XSS 风险），
    令牌由「应用级密钥 + 密码哈希」派生：修改密码后旧令牌自动失效；
  - 密码只存 sha256(盐 + 密码)，不落明文。

相关设置项（存 data/settings.json）：auth_password / auth_salt / auth_secret。
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from collections import defaultdict

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

import database

router = APIRouter(tags=["认证"])

COOKIE_NAME = "slhub_token"
COOKIE_MAX_AGE = 30 * 24 * 3600  # 30 天

# 令牌有效期：令牌里编入 30 天一个「周期号」，同时接受上一个周期（保证平滑续期），
# 即令牌最长有效 30~60 天；改密码 / 退出登录（吊销版本号+1）都会立刻失效。
_TOKEN_PERIOD = 30 * 24 * 3600

# 登录限流：同一来源 IP 在窗口期内失败超过阈值后，直接拒绝一段时间，
# 防止局域网内对默认密码 admin 的无限暴力破解（内存字典即可，重启清零）
_LOGIN_WINDOW = 600.0   # 统计窗口 10 分钟
_LOGIN_MAX_FAILS = 5    # 窗口内允许的失败次数
_LOGIN_FAILS: dict[str, list[float]] = defaultdict(list)

_KEY_PASSWORD = "auth_password"
_KEY_SALT = "auth_salt"
_KEY_SECRET = "auth_secret"
# 是否已做过「首次启动初始化」标记：用户主动关闭密码后不会再被重置回默认密码
_KEY_INITIALIZED = "auth_initialized"
# 「访问密码默认启用」一次性迁移标记（老部署关闭过密码的会在这里被恢复一次）
_KEY_DEFAULT_ENFORCED = "auth_default_enforced"
# 令牌吊销版本号：退出登录时 +1，使所有已发令牌立刻失效
_KEY_TOKEN_EPOCH = "auth_token_epoch"

# 首次启动的默认访问密码（用户登录后可在「设置 → 访问密码」修改）
DEFAULT_PASSWORD = "admin"


# --------------------------------------------------------------------------- #
# 内部工具
# --------------------------------------------------------------------------- #
def _stored_password() -> str:
    return (database.get_setting(_KEY_PASSWORD) or "").strip()


def _salt() -> str:
    salt = (database.get_setting(_KEY_SALT) or "").strip()
    if not salt:
        salt = secrets.token_hex(16)
        database.set_setting(_KEY_SALT, salt)
    return salt


def _app_secret() -> str:
    secret = (database.get_setting(_KEY_SECRET) or "").strip()
    if not secret:
        secret = secrets.token_hex(32)
        database.set_setting(_KEY_SECRET, secret)
    return secret


def _hash_password(password: str, salt: str | None = None) -> str:
    return hashlib.sha256(((salt or _salt()) + password).encode("utf-8")).hexdigest()


def is_enabled() -> bool:
    """是否已设置访问密码（未设置时免登录）。"""
    return bool(_stored_password())


def ensure_default_password() -> bool:
    """首次启动初始化访问密码（默认 admin），返回是否本次新启用。

    只在「从未初始化过」时写入：用户在设置里关闭密码后（auth_initialized 仍为 "1"），
    重启不会再被强行恢复成默认密码。
    """
    if (database.get_setting(_KEY_INITIALIZED) or "").strip():
        return False
    enabled = False
    if not _stored_password():
        database.set_setting(_KEY_PASSWORD, _hash_password(DEFAULT_PASSWORD, _salt()))
        enabled = True
    database.set_setting(_KEY_INITIALIZED, "1")
    return enabled


def enforce_default_password_once() -> bool:
    """访问密码默认启用：老版本可能关闭过密码（auth_password 为空），

    这里一次性恢复为默认密码 admin；标记保证只执行一次，
    之后用户只能修改密码（不支持关闭），不会被重启反复覆盖。
    """
    if (database.get_setting(_KEY_DEFAULT_ENFORCED) or "").strip():
        return False
    enabled = False
    if not _stored_password():
        database.set_setting(_KEY_PASSWORD, _hash_password(DEFAULT_PASSWORD, _salt()))
        enabled = True
    database.set_setting(_KEY_DEFAULT_ENFORCED, "1")
    return enabled


def verify_password(password: str) -> bool:
    stored = _stored_password()
    if not stored:
        return True  # 未设置密码：视为通过
    return hmac.compare_digest(_hash_password(password or ""), stored)


def _token_epoch() -> int:
    """当前令牌吊销版本号（退出登录 +1，所有已发令牌立刻失效）。"""
    try:
        return int((database.get_setting(_KEY_TOKEN_EPOCH) or "0").strip() or "0")
    except ValueError:
        return 0


def current_token() -> str:
    """当前有效令牌：应用密钥 + 密码哈希 + 吊销版本号 + 30 天周期号派生。

    改密码（哈希变）、退出登录（epoch+1）都会让旧令牌失效；
    周期号随时间推进，令牌不再永久有效。
    """
    stored = _stored_password()
    if not stored:
        return ""
    period = int(time.time()) // _TOKEN_PERIOD
    msg = f"{stored}:{_token_epoch()}:{period}"
    return hmac.new(_app_secret().encode("utf-8"), msg.encode("utf-8"), hashlib.sha256).hexdigest()


def _token_matches(token: str) -> bool:
    """校验令牌：接受当前周期与上一个周期（跨周期边界时不掉线）。"""
    stored = _stored_password()
    if not stored:
        return False
    epoch = _token_epoch()
    now_period = int(time.time()) // _TOKEN_PERIOD
    for period in (now_period, now_period - 1):
        msg = f"{stored}:{epoch}:{period}"
        expect = hmac.new(_app_secret().encode("utf-8"), msg.encode("utf-8"), hashlib.sha256).hexdigest()
        if hmac.compare_digest(str(token), expect):
            return True
    return False


def is_authed(request: Request) -> bool:
    if not is_enabled():
        return True
    token = request.cookies.get(COOKIE_NAME) or request.headers.get("X-Auth-Token", "")
    if not token:
        return False
    return _token_matches(token)


# --------------------------------------------------------------------------- #
# 接口
# --------------------------------------------------------------------------- #
@router.get("/auth/status")
async def auth_status(request: Request):
    """返回是否启用访问密码、当前请求是否已登录、以及登录锁定剩余秒数。

    retry_after > 0 表示该来源 IP 因失败次数过多被暂时锁定，
    前端登录页据此显示倒计时并禁用登录按钮。
    """
    return {
        "status": "ok",
        "enabled": is_enabled(),
        "authed": is_authed(request),
        "retry_after": _login_retry_after(_client_ip(request)),
    }


class LoginRequest(BaseModel):
    password: str = ""


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _login_retry_after(ip: str) -> int:
    """同一 IP 窗口期内失败过多后，还需等待的秒数（0 表示可尝试）。"""
    now = time.time()
    fails = [t for t in _LOGIN_FAILS.get(ip, []) if now - t < _LOGIN_WINDOW]
    # 没有失败记录就清掉 key，避免 status 接口被反复调用时堆积空列表
    if fails:
        _LOGIN_FAILS[ip] = fails
    else:
        _LOGIN_FAILS.pop(ip, None)
    if len(fails) < _LOGIN_MAX_FAILS:
        return 0
    return max(1, int(_LOGIN_WINDOW - (now - fails[0])))


@router.post("/auth/login")
async def auth_login(req: LoginRequest, request: Request, response: Response):
    """用访问密码换取登录 Cookie。未设置密码时直接返回成功。

    同一 IP 短时间内失败超过阈值会暂时拒绝（防暴力破解）。
    """
    if not is_enabled():
        return {"status": "ok", "enabled": False}
    ip = _client_ip(request)
    retry_after = _login_retry_after(ip)
    if retry_after > 0:
        # detail 用对象：除了给人看的中文提示，再带 retry_after 秒数，
        # 前端登录页据此在卡片上显示「x 分 y 秒后可重试」倒计时
        raise HTTPException(
            status_code=429,
            detail={
                "message": f"密码错误次数过多，请 {retry_after // 60 + 1} 分钟后再试",
                "retry_after": retry_after,
            },
        )
    if not verify_password(req.password):
        _LOGIN_FAILS.setdefault(ip, []).append(time.time())
        raise HTTPException(status_code=401, detail="密码错误")
    # 登录成功：清空该 IP 的失败记录
    _LOGIN_FAILS.pop(ip, None)
    response.set_cookie(
        key=COOKIE_NAME,
        value=current_token(),
        max_age=COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return {"status": "ok", "enabled": True}


@router.post("/auth/logout")
async def auth_logout(request: Request, response: Response):
    """退出登录（清除 Cookie，并吊销所有已发令牌）。"""
    response.delete_cookie(COOKIE_NAME, path="/")
    if is_enabled():
        # 吊销版本号 +1：所有设备上的旧令牌立刻失效（单用户家庭场景可接受）
        database.set_setting(_KEY_TOKEN_EPOCH, str(_token_epoch() + 1))
    return {"status": "ok"}


class ChangePasswordRequest(BaseModel):
    # old_password 仅为兼容旧前端保留，已不再校验
    old_password: str = ""
    new_password: str = ""


@router.post("/auth/password")
async def auth_change_password(req: ChangePasswordRequest, request: Request, response: Response):
    """设置 / 修改访问密码（不支持关闭，新密码不能为空）。

    修改密码不需要再次输入当前密码，只要求是「已登录」状态
    （未启用密码时等同于放行，方便首次设置）。
    """
    if not is_authed(request):
        raise HTTPException(status_code=401, detail="请先登录后再修改密码")
    new_password = (req.new_password or "").strip()
    # 访问密码不支持关闭：只能修改（忘记密码时删 settings.json 中 auth_ 开头的键重置）
    if not new_password:
        raise HTTPException(status_code=400, detail="新密码不能为空")
    if len(new_password) < 4:
        raise HTTPException(status_code=400, detail="新密码至少 4 位")
    database.set_setting(_KEY_PASSWORD, _hash_password(new_password, _salt()))
    # 改密码后旧令牌失效，这里直接下发新令牌，避免用户被立刻踢下线
    response.set_cookie(
        key=COOKIE_NAME,
        value=current_token(),
        max_age=COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
        path="/",
    )
    # 标记「已初始化」，避免重启被默认密码覆盖
    database.set_setting(_KEY_INITIALIZED, "1")
    return {"status": "ok", "enabled": True}
