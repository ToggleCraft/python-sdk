"""Tests for context manager and close() method (Priority B #5)."""

from unittest.mock import MagicMock, patch

import pytest

from togglecraft import ToggleCraftClient


class TestContextManager:
    """Test context manager support."""

    @patch('togglecraft.client.SSEConnection')
    def test_client_supports_context_manager(self, mock_sse_class):
        """Test that client can be used as context manager."""
        mock_sse = MagicMock()
        mock_sse_class.return_value = mock_sse

        client_ref = None
        
        # Should support __enter__ and __exit__
        with ToggleCraftClient('test-key', share_connection=False) as client:
            client_ref = client
            assert client is not None
            assert isinstance(client, ToggleCraftClient)

        # After exiting context, client should be destroyed
        # Verify state was cleared
        assert client_ref._flags == {}
        assert not client_ref._ready.is_set()
        assert client_ref.connection is None

    @patch('togglecraft.client.SSEConnection')
    def test_context_manager_calls_close_on_exit(self, mock_sse_class):
        """Test that __exit__ calls close() method."""
        mock_sse = MagicMock()
        mock_sse_class.return_value = mock_sse

        client = ToggleCraftClient('test-key', share_connection=False)
        
        # Mock the close method to verify it's called
        client.close = MagicMock()

        with client:
            pass

        # close() should have been called
        client.close.assert_called_once()

    @patch('togglecraft.client.SSEConnection')
    def test_context_manager_cleans_up_on_exception(self, mock_sse_class):
        """Test that context manager cleans up even when exception occurs."""
        mock_sse = MagicMock()
        mock_sse_class.return_value = mock_sse

        client = ToggleCraftClient('test-key', share_connection=False)
        client.close = MagicMock()

        with pytest.raises(ValueError):
            with client:
                raise ValueError("Test exception")

        # close() should still have been called
        client.close.assert_called_once()


class TestCloseMethod:
    """Test close() method."""

    @patch('togglecraft.client.SSEConnection')
    def test_client_has_close_method(self, mock_sse_class):
        """Test that client has a close() method."""
        mock_sse = MagicMock()
        mock_sse_class.return_value = mock_sse

        client = ToggleCraftClient('test-key', share_connection=False)
        
        assert hasattr(client, 'close')
        assert callable(client.close)

        client.close()

    @patch('togglecraft.client.SSEConnection')
    def test_close_calls_destroy(self, mock_sse_class):
        """Test that close() calls destroy()."""
        mock_sse = MagicMock()
        mock_sse_class.return_value = mock_sse

        client = ToggleCraftClient('test-key', share_connection=False)
        
        # Mock destroy to verify it's called
        client.destroy = MagicMock()

        client.close()

        # destroy() should have been called
        client.destroy.assert_called_once()

    @patch('togglecraft.client.SSEConnection')
    def test_close_can_be_called_multiple_times(self, mock_sse_class):
        """Test that close() can be called multiple times safely."""
        mock_sse = MagicMock()
        mock_sse_class.return_value = mock_sse

        client = ToggleCraftClient('test-key', share_connection=False)

        # Should not raise exception
        client.close()
        client.close()
        client.close()

    @patch('togglecraft.client.SSEConnection')
    def test_close_stops_polling_and_disconnects(self, mock_sse_class):
        """Test that close() properly cleans up resources."""
        mock_sse = MagicMock()
        mock_sse_class.return_value = mock_sse

        client = ToggleCraftClient('test-key', share_connection=False)
        client.connect()

        # Simulate ready state
        client._ready.set()

        client.close()

        # Should have cleared ready state and connection
        assert not client._ready.is_set()
        assert client.connection is None
        assert client._flags == {}


class TestRecommendedPattern:
    """Test recommended usage patterns."""

    @patch('togglecraft.client.SSEConnection')
    def test_recommended_context_manager_pattern(self, mock_sse_class):
        """Test the recommended context manager pattern works."""
        mock_sse = MagicMock()
        mock_sse.is_connected.return_value = True
        mock_sse_class.return_value = mock_sse

        client_ref = None
        
        # Recommended pattern from docs
        with ToggleCraftClient(sdk_key='test-key', share_connection=False) as client:
            client_ref = client
            client.connect()
            # Simulate ready
            client._ready.set()
            
            # Use the client
            result = client.is_enabled('feature', default=False)
            
            assert result is False  # Default since no flags loaded

        # Client should be cleaned up
        assert client_ref.connection is None
        assert not client_ref._ready.is_set()

    @patch('togglecraft.client.SSEConnection')
    def test_manual_cleanup_pattern(self, mock_sse_class):
        """Test manual cleanup pattern works."""
        mock_sse = MagicMock()
        mock_sse.is_connected.return_value = True
        mock_sse_class.return_value = mock_sse

        client = ToggleCraftClient(sdk_key='test-key', share_connection=False)
        try:
            client.connect()
            client._ready.set()
            # Use client...
            client.is_enabled('feature', default=False)
        finally:
            client.close()

        # Should have cleaned up
        assert client.connection is None
        assert not client._ready.is_set()
