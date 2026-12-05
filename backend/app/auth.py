import hmac
import time
from collections import defaultdict

from fastapi import Depends, HTTPException, Request, Response
from itsdangerous import BadSignature, URLSafeTimedSerializer

from .config import Settings, get_settings

COOKIE = "boligjagt_session"
MAX_AGE = 30 * 24 * 3600
_fails: dict[str, list[float]] = defaultdict(list)


def _serializer(settings: Settings) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.secret, salt="boligjagt-session")


def check_password(candidate: str, settings: Settings) -> bool:
    if not settings.app_password:
        return False
    return hmac.compare_digest(candidate.encode(), settings.app_password.encode())


def check_login_throttle(ip: str) -> None:
    now = time.time()
    _fails[ip] = [t for t in _fails[ip] if now - t < 900]
    if len(_fails[ip]) >= 10:
        raise HTTPException(429, "For mange forkerte forsøg. Prøv igen om lidt.")


def record_fail(ip: str) -> None:
    _fails[ip].append(time.time())


def set_session(response: Response, request: Request, settings: Settings) -> None:
    token = _serializer(settings).dumps({"ok": True})
    secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie(
        COOKIE, token, max_age=MAX_AGE, httponly=True, samesite="lax", secure=secure, path="/"
    )


def require_auth(request: Request, settings: Settings = Depends(get_settings)) -> None:
    if not settings.app_password:
        return  # åben app: ingen APP_PASSWORD sat
    token = request.cookies.get(COOKIE)
    if not token or not settings.secret:
        raise HTTPException(401, "Du skal logge ind.")
    try:
        _serializer(settings).loads(token, max_age=MAX_AGE)
    except BadSignature:
        raise HTTPException(401, "Din session er udløbet. Log ind igen.") from None
