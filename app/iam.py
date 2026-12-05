"""S2-IAM 接入点：身份 / 角色 / 数据范围。"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

import jwt
from fastapi import HTTPException, Request

from app.config import Settings


@dataclass(frozen=True, slots=True)
class Caller:
    """一次请求的身份上下文。user_id 为 None 表示未登录访客。"""

    user_id: uuid.UUID | None = None
    org_id: uuid.UUID | None = None
    site_id: uuid.UUID | None = None

    @property
    def is_authenticated(self) -> bool:
        return self.user_id is not None


ANONYMOUS = Caller()


def _parse_uuid(value: object, field: str) -> uuid.UUID | None:
    if value is None:
        return None
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="令牌中的 " + field + " 不是合法 UUID") from exc


def verify_iam_token(token: str, settings: Settings) -> Caller:
    """接口桩：按 S2-IAM 约定的 HS256 令牌解析。

    正式环境把本函数替换成 S2-IAM 的 introspect 调用即可：返回同样的 Caller，
    其余业务代码不需要改动。对接点见 README 的对接点一节。
    """
    try:
        claims = jwt.decode(
            token,
            settings.iam_stub_secret,
            algorithms=["HS256"],
            options={"require": ["exp", "sub"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status_code=401, detail="身份令牌已过期") from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="身份令牌校验失败") from exc

    issuer = claims.get("iss")
    if issuer is not None and issuer != settings.iam_stub_issuer:
        raise HTTPException(status_code=401, detail="身份令牌签发方不匹配")

    user_id = _parse_uuid(claims.get("sub"), "sub")
    if user_id is None:
        raise HTTPException(status_code=401, detail="身份令牌缺少 sub")

    return Caller(
        user_id=user_id,
        org_id=_parse_uuid(claims.get("org_id"), "org_id"),
        site_id=_parse_uuid(claims.get("site_id"), "site_id"),
    )


def resolve_caller(request: Request, settings: Settings) -> Caller:
    """从 Authorization: Bearer 解析身份；无令牌返回匿名调用者。"""
    header = request.headers.get("authorization")
    if not header:
        return ANONYMOUS
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="Authorization 头格式应为 Bearer 加令牌")
    return verify_iam_token(token.strip(), settings)


def issue_stub_token(
    settings: Settings,
    user_id: uuid.UUID | str,
    org_id: uuid.UUID | str | None = None,
    site_id: uuid.UUID | str | None = None,
    ttl_seconds: int = 3600,
) -> str:
    """仅供测试与本地联调签发的 S2-IAM 接口桩令牌。"""
    now = int(datetime.now(tz=timezone.utc).timestamp())
    claims = {
        "sub": str(user_id),
        "iss": settings.iam_stub_issuer,
        "iat": now,
        "exp": now + ttl_seconds,
    }
    if org_id is not None:
        claims["org_id"] = str(org_id)
    if site_id is not None:
        claims["site_id"] = str(site_id)
    return jwt.encode(claims, settings.iam_stub_secret, algorithm="HS256")