"""Lightweight stand-in for essential Pydantic features used in tests."""

from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, Optional


class FieldInfo:
    __slots__ = ("default", "default_factory", "metadata")

    def __init__(self, default: Any = ..., default_factory: Optional[Callable[[], Any]] = None, **metadata: Any) -> None:
        self.default = default
        self.default_factory = default_factory
        self.metadata = metadata

    def get_default(self) -> Any:
        if self.default_factory is not None:
            return self.default_factory()
        return self.default


def Field(default: Any = ..., default_factory: Optional[Callable[[], Any]] = None, **metadata: Any) -> FieldInfo:
    return FieldInfo(default=default, default_factory=default_factory, **metadata)


def _collect_fields(cls: type) -> Dict[str, FieldInfo]:
    fields: Dict[str, FieldInfo] = {}
    for name, annotation in getattr(cls, "__annotations__", {}).items():
        default = getattr(cls, name, ...)
        if isinstance(default, FieldInfo):
            fields[name] = default
        else:
            fields[name] = FieldInfo(default=default)
    return fields


def validator(*field_names: str, pre: bool = False) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        func.__pydantic_validator__ = (field_names, pre)  # type: ignore[attr-defined]
        return func

    return decorator


class BaseModel:
    __fields__: Dict[str, FieldInfo]
    __validators__: Dict[str, Callable[[type, Any], Any]]

    def __init_subclass__(cls) -> None:
        super().__init_subclass__()
        cls.__fields__ = _collect_fields(cls)
        validators: Dict[str, Callable[[type, Any], Any]] = {}
        for name, attr in cls.__dict__.items():
            meta = getattr(attr, "__pydantic_validator__", None)
            if meta:
                field_names, _ = meta
                for field in field_names:
                    validators[field] = attr
        cls.__validators__ = validators

    def __init__(self, **data: Any) -> None:
        for name, info in self.__fields__.items():
            if name in data:
                value = data[name]
            else:
                value = info.get_default()
                if value is ...:
                    raise TypeError(f"Missing field {name}")
            if name in self.__validators__:
                validator_func = self.__validators__[name]
                value = validator_func(self.__class__, value)
            setattr(self, name, value)

    def dict(self) -> Dict[str, Any]:
        return {name: getattr(self, name) for name in self.__fields__}

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        params = ", ".join(f"{key}={getattr(self, key)!r}" for key in self.__fields__)
        return f"{self.__class__.__name__}({params})"


class BaseSettings(BaseModel):
    pass


__all__ = ["BaseModel", "BaseSettings", "Field", "validator"]
