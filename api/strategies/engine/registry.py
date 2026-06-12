import importlib
import inspect
import pkgutil

from strategies.engine import plugins
from strategies.engine.base import BaseStrategy

_registry: dict[str, BaseStrategy] = {}


def _discover() -> dict[str, BaseStrategy]:
    found: dict[str, BaseStrategy] = {}
    for module_info in pkgutil.iter_modules(plugins.__path__):
        module = importlib.import_module(f"{plugins.__name__}.{module_info.name}")
        for _, obj in inspect.getmembers(module, inspect.isclass):
            if issubclass(obj, BaseStrategy) and obj is not BaseStrategy:
                instance = obj()
                found[instance.key] = instance
    return found


def get_registry() -> dict[str, BaseStrategy]:
    if not _registry:
        _registry.update(_discover())
    return _registry


def get_strategy(key: str) -> BaseStrategy | None:
    return get_registry().get(key)
