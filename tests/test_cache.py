"""Tests for Cache class."""

import time

import pytest

from togglecraft.cache import Cache, MemoryAdapter


class TestMemoryAdapter:
    """Tests for MemoryAdapter."""

    def test_set_and_get(self):
        """Test setting and getting values."""
        adapter = MemoryAdapter()
        adapter.set('key', 'value')
        assert adapter.get('key') == 'value'

    def test_get_missing(self):
        """Test getting non-existent key."""
        adapter = MemoryAdapter()
        assert adapter.get('missing') is None

    def test_delete(self):
        """Test deleting a key."""
        adapter = MemoryAdapter()
        adapter.set('key', 'value')
        assert adapter.delete('key') is True
        assert adapter.get('key') is None

    def test_delete_missing(self):
        """Test deleting non-existent key."""
        adapter = MemoryAdapter()
        assert adapter.delete('missing') is False

    def test_clear(self):
        """Test clearing all keys."""
        adapter = MemoryAdapter()
        adapter.set('key1', 'value1')
        adapter.set('key2', 'value2')
        adapter.clear()
        assert adapter.get('key1') is None
        assert adapter.get('key2') is None

    def test_has(self):
        """Test checking if key exists."""
        adapter = MemoryAdapter()
        adapter.set('key', 'value')
        assert adapter.has('key') is True
        assert adapter.has('missing') is False

    def test_keys(self):
        """Test getting all keys."""
        adapter = MemoryAdapter()
        adapter.set('key1', 'value1')
        adapter.set('key2', 'value2')
        keys = adapter.keys()
        assert set(keys) == {'key1', 'key2'}


class TestCache:
    """Tests for Cache class."""

    def test_initialization(self):
        """Test cache initialization."""
        cache = Cache(adapter='memory', ttl=60)
        assert cache.default_ttl == 60

    def test_set_and_get(self):
        """Test setting and getting values."""
        cache = Cache()
        cache.set('key', 'value')
        assert cache.get('key') == 'value'

    def test_get_expired(self):
        """Test getting expired value."""
        cache = Cache(ttl=1)
        cache.set('key', 'value', ttl=1)
        time.sleep(1.1)
        assert cache.get('key') is None

    def test_get_missing(self):
        """Test getting non-existent key."""
        cache = Cache()
        assert cache.get('missing') is None

    def test_delete(self):
        """Test deleting a key."""
        cache = Cache()
        cache.set('key', 'value')
        assert cache.delete('key') is True
        assert cache.get('key') is None

    def test_clear(self):
        """Test clearing all keys."""
        cache = Cache()
        cache.set('key1', 'value1')
        cache.set('key2', 'value2')
        cache.clear()
        assert cache.get('key1') is None
        assert cache.get('key2') is None

    def test_has(self):
        """Test checking if key exists."""
        cache = Cache()
        cache.set('key', 'value')
        assert cache.has('key') is True
        assert cache.has('missing') is False

    def test_has_expired(self):
        """Test has returns False for expired keys."""
        cache = Cache(ttl=1)
        cache.set('key', 'value', ttl=1)
        time.sleep(1.1)
        assert cache.has('key') is False

    def test_clear_by_prefix(self):
        """Test clearing keys by prefix."""
        cache = Cache()
        cache.set('flag:test', 'value1')
        cache.set('flag:test2', 'value2')
        cache.set('other:key', 'value3')

        cache.clear_by_prefix('flag:')

        assert cache.get('flag:test') is None
        assert cache.get('flag:test2') is None
        assert cache.get('other:key') == 'value3'

    def test_get_all_flags(self):
        """Test getting all cached flags."""
        cache = Cache()
        cache.set('flag:test1', {'enabled': True})
        cache.set('flag:test2', {'enabled': False})
        cache.set('other:key', 'value')

        flags = cache.get_all_flags()
        assert 'test1' in flags
        assert 'test2' in flags
        assert 'other:key' not in flags

    def test_set_all_flags(self):
        """Test setting all flags."""
        cache = Cache()
        flags = {
            'flag1': {'enabled': True},
            'flag2': {'enabled': False}
        }
        cache.set_all_flags(flags)

        assert cache.get('flag:flag1') == {'enabled': True}
        assert cache.get('flag:flag2') == {'enabled': False}

    def test_custom_ttl(self):
        """Test custom TTL override."""
        cache = Cache(ttl=60)
        cache.set('key', 'value', ttl=1)

        # Should expire based on custom TTL (1s) not default (60s)
        time.sleep(1.1)
        assert cache.get('key') is None

    def test_destroy(self):
        """Test destroying cache."""
        cache = Cache()
        cache.set('key', 'value')
        cache.destroy()
        assert cache.get('key') is None
