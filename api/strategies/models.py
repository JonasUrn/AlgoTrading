from datetime import datetime

from pydantic import BaseModel


class SignalView(BaseModel):
    symbol: str
    direction: int
    weight: float
    price: float
    sigma_hat: float
    bar_time: datetime


class ClosedSignalView(BaseModel):
    symbol: str
    direction: int
    realized_return: float
    win: bool
    resolved_at: datetime


class StrategySummary(BaseModel):
    key: str
    name: str
    description: str
    universe: list[str]
    bar_interval: str
    win_rate: float
    open_count: int
    closed_count: int


class StrategyDetail(StrategySummary):
    open_signals: list[SignalView]
    recent_closed: list[ClosedSignalView]
