from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from infrastructure.mongo import get_db


async def get_user(email: str) -> dict | None:
    return await get_db().users.find_one({"email": email})


async def create_user(email: str, password_hash: str, invite_code: str) -> bool:
    try:
        await get_db().users.insert_one({
            "email": email,
            "password_hash": password_hash,
            "invite_code": invite_code,
            "created_at": datetime.now(timezone.utc),
        })
        return True
    except DuplicateKeyError:
        return False


async def is_invite_consumed(code: str) -> bool:
    return await get_db().consumed_invites.find_one({"code": code}) is not None


async def consume_invite(code: str, email: str) -> bool:
    try:
        await get_db().consumed_invites.insert_one({
            "code": code,
            "used_by": email,
            "used_at": datetime.now(timezone.utc),
        })
        return True
    except DuplicateKeyError:
        return False
