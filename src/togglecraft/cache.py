"""Caching layer for ToggleCraft Python SDK."""

import json
import threading
import time
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


class CacheAdapter(ABC):
    """Abstract base class for cache adapters."""

    @abstractmethod
    def get(self, key: str) -> Any:
        """Get a value from cache."""
        pass

    @abstractmethod
    def set(self, key: str, value: Any) -> None:
        """Set a value in cache."""
        pass

    @abstractmethod
    def delete(self, key: str) -> bool:
        """Delete a value from cache."""
        pass

    @abstractmethod
    def clear(self) -> None:
        """Clear all cache entries."""
        pass

    @abstractmethod
    def has(self, key: str) -> bool:
        """Check if key exists in cache."""
        pass

    @abstractmethod
    def keys(self) -> List[str]:
        """Get all cache keys."""
        pass


class MemoryAdapter(CacheAdapter):
    """In-memory cache adapter using dictionary."""

    def __init__(self):
        """Initialize the memory adapter."""
        self._store: Dict[str, Any] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Any:
        """Get a value from cache."""
        with self._lock:
            return self._store.get(key)

    def set(self, key: str, value: Any) -> None:
        """Set a value in cache."""
        with self._lock:
            self._store[key] = value

    def delete(self, key: str) -> bool:
        """Delete a value from cache."""
        with self._lock:
            if key in self._store:
                del self._store[key]
                return True
            return False

    def clear(self) -> None:
        """Clear all cache entries."""
        with self._lock:
            self._store.clear()

    def has(self, key: str) -> bool:
        """Check if key exists in cache."""
        with self._lock:
            return key in self._store

    def keys(self) -> List[str]:
        """Get all cache keys."""
        with self._lock:
            return list(self._store.keys())


class RedisAdapter(CacheAdapter):
    """Redis cache adapter."""

    def __init__(self, redis_client, prefix: str = "togglecraft_"):
        """
        Initialize the Redis adapter.

        Args:
            redis_client: Redis client instance (from redis-py)
            prefix: Key prefix for all cache entries
        """
        self._redis = redis_client
        self._prefix = prefix

    def _make_key(self, key: str) -> str:
        """Add prefix to key."""
        return f"{self._prefix}{key}"

    def get(self, key: str) -> Any:
        """Get a value from cache."""
        try:
            value = self._redis.get(self._make_key(key))
            if value is None:
                return None
            return json.loads(value)
        except Exception:
            return None

    def set(self, key: str, value: Any) -> None:
        """Set a value in cache."""
        try:
            self._redis.set(self._make_key(key), json.dumps(value))
        except Exception:
            pass

    def delete(self, key: str) -> bool:
        """Delete a value from cache."""
        try:
            result = self._redis.delete(self._make_key(key))
            return result > 0
        except Exception:
            return False

    def clear(self) -> None:
        """Clear all cache entries with the prefix."""
        try:
            pattern = f"{self._prefix}*"
            keys = self._redis.keys(pattern)
            if keys:
                self._redis.delete(*keys)
        except Exception:
            pass

    def has(self, key: str) -> bool:
        """Check if key exists in cache."""
        try:
            return bool(self._redis.exists(self._make_key(key)))
        except Exception:
            return False

    def keys(self) -> List[str]:
        """Get all cache keys (without prefix)."""
        try:
            pattern = f"{self._prefix}*"
            keys = self._redis.keys(pattern)
            prefix_len = len(self._prefix)
            return [k.decode('utf-8')[prefix_len:] if isinstance(k, bytes) else k[prefix_len:] for k in keys]
        except Exception:
            return []


class Cache:
    """
    Main cache class with TTL support.

    Provides automatic expiration and cleanup of cached entries.
    """

    def __init__(
        self,
        adapter: str = "memory",
        ttl: int = 300,
        redis_client=None
    ):
        """
        Initialize the cache.

        Args:
            adapter: Cache adapter type ('memory' or 'redis')
            ttl: Default TTL in seconds (default: 300 = 5 minutes)
            redis_client: Redis client instance (required if adapter='redis')
        """
        self.default_ttl = ttl

        # Initialize adapter
        if adapter == "redis":
            if redis_client is None:
                raise ValueError("redis_client is required for redis adapter")
            self.adapter: CacheAdapter = RedisAdapter(redis_client)
        else:
            self.adapter = MemoryAdapter()

        # Start cleanup thread
        self._should_cleanup = True
        self._cleanup_thread = threading.Thread(
            target=self._cleanup_loop,
            daemon=True
        )
        self._cleanup_thread.start()

    def get(self, key: str) -> Any:
        """
        Get a value from cache.

        Returns None if key doesn't exist or is expired.

        Args:
            key: Cache key

        Returns:
            Cached value or None
        """
        entry = self.adapter.get(key)
        if entry is None:
            return None

        # Check if expired
        if self._is_expired(entry):
            self.adapter.delete(key)
            return None

        return entry.get('value')

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        """
        Set a value in cache.

        Args:
            key: Cache key
            value: Value to cache
            ttl: TTL override in seconds (optional)
        """
        entry = {
            'value': value,
            'timestamp': time.time(),
            'ttl': ttl if ttl is not None else self.default_ttl
        }
        self.adapter.set(key, entry)

    def delete(self, key: str) -> bool:
        """
        Delete a value from cache.

        Args:
            key: Cache key

        Returns:
            True if deleted, False otherwise
        """
        return self.adapter.delete(key)

    def clear(self) -> None:
        """Clear all cache entries."""
        self.adapter.clear()

    def has(self, key: str) -> bool:
        """
        Check if a key exists in cache (and is not expired).

        Args:
            key: Cache key

        Returns:
            True if exists and not expired, False otherwise
        """
        entry = self.adapter.get(key)
        if entry is None:
            return False

        if self._is_expired(entry):
            self.adapter.delete(key)
            return False

        return True

    def clear_by_prefix(self, prefix: str) -> None:
        """
        Delete all keys matching a prefix.

        Args:
            prefix: Prefix to match
        """
        keys = self.adapter.keys()
        for key in keys:
            if key.startswith(prefix):
                self.delete(key)

    def get_all_flags(self) -> Dict[str, Any]:
        """
        Get all cached flags (non-expired).

        Returns:
            Dictionary of flag_key -> flag_data
        """
        flags = {}
        keys = self.adapter.keys()

        for key in keys:
            if key.startswith('flag:'):
                flag_key = key[5:]  # Remove 'flag:' prefix
                value = self.get(key)
                if value is not None:
                    flags[flag_key] = value

        return flags

    def set_all_flags(self, flags: Dict[str, Any], ttl: Optional[int] = None) -> None:
        """
        Store all flags at once.

        Args:
            flags: Dictionary of flag_key -> flag_data
            ttl: Optional TTL override
        """
        for flag_key, flag_data in flags.items():
            self.set(f"flag:{flag_key}", flag_data, ttl)

    def destroy(self) -> None:
        """Clean up resources and stop background cleanup."""
        self._should_cleanup = False
        if self._cleanup_thread.is_alive():
            self._cleanup_thread.join(timeout=1)
        self.clear()

    def _is_expired(self, entry: Dict) -> bool:
        """
        Check if a cache entry is expired.

        Args:
            entry: Cache entry dictionary

        Returns:
            True if expired, False otherwise
        """
        if not isinstance(entry, dict):
            return False

        timestamp = entry.get('timestamp')
        ttl = entry.get('ttl')

        if timestamp is None or ttl is None:
            return False

        return time.time() - timestamp > ttl

    def _cleanup_loop(self) -> None:
        """Background thread that cleans up expired entries."""
        while self._should_cleanup:
            time.sleep(60)  # Run cleanup every minute
            self._cleanup_expired()

    def _cleanup_expired(self) -> None:
        """Clean up all expired entries."""
        try:
            keys = self.adapter.keys()
            for key in keys:
                entry = self.adapter.get(key)
                if entry and self._is_expired(entry):
                    self.adapter.delete(key)
        except Exception:
            # Silently fail - cleanup is best-effort
            pass
