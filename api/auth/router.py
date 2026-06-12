from fastapi import APIRouter, Depends, Response

from auth import service
from auth.models import LoginRequest, RegisterRequest, UserPublic
from infrastructure.security import clear_auth_cookie, get_current_user, set_auth_cookie

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserPublic)
async def register(payload: RegisterRequest, response: Response) -> UserPublic:
    token = await service.register(payload)
    set_auth_cookie(response, token)
    return UserPublic(email=payload.email)


@router.post("/login", response_model=UserPublic)
async def login(payload: LoginRequest, response: Response) -> UserPublic:
    token = await service.login(payload)
    set_auth_cookie(response, token)
    return UserPublic(email=payload.email)


@router.post("/logout")
async def logout(response: Response) -> dict:
    clear_auth_cookie(response)
    return {"ok": True}


@router.get("/me", response_model=UserPublic)
async def me(email: str = Depends(get_current_user)) -> UserPublic:
    return UserPublic(email=email)
