"""Application configuration using Pydantic settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import BaseSettings, Field, validator


class Settings(BaseSettings):
    """Runtime configuration for the ACE roleplay system."""

    model: str = Field(default="gpt-4o-mini")
    base_url: Optional[str] = Field(default=None)
    api_key: Optional[str] = Field(default=None)
    db_path: Path = Field(default=Path(".ace_roleplay.db"))
    reflection_every_n_turns: int = Field(default=3, ge=1)
    reflection_window_size: int = Field(default=6, ge=2)
    k_tactics: int = Field(default=8, ge=1)
    k_continuity: int = Field(default=6, ge=1)
    k_persona: Optional[int] = Field(default=None, ge=1)
    k_antipatterns: Optional[int] = Field(default=None, ge=1)
    max_bullet_chars: int = Field(default=240, ge=40)
    semantic_dedup_threshold: float = Field(default=0.86, ge=0.0, le=1.0)
    enable_minhash: bool = Field(default=False)

    class Config:
        env_prefix = "ACE_"
        env_file = ".env"
        env_file_encoding = "utf-8"

    @validator("db_path", pre=True)
    def _expand_db_path(cls, value: str | Path) -> Path:  # type: ignore[override]
        path = Path(value)
        if not path.is_absolute():
            path = Path.cwd() / path
        return path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached :class:`Settings` instance."""

    return Settings()


__all__ = ["Settings", "get_settings"]
