from typing import Any
from fastapi import APIRouter, Depends, HTTPException, status

from app.models.schemas import AuthRequest, AuthResponse, LogoutResponse, UserProfile
from app.services import auth_service
from app.services.auth_service import (
    AuthError,
    DuplicatePasswordError,
    InvalidCredentialsError,
    get_current_user,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: AuthRequest) -> AuthResponse:
    try:
        result = auth_service.register_user(payload.name, payload.password)
        return AuthResponse(**result)
    except DuplicatePasswordError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except AuthError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post("/login", response_model=AuthResponse)
def login(payload: AuthRequest) -> AuthResponse:
    try:
        result = auth_service.login_user(payload.name, payload.password)
        return AuthResponse(**result)
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc
    except AuthError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get("/me", response_model=UserProfile)
def me(current_user: dict[str, Any] = Depends(get_current_user)) -> UserProfile:
    return UserProfile(
        id=current_user["id"],
        name=current_user["name"],
        created_at=current_user["created_at"],
    )


@router.post("/logout", response_model=LogoutResponse)
def logout(current_user: dict[str, Any] = Depends(get_current_user)) -> LogoutResponse:
    auth_service.logout_token(current_user["token"])
    return LogoutResponse(message="Signed out successfully.")
