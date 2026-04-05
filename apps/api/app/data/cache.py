from __future__ import annotations

import json
from typing import Any

from app.settings import Settings


class NullCache:
    backend = "none"

    def get_json(self, key: str) -> dict[str, Any] | list[Any] | None:
        return None

    def set_json(self, key: str, value: Any) -> None:
        return None

    def delete(self, *keys: str) -> None:
        return None


class RedisCache:
    backend = "redis"

    def __init__(self, settings: Settings) -> None:
        try:
            import redis
        except ImportError as error:
            raise RuntimeError("Redis client is not installed. Run `pip install -e .` in apps/api first.") from error

        self.client = redis.Redis.from_url(settings.redis_url, decode_responses=True)
        self.default_ttl_seconds = settings.redis_cache_ttl_seconds
        self.client.ping()

    def get_json(self, key: str) -> dict[str, Any] | list[Any] | None:
        payload = self.client.get(key)
        if not payload:
            return None
        return json.loads(payload)

    def set_json(self, key: str, value: Any) -> None:
        self.client.set(key, json.dumps(value, ensure_ascii=False), ex=self.default_ttl_seconds)

    def delete(self, *keys: str) -> None:
        if keys:
            self.client.delete(*keys)


def build_cache(settings: Settings) -> NullCache | RedisCache:
    if not settings.cache_enabled:
        return NullCache()
    try:
        return RedisCache(settings)
    except Exception:
        return NullCache()
