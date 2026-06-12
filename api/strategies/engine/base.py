from abc import ABC, abstractmethod
from datetime import datetime

import pandas as pd
from pydantic import BaseModel


class StrategySignal(BaseModel):
    symbol: str
    direction: int
    weight: float
    price: float
    sigma_hat: float
    bar_time: datetime


class BaseStrategy(ABC):
    key: str
    name: str
    description: str
    universe: list[str]
    bar_interval: str
    history_bars: int = 200

    @abstractmethod
    def compute(self, data: dict[str, pd.DataFrame]) -> list[StrategySignal]:
        ...
