import re
import secrets
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    verify_password, get_password_hash, create_access_token, decode_access_token, revoke_token, hash_api_key,
)
from app.core.rate_limit import limiter
from app.models.user import User
import logging
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["Authentication"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")
optional_oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


class UserRegisterSchema(BaseModel):
    email: str
    password: str
    full_name: Optional[str] = None
    preferred_currency: str = "USD"

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, v: str) -> str:
        v = v.strip().lower()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", v):
            raise ValueError("Invalid email format")
        return v

    @field_validator("password")
    @classmethod
    def validate_password_length(cls, v: str) -> str:
        if not v or len(v) < 8:
            raise ValueError("Password must be at least 8 characters long")
        return v


class UserResponseSchema(BaseModel):
    id: int
    email: str
    full_name: Optional[str] = None
    is_active: bool = True
    is_admin: bool = False
    preferred_currency: str = "USD"


class UserLoginJSONSchema(BaseModel):
    email: str
    password: str


class TokenSchema(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponseSchema


# Identity used for unauthenticated local "guest" sessions (development convenience only).
GUEST_USER_EMAIL = "admin@pricehound.local"
# Credential shipped in older builds. If an existing database still has it, it is rotated on first use.
_LEGACY_DEFAULT_ADMIN_PASSWORD = "PriceHoundMasterAdmin2026!"

_UNAUTHENTICATED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Authentication required.",
    headers={"WWW-Authenticate": "Bearer"},
)


async def _get_or_create_guest_user(db: AsyncSession) -> User:
    """
    Returns the local guest identity (admin-capable, single-user dev mode), creating it if needed.

    The account always carries a random, never-disclosed password, so it cannot be logged into
    with a known credential. A legacy install that still has the old published default password
    is rotated here.
    """
    stmt = select(User).where(User.email == GUEST_USER_EMAIL)
    user = (await db.execute(stmt)).scalar_one_or_none()
    if not user:
        user = User(
            email=GUEST_USER_EMAIL,
            hashed_password=get_password_hash(secrets.token_urlsafe(48)),
            full_name="Local Guest",
            is_active=True,
            is_admin=True,
            preferred_currency="USD"
        )
        db.add(user)
        try:
            await db.commit()
            await db.refresh(user)
        except Exception:
            await db.rollback()
            user = (await db.execute(stmt)).scalar_one_or_none()
    elif user.hashed_password not in _LEGACY_CHECKED_HASHES and verify_password(_LEGACY_DEFAULT_ADMIN_PASSWORD, user.hashed_password):
        user.hashed_password = get_password_hash(secrets.token_urlsafe(48))
        await db.commit()
    else:
        _LEGACY_CHECKED_HASHES.add(user.hashed_password)      # a bcrypt check costs ~230 ms: each stored hash is tested once per process, not on every request
    return user


_LEGACY_CHECKED_HASHES: set = set()

# Backwards-compatible alias for older imports.
_get_or_create_root_admin = _get_or_create_guest_user


async def _user_from_token(token: Optional[str], db: AsyncSession) -> Optional[User]:
    if not token:
        return None
    try:
        payload = decode_access_token(token)
        if payload and "sub" in payload:
            user = await db.get(User, int(payload["sub"]))
            if user and user.is_active:
                return user
    except Exception:
        logger.debug("auth._user_from_token: ignored error", exc_info=True)
    return None


async def get_current_user(
    token: Optional[str] = Depends(optional_oauth2_scheme),
    db: AsyncSession = Depends(get_db)
) -> User:
    user = await _user_from_token(token, db)
    if user:
        return user
    if settings.guest_access_enabled:
        return await _get_or_create_guest_user(db)
    raise _UNAUTHENTICATED


async def get_optional_current_user(
    token: Optional[str] = Depends(optional_oauth2_scheme),
    db: AsyncSession = Depends(get_db)
) -> Optional[User]:
    user = await _user_from_token(token, db)
    if user:
        return user
    if settings.guest_access_enabled:
        return await _get_or_create_guest_user(db)
    return None


async def get_current_user_or_api_key(
    request: Request,
    token: Optional[str] = Depends(optional_oauth2_scheme),
    db: AsyncSession = Depends(get_db)
) -> User:
    """Authenticates via X-API-Key header, ?api_key query parameter, or Bearer JWT."""
    api_key = request.headers.get("X-API-Key") or request.query_params.get("api_key")
    if api_key:
        user = await _user_from_api_key(api_key, db)
        if user:
            return user
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked API key."
        )
    return await get_current_user(token=token, db=db)


async def get_explicit_user_or_api_key(
    request: Request,
    token: Optional[str] = Depends(optional_oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Like get_current_user_or_api_key but never falls back to the local guest: personal data (the developer API) needs an API key or a login."""
    if not (request.headers.get("X-API-Key") or request.query_params.get("api_key") or token):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="This needs an API key (X-API-Key header) or a login.")
    return await get_current_user_or_api_key(request=request, token=token, db=db)


async def _user_from_api_key(api_key: str, db: AsyncSession) -> Optional[User]:
    """Looks a personal API key up by its SHA-256 digest; legacy plaintext rows are upgraded in place."""
    raw = (api_key or "").strip()
    if not raw:
        return None
    digest = hash_api_key(raw)
    user = (await db.execute(select(User).where(User.api_key == digest))).scalar_one_or_none()
    if not user:
        legacy = (await db.execute(select(User).where(User.api_key == raw))).scalar_one_or_none()
        if legacy:
            legacy.api_key = digest
            await db.commit()
            user = legacy
    return user if user and user.is_active else None



def _token_response(user: User) -> dict:
    token = create_access_token(data={"sub": str(user.id)})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "is_active": user.is_active,
            "is_admin": getattr(user, "is_admin", False),
            "preferred_currency": user.preferred_currency
        }
    }


# Pre-computed hash so unknown e-mails cost the same bcrypt work as wrong passwords (no timing oracle).
_DUMMY_PASSWORD_HASH = get_password_hash(secrets.token_urlsafe(16))


async def _authenticate(db: AsyncSession, email: str, password: str) -> User:
    user = (await db.execute(select(User).where(User.email == email.lower().strip()))).scalar_one_or_none()
    password_ok = verify_password(password, user.hashed_password if user else _DUMMY_PASSWORD_HASH)
    if not user or not password_ok or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")
    return user


@router.post("/register", response_model=TokenSchema, status_code=status.HTTP_201_CREATED)
@limiter.limit("3/minute")
async def register_user(
    request: Request,
    req: UserRegisterSchema,
    db: AsyncSession = Depends(get_db)
):
    if not settings.ALLOW_REGISTRATION:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Registration is disabled on this server.")

    email = req.email.lower().strip()
    if email == GUEST_USER_EMAIL:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This e-mail address is reserved")

    existing = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email is already registered")

    # Self-hosted convention: the first real account on a fresh install is the owner/administrator.
    real_user_count = await db.scalar(select(func.count()).select_from(User).where(User.email != GUEST_USER_EMAIL))

    user = User(
        email=email,
        hashed_password=get_password_hash(req.password),
        full_name=req.full_name,
        preferred_currency=req.preferred_currency.upper()[:10],
        is_admin=(real_user_count or 0) == 0
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return _token_response(user)


@router.post("/login", response_model=TokenSchema)
@limiter.limit("5/minute")
async def login_user(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db)
):
    return _token_response(await _authenticate(db, form_data.username, form_data.password))


@router.post("/login-json", response_model=TokenSchema)
@limiter.limit("5/minute")
async def login_user_json(
    request: Request,
    req: UserLoginJSONSchema,
    db: AsyncSession = Depends(get_db)
):
    """Convenience JSON login endpoint for modern SPA frontend clients."""
    return _token_response(await _authenticate(db, req.email, req.password))

@router.get("/me", response_model=UserResponseSchema)
async def get_my_profile(current_user: User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "is_active": current_user.is_active,
        "is_admin": getattr(current_user, "is_admin", False),
        "preferred_currency": current_user.preferred_currency
    }


@router.post("/logout")
@limiter.limit("20/minute")
async def logout_user(
    request: Request,
    token: Optional[str] = Depends(optional_oauth2_scheme)
):
    """
    Invalidates the caller's JWT token on the server-side blocklist.
    """
    auth_header = request.headers.get("Authorization", "")
    raw_token = token
    if not raw_token and auth_header.lower().startswith("bearer "):
        raw_token = auth_header[7:].strip()
    if raw_token:
        revoke_token(raw_token)
    return {"status": "success", "message": "Logged out successfully and token invalidated"}



async def require_current_user_id(current_user: User = Depends(get_current_user)) -> int:
    """Dependency returning authenticated user's integer ID."""
    return current_user.id


get_current_user_id = require_current_user_id


async def require_admin_user(current_user: User = Depends(get_current_user)) -> User:
    """Dependency that only lets administrators through (the local guest is an admin in dev mode)."""
    if not getattr(current_user, "is_admin", False):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator privileges required.")
    return current_user



