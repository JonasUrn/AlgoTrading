from datetime import datetime

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from infrastructure.config import get_settings

_client: AsyncIOMotorClient | None = None


def connect() -> None:
    global _client
    if _client is None:
        settings = get_settings()
        _client = AsyncIOMotorClient(settings.mongo_uri)


def close() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None


def get_db() -> AsyncIOMotorDatabase:
    if _client is None:
        connect()
    return _client[get_settings().mongo_db]


async def ensure_indexes() -> None:
    db = get_db()
    await db.users.create_index("email", unique=True)
    await db.consumed_invites.create_index("code", unique=True)
    await db.signals.create_index([("strategy_key", 1), ("symbol", 1), ("status", 1)])


async def purge_before(cutoff: datetime) -> int:
    result = await get_db().signals.delete_many({"opened_at": {"$lt": cutoff}})
    return result.deleted_count
