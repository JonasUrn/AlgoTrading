import logging

from fastapi import HTTPException, status

from strategies import repository
from strategies.engine.data import load
from strategies.engine.registry import get_registry, get_strategy
from strategies.models import (
    ClosedSignalView,
    SignalView,
    StrategyDetail,
    StrategySummary,
)

logger = logging.getLogger(__name__)


async def track_strategy(key: str) -> int:
    strategy = get_strategy(key)
    if strategy is None:
        logger.warning("track_strategy: unknown strategy %s", key)
        return 0
    logger.info("track_strategy: %s starting", key)
    data = load(strategy.universe, strategy.bar_interval)
    signals = strategy.compute(data)
    logger.info("track_strategy: %s computed %d signal(s) from %d symbol(s)", key, len(signals), len(data))
    changes = 0
    for sig in signals:
        existing = await repository.get_open_signal(key, sig.symbol)
        payload = sig.model_dump()
        if existing is None:
            await repository.open_signal(key, payload)
            changes += 1
        elif existing["direction"] != sig.direction:
            await repository.close_signal(existing["_id"], sig.price)
            await repository.open_signal(key, payload)
            changes += 1
        else:
            await repository.update_open_signal(existing["_id"], {
                "weight": sig.weight,
                "price": sig.price,
                "sigma_hat": sig.sigma_hat,
                "bar_time": sig.bar_time,
            })
    logger.info("track_strategy: %s done, %d change(s)", key, changes)
    return changes


async def track_all() -> dict:
    logger.info("track_all: starting scheduled/triggered run")
    result = {}
    for key in get_registry():
        result[key] = await track_strategy(key)
    logger.info("track_all: done %s", result)
    return result


async def _summary(strategy) -> StrategySummary:
    open_count, closed_count, wins = await repository.counts(strategy.key)
    win_rate = (wins / closed_count) if closed_count > 0 else 0.0
    return StrategySummary(
        key=strategy.key,
        name=strategy.name,
        description=strategy.description,
        universe=strategy.universe,
        bar_interval=strategy.bar_interval,
        win_rate=round(win_rate, 4),
        open_count=open_count,
        closed_count=closed_count,
    )


async def list_strategies() -> list[StrategySummary]:
    return [await _summary(s) for s in get_registry().values()]


async def get_detail(key: str) -> StrategyDetail:
    strategy = get_strategy(key)
    if strategy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Strategy not found")
    summary = await _summary(strategy)
    open_docs = await repository.list_open(key)
    closed_docs = await repository.list_closed(key)
    open_signals = [SignalView(**{k: d[k] for k in SignalView.model_fields}) for d in open_docs]
    recent_closed = [ClosedSignalView(**{k: d[k] for k in ClosedSignalView.model_fields}) for d in closed_docs]
    open_signals.sort(key=lambda s: abs(s.weight), reverse=True)
    return StrategyDetail(**summary.model_dump(), open_signals=open_signals, recent_closed=recent_closed)


async def refresh(key: str) -> dict:
    if get_strategy(key) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Strategy not found")
    changes = await track_strategy(key)
    return {"key": key, "changes": changes}
