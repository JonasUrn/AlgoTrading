from fastapi import APIRouter, Depends

from infrastructure.security import get_current_user
from strategies import service
from strategies.models import StrategyDetail, StrategySummary

router = APIRouter(prefix="/strategies", tags=["strategies"], dependencies=[Depends(get_current_user)])


@router.get("", response_model=list[StrategySummary])
async def list_strategies() -> list[StrategySummary]:
    return await service.list_strategies()


@router.get("/{key}", response_model=StrategyDetail)
async def get_strategy(key: str) -> StrategyDetail:
    return await service.get_detail(key)


@router.post("/{key}/refresh")
async def refresh(key: str) -> dict:
    return await service.refresh(key)
