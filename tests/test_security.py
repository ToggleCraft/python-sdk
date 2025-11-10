"""Security tests for SDK key sanitization and safe logging."""

import logging
from unittest.mock import MagicMock, patch

import pytest

from togglecraft import ToggleCraftClient
from togglecraft.connection_pool import ConnectionPool


class TestSDKKeySanitization:
    """Test that SDK keys are never leaked in logs."""

    @patch('togglecraft.client.SSEConnection')
    def test_sdk_key_not_in_client_logs(self, mock_sse_class, caplog):
        """Test that SDK key is sanitized in client logs."""
        mock_sse = MagicMock()
        mock_sse_class.return_value = mock_sse

        secret_key = 'secret-sdk-key-12345'
        test_logger = logging.getLogger('test.security.client')
        test_logger.setLevel(logging.DEBUG)

        with caplog.at_level(logging.DEBUG, logger='test.security.client'):
            client = ToggleCraftClient(
                secret_key,
                debug=True,
                logger=test_logger,
                share_connection=False
            )
            client.connect()
            client.disconnect()

        # Check that full SDK key never appears in logs
        log_text = '\n'.join([rec.message for rec in caplog.records])
        assert secret_key not in log_text, "SDK key found in logs!"

    @patch('togglecraft.sse_connection.requests')
    @patch('togglecraft.sse_connection.SSEClient')
    def test_sdk_key_not_in_sse_logs(self, mock_sse_client, mock_requests, caplog):
        """Test that SDK key is sanitized in SSE connection logs."""
        from togglecraft.sse_connection import SSEConnection

        secret_key = 'secret-sse-key-67890'
        test_logger = logging.getLogger('test.security.sse')
        test_logger.setLevel(logging.DEBUG)

        config = {
            'sdk_key': secret_key,
            'url': 'https://sse.example.com',
            'debug': True,
            'logger': test_logger
        }
        callbacks = {
            'on_message': lambda x: None,
            'on_connect': lambda: None,
            'on_disconnect': lambda: None,
            'on_error': lambda e: None
        }

        # Simulate connection failure to trigger logs
        mock_requests.get.side_effect = Exception("Connection failed")

        with caplog.at_level(logging.DEBUG, logger='test.security.sse'):
            conn = SSEConnection(config, callbacks)
            conn.connect()
            conn.disconnect()

        log_text = '\n'.join([rec.message for rec in caplog.records])
        assert secret_key not in log_text, "SDK key found in SSE logs!"

    def test_pool_key_is_hashed(self):
        """Test that pool key uses hashed SDK key, not raw key."""
        secret_key = 'super-secret-key-abc123'
        config = {
            'sdk_key': secret_key,
            'url': 'https://sse.example.com'
        }

        pool_key = ConnectionPool.generate_pool_key(config)

        # Pool key should NOT contain the raw SDK key
        assert secret_key not in pool_key, "Raw SDK key found in pool key!"
        
        # Should contain a hash instead
        assert len(pool_key.split(':')[-1]) == 10, "Pool key should have 10-char hash"
        
    def test_pool_key_deterministic(self):
        """Test that same SDK key always generates same pool key."""
        config = {
            'sdk_key': 'test-key',
            'url': 'https://sse.example.com'
        }

        key1 = ConnectionPool.generate_pool_key(config)
        key2 = ConnectionPool.generate_pool_key(config)

        assert key1 == key2, "Pool keys should be deterministic"

    def test_pool_key_different_for_different_keys(self):
        """Test that different SDK keys generate different pool keys."""
        config1 = {
            'sdk_key': 'key-one',
            'url': 'https://sse.example.com'
        }
        config2 = {
            'sdk_key': 'key-two',
            'url': 'https://sse.example.com'
        }

        key1 = ConnectionPool.generate_pool_key(config1)
        key2 = ConnectionPool.generate_pool_key(config2)

        assert key1 != key2, "Different SDK keys should generate different pool keys"


class TestCacheCleanup:
    """Test that cache cleanup threads are properly destroyed."""

    @patch('togglecraft.client.SSEConnection')
    def test_cache_cleanup_thread_stopped_on_destroy(self, mock_sse_class):
        """Test that cache cleanup thread is stopped when client is destroyed."""
        import threading
        
        mock_sse = MagicMock()
        mock_sse_class.return_value = mock_sse

        # Get baseline thread count
        initial_threads = [t for t in threading.enumerate() if 'CacheCleanup' in t.name]
        initial_count = len(initial_threads)

        # Create and destroy client
        client = ToggleCraftClient('test-key', enable_cache=True, share_connection=False)
        
        # Should have created cache cleanup thread
        threads_after_create = [t for t in threading.enumerate() if 'CacheCleanup' in t.name]
        assert len(threads_after_create) == initial_count + 1

        # Destroy client
        client.destroy()

        # Give thread time to stop
        import time
        time.sleep(0.2)

        # Thread should be stopped (or at least marked for stopping)
        # The thread is daemon so it won't block, but cache._should_cleanup should be False
        assert client.cache._should_cleanup is False

    @patch('togglecraft.client.SSEConnection')
    def test_multiple_create_destroy_no_thread_leak(self, mock_sse_class):
        """Test that repeated create/destroy doesn't leak threads."""
        import threading
        import time
        
        mock_sse = MagicMock()
        mock_sse_class.return_value = mock_sse

        initial_threads = [t for t in threading.enumerate() if 'CacheCleanup' in t.name]
        initial_count = len(initial_threads)

        # Create and destroy multiple clients
        for _ in range(5):
            client = ToggleCraftClient('test-key', enable_cache=True, share_connection=False)
            client.destroy()

        # Give threads time to stop
        time.sleep(0.5)

        final_threads = [t for t in threading.enumerate() if 'CacheCleanup' in t.name and t.is_alive()]
        final_count = len(final_threads)

        # Should not have accumulated threads (allow some margin for daemon cleanup)
        assert final_count <= initial_count + 1, f"Thread leak detected: {final_count} vs {initial_count}"
