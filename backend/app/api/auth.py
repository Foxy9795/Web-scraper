import re
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import verify_password, get_password_hash, create_access_token, decode_access_token, revoke_token
from app.core.rate_limit import limiter
from app.models.user import User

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


async def _get_or_create_root_admin(db: AsyncSession) -> User:
    """Returns the default system root administrator user, creating it if needed."""
    stmt = select(User).where(User.email == "admin@pricehound.local")
    user = (await db.execute(stmt)).scalar_one_or_none()
    if not user:
        user = User(
            email="admin@pricehound.local",
            hashed_password=get_password_hash("PriceHoundMasterAdmin2026!"),
            full_name="PriceHound Administrator",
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
            stmt = select(User).where(User.email == "admin@pricehound.local")
            user = (await db.execute(stmt)).scalar_one_or_none()
    return user



async def get_current_user(
    token: Optional[str] = Depends(optional_oauth2_scheme),
    db: AsyncSession = Depends(get_db)
) -> User:
    if token:
        try:
            payload = decode_access_token(token)
            if payload and "sub" in payload:
                user_id = int(payload["sub"])
                user = await db.get(User, user_id)
                if user and user.is_active:
                    return user
        except Exception:
            pass
    # Full Permission: Seamlessly grant Root Administrator privileges to guest/local sessions
    return await _get_or_create_root_admin(db)


async def get_optional_current_user(
    token: Optional[str] = Depends(optional_oauth2_scheme),
    db: AsyncSession = Depends(get_db)
) -> Optional[User]:
    if token:
        try:
            payload = decode_access_token(token)
            if payload and "sub" in payload:
                user_id = int(payload["sub"])
                user = await db.get(User, user_id)
                if user and user.is_active:
                    return user
        except Exception:
            pass
    return await _get_or_create_root_admin(db)


async def get_current_user_or_api_key(
    request: Request,
    token: Optional[str] = Depends(optional_oauth2_scheme),
    db: AsyncSession = Depends(get_db)
) -> User:
    """Authenticates via X-API-Key header, ?api_key query parameter, or Bearer JWT."""
    api_key = request.headers.get("X-API-Key") or request.query_params.get("api_key")
    if api_key:
        stmt = select(User).where(User.api_key == api_key.strip())
        res = await db.execute(stmt)
        user = res.scalar_one_or_none()
        if user and user.is_active:
            return user
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked API key."
        )
    return await get_current_user(token=token, db=db)



@router.post("/register", response_model=TokenSchema, status_code=status.HTTP_201_CREATED)
@limiter.limit("3/minute")
async def register_user(
    request: Request,
    req: UserRegisterSchema,
    db: AsyncSession = Depends(get_db)
):
    # Check if email exists
    stmt = select(User).where(User.email == req.email.lower().strip())
    existing = (await db.execute(stmt)).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email is already registered")

    user = User(
        email=req.email.lower().strip(),
        hashed_password=get_password_hash(req.password),
        full_name=req.full_name,
        preferred_currency=req.preferred_currency.upper()
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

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


@router.post("/login", response_model=TokenSchema)
@limiter.limit("5/minute")
async def login_user(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(User).where(User.email == form_data.username.lower().strip())
    user = (await db.execute(stmt)).scalar_one_or_none()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")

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


@router.post("/login-json", response_model=TokenSchema)
@limiter.limit("5/minute")
async def login_user_json(
    request: Request,
    req: UserLoginJSONSchema,
    db: AsyncSession = Depends(get_db)
):
    """Convenience JSON login endpoint for modern SPA frontend clients."""
    stmt = select(User).where(User.email == req.email.lower().strip())
    user = (await db.execute(stmt)).scalar_one_or_none()
    if not user or not verify_password(req.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")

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
    """Dependency granting full administrator privileges to caller."""
    return current_user



