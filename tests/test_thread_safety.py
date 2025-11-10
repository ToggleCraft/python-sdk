"""Simple tests for thread safety (Priority A #3)."""

import threading
from unittest.mock import MagicMock, patch

from togglecraft import ToggleCraftClient


class TestThreadSafetyBasic:
    """Basic thread safety tests without complex SSE setup."""

    @patch('togglecraft.client.SSEConnection')
    def test_client_has_flags_lock(self, mock_sse_class):
        """Test that client initializes with a flags lock."""
        mock_sse = MagicMock()
        mock_sse_class.return_value = mock_sse

        client = ToggleCraftClient('test-key', share_connection=False)

        # Verify _flags_lock exists and is an RLock
        assert hasattr(client, '_flags_lock')
        assert isinstance(client._flags_lock, type(threading.RLock()))

    @patch('togglecraft.client.SSEConnection')
    def test_process_flags_payload_thread_safe(self, mock_sse_class):
        """Test that _process_flags_payload uses locking."""
        mock_sse = MagicMock()
        mock_sse_class.return_value = mock_sse

        client = ToggleCraftClient('test-key', share_connection=False)
        client.connect()

        # Process flags payload
        payload = {
            'version': 1,
            'flags': {
                'test-flag': {'type': 'boolean', 'enabled': True, 'value': True}
            }
        }

        # This should not raise any exceptions
        client._process_flags_payload(payload)

        # Verify flags were set
        assert client._current_version == 1
        assert 'test-flag' in client._flags

    @patch('togglecraft.client.SSEConnection')
    def test_concurrent_flag_access_no_crash(self, mock_sse_class):
        """Test that concurrent flag reads don't crash."""
        mock_sse = MagicMock()
        mock_sse_class.return_value = mock_sse

        client = ToggleCraftClient('test-key', share_connection=False)
        client.connect()

        # Initialize flags
        payload = {
            'version': 1,
            'flags': {
                'test-flag': {'type': 'boolean', 'enabled': True, 'value': True}
            }
        }
        client._process_flags_payload(payload)

        errors = []

        def read_flags():
            """Read flags repeatedly."""
            try:
                for _ in range(50):
                    client.is_enabled('test-flag')
            except Exception as e:
                errors.append(e)

        # Run concurrent reads
        threads = [threading.Thread(target=read_flags) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # No errors should occur
        assert len(errors) == 0

        # Cleanup
        client.disconnect()
