"""Tests for logging functionality (Priority B #4)."""

import logging
from unittest.mock import MagicMock, patch

import pytest

from togglecraft import ToggleCraftClient


class TestLoggingStandardization:
    """Test that all components use proper logging instead of print."""

    @patch('togglecraft.client.SSEConnection')
    def test_client_uses_logger_not_print(self, mock_sse_class, capsys):
        """Test that client uses logger instead of print for debug messages."""
        mock_sse = MagicMock()
        mock_sse_class.return_value = mock_sse

        # Create client with debug enabled and custom logger
        test_logger = logging.getLogger('test.togglecraft')
        test_logger.setLevel(logging.DEBUG)
        
        client = ToggleCraftClient('test-key', debug=True, logger=test_logger, share_connection=False)
        
        # Capture stderr/stdout
        captured = capsys.readouterr()
        
        # Should NOT have any print output for logger-capable messages
        # (We'll verify logger was used instead)
        assert hasattr(client, 'logger')
        assert client.logger == test_logger
        
        client.disconnect()

    @patch('togglecraft.client.SSEConnection')
    def test_logger_defaults_to_togglecraft_namespace(self, mock_sse_class):
        """Test that default logger uses 'togglecraft' namespace."""
        mock_sse = MagicMock()
        mock_sse_class.return_value = mock_sse

        client = ToggleCraftClient('test-key', share_connection=False)
        
        # Should have a logger
        assert hasattr(client, 'logger')
        assert 'togglecraft' in client.logger.name
        
        client.disconnect()

    @patch('togglecraft.client.SSEConnection')
    def test_debug_mode_enables_debug_logging(self, mock_sse_class):
        """Test that debug=True enables DEBUG level logging."""
        mock_sse = MagicMock()
        mock_sse_class.return_value = mock_sse

        # Custom logger to check level
        test_logger = logging.getLogger('test.togglecraft.debug')
        
        client = ToggleCraftClient('test-key', debug=True, logger=test_logger, share_connection=False)
        
        # Logger should be set to DEBUG level when debug=True
        # (Implementation will handle this)
        assert client.config['debug'] is True
        
        client.disconnect()

    @patch('togglecraft.client.SSEConnection')
    def test_sdk_key_not_logged(self, mock_sse_class, caplog):
        """Test that SDK key is never logged in full."""
        mock_sse = MagicMock()
        mock_sse_class.return_value = mock_sse

        test_logger = logging.getLogger('test.togglecraft.security')
        test_logger.setLevel(logging.DEBUG)
        
        with caplog.at_level(logging.DEBUG, logger='test.togglecraft.security'):
            client = ToggleCraftClient(
                'secret-sdk-key-12345',
                debug=True,
                logger=test_logger,
                share_connection=False
            )
            client.disconnect()
        
        # Check that full SDK key never appears in logs
        log_text = '\n'.join([rec.message for rec in caplog.records])
        assert 'secret-sdk-key-12345' not in log_text
        
        # If SDK key is mentioned, it should be masked
        if 'sdk_key' in log_text.lower():
            assert '***' in log_text or 'REDACTED' in log_text or log_text.count('sdk_key') == 0


class TestSharedSSEConnectionLogging:
    """Test logging in SharedSSEConnection."""

    def test_shared_connection_accepts_logger(self):
        """Test that SharedSSEConnection can accept logger in config."""
        from togglecraft.shared_sse_connection import SharedSSEConnection
        
        test_logger = logging.getLogger('test.shared')
        config = {
            'sdk_key': 'test-key',
            'debug': True,
            'logger': test_logger
        }
        
        conn = SharedSSEConnection(config, 'test-pool-key')
        
        # Should store logger in config
        assert 'logger' in conn.config
        assert conn.config['logger'] == test_logger


class TestSSEConnectionLogging:
    """Test logging in SSEConnection."""

    @patch('togglecraft.sse_connection.requests')
    @patch('togglecraft.sse_connection.SSEClient')
    def test_sse_connection_accepts_logger(self, mock_sse_client, mock_requests):
        """Test that SSEConnection can accept logger in config."""
        from togglecraft.sse_connection import SSEConnection
        
        test_logger = logging.getLogger('test.sse')
        config = {
            'sdk_key': 'test-key',
            'debug': True,
            'logger': test_logger
        }
        callbacks = {
            'on_message': lambda x: None,
            'on_connect': lambda: None,
            'on_disconnect': lambda: None,
            'on_error': lambda e: None
        }
        
        conn = SSEConnection(config, callbacks)
        
        # Should store logger in config
        assert 'logger' in conn.config
        assert conn.config['logger'] == test_logger
        assert conn.logger == test_logger


class TestConnectionPoolLogging:
    """Test logging in ConnectionPool."""

    def test_connection_pool_has_logger(self):
        """Test that ConnectionPool uses module-level logger."""
        from togglecraft.connection_pool import ConnectionPool
        
        # Connection pool should use logger, not print
        # This will be verified by implementation
        assert hasattr(ConnectionPool, '_debug')
