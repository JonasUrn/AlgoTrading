from pydantic import BaseModel, EmailStr, field_validator

from infrastructure.config import get_settings


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    invite_code: str

    @field_validator("password")
    @classmethod
    def password_length(cls, v: str) -> str:
        if len(v) < get_settings().password_min_length:
            raise ValueError("password too short")
        return v

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.lower()


class LoginRequest(BaseModel):
    email: EmailStr
    password: str

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.lower()


class UserPublic(BaseModel):
    email: str
