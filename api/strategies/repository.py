from datetime import datetime, timezone

from infrastructure.mongo import get_db


async def get_open_signal(strategy_key: str, symbol: str) -> dict | None:
    return await get_db().signals.find_one(
        {"strategy_key": strategy_key, "symbol": symbol, "status": "open"}
    )


async def open_signal(strategy_key: str, signal: dict) -> None:
    doc = {
        "strategy_key": strategy_key,
        "symbol": signal["symbol"],
        "direction": signal["direction"],
        "weight": signal["weight"],
        "price": signal["price"],
        "sigma_hat": signal["sigma_hat"],
        "bar_time": signal["bar_time"],
        "status": "open",
        "opened_at": datetime.now(timezone.utc),
    }
    await get_db().signals.insert_one(doc)


async def update_open_signal(signal_id, fields: dict) -> None:
    await get_db().signals.update_one({"_id": signal_id}, {"$set": fields})


async def close_signal(signal_id, exit_price: float) -> None:
    doc = await get_db().signals.find_one({"_id": signal_id})
    if not doc:
        return
    realized = doc["direction"] * (exit_price / doc["price"] - 1)
    await get_db().signals.update_one(
        {"_id": signal_id},
        {"$set": {
            "status": "closed",
            "exit_price": exit_price,
            "realized_return": realized,
            "win": realized > 0,
            "resolved_at": datetime.now(timezone.utc),
        }},
    )


async def list_open(strategy_key: str) -> list[dict]:
    cursor = get_db().signals.find({"strategy_key": strategy_key, "status": "open"})
    return await cursor.to_list(length=500)


async def list_closed(strategy_key: str, limit: int = 50) -> list[dict]:
    cursor = get_db().signals.find(
        {"strategy_key": strategy_key, "status": "closed"}
    ).sort("resolved_at", -1).limit(limit)
    return await cursor.to_list(length=limit)


async def counts(strategy_key: str) -> tuple[int, int, int]:
    db = get_db()
    open_count = await db.signals.count_documents({"strategy_key": strategy_key, "status": "open"})
    closed_count = await db.signals.count_documents({"strategy_key": strategy_key, "status": "closed"})
    wins = await db.signals.count_documents({"strategy_key": strategy_key, "status": "closed", "win": True})
    return open_count, closed_count, wins
