from fastapi import HTTPException, status

from auth import repository
from auth.models import LoginRequest, RegisterRequest
from infrastructure.security import create_token, hash_password, is_valid_invite, verify_password


async def register(payload: RegisterRequest) -> str:
    if not is_valid_invite(payload.invite_code):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid invite code")
    if await repository.is_invite_consumed(payload.invite_code):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invite code already used")
    if await repository.get_user(payload.email):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered")

    created = await repository.create_user(payload.email, hash_password(payload.password), payload.invite_code)
    if not created:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered")
    await repository.consume_invite(payload.invite_code, payload.email)
    return create_token(payload.email)


async def login(payload: LoginRequest) -> str:
    user = await repository.get_user(payload.email)
    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    return create_token(payload.email)
