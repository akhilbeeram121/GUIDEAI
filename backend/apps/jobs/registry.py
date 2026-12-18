from __future__ import annotations

import importlib
import importlib.util
from collections.abc import Callable

from django.apps import apps as django_apps

JobHandler = Callable[..., None]
_HANDLERS: dict[str, JobHandler] = {}


def job_handler(kind: str) -> Callable[[JobHandler], JobHandler]:
    def decorator(func: JobHandler) -> JobHandler:
        _HANDLERS[kind] = func
        return func

    return decorator


def get_handler(kind: str) -> JobHandler | None:
    return _HANDLERS.get(kind)


def registered_kinds() -> list[str]:
    return sorted(_HANDLERS)


def autodiscover() -> None:
    for config in django_apps.get_app_configs():
        if not config.name.startswith("apps."):
            continue
        module_name = f"{config.name}.jobs"
        if importlib.util.find_spec(module_name) is not None:
            importlib.import_module(module_name)
