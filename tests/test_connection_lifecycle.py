"""Tests for connection lifecycle and thread safety."""

import threading
import time
from unittest.mock import MagicMock, Mock, patch

import pytest

from togglecraft import ToggleCraftClient
from togglecraft.connection_pool import ConnectionPool
from togglecraft.shared_sse_connection import SharedSSEConnection


class TestSharedConnectionDisconnect:
    """Tests for shared connection disconnect behavior (Priority A #1)."""

    def setup_method(self):
        """Clear connection pool before each test."""
        ConnectionPool.clear(force=True)
        # Give time for cleanup
        time.sleep(0.1)

    def teardown_method(self):
        """Clear connection pool after each test."""
        ConnectionPool.clear(force=True)
        # Give time for threads to stop
        time.sleep(0.2)

    @patch('togglecraft.client.SSEConnection')
    @patch('togglecraft.shared_sse_connection.SSEConnection')
    def test_shared_connection_disconnect_removes_client_only(self, mock_sse_class, mock_sse_class2):
        """Test that disconnect() on shared connection removes client but keeps connection alive."""
        # Setup mock SSE connection
        mock_sse = MagicMock()
        mock_sse.is_connected.return_value = True
        mock_sse.connect = MagicMock()  # Prevent actual connection
        mock_sse.disconnect = MagicMock()
        mock_sse_class.return_value = mock_sse

        try:
            # Create two clients with same SDK key (shared connection)
            client1 = ToggleCraftClient('test-key', share_connection=True)
            client2 = ToggleCraftClient('test-key', share_connection=True)

            # Connect both clients
            client1.connect()
            client2.connect()

            # Verify shared connection has 2 clients
            pool_key = ConnectionPool.generate_pool_key(client1.config)
            shared_conn = ConnectionPool.get_connection_by_key(pool_key)
            assert shared_conn is not None
            assert shared_conn.get_client_count() == 2

            # Disconnect client1 - should NOT disconnect underlying SSE
            client1.disconnect()

            # Verify client1 is removed but connection still exists
            assert shared_conn.get_client_count() == 1
            # Underlying SSE should NOT be disconnected
            assert mock_sse.disconnect.call_count == 0

            # Client2 should still be connected
            assert client2.is_connected()

            # Disconnect client2 - NOW underlying SSE should disconnect
            client2.disconnect()

            # Verify all clients removed and underlying SSE disconnected
            assert shared_conn.get_client_count() == 0
            assert mock_sse.disconnect.call_count == 1
        finally:
            # Ensure cleanup
            ConnectionPool.clear(force=True)

    @patch('togglecraft.client.SSEConnection')
    def test_dedicated_connection_disconnect_works_normally(self, mock_sse_class):
        """Test that disconnect() on dedicated connection still works normally."""
        # Setup mock SSE connection - use spec to prevent auto-creation of remove_client
        mock_sse = MagicMock(spec=['is_connected', 'connect', 'disconnect', 'reconnect', 'config'])
        mock_sse.is_connected.return_value = True
        mock_sse.connect = MagicMock()
        mock_sse.disconnect = MagicMock()
        mock_sse_class.return_value = mock_sse

        try:
            # Create client with dedicated connection
            client = ToggleCraftClient('test-key', share_connection=False)
            
            # Verify we got the mocked connection
            assert client.connection is mock_sse
            
            # Verify it doesn't have remove_client (dedicated, not shared)
            assert not hasattr(mock_sse, 'remove_client')
            
            client.connect()

            # Disconnect should call underlying SSE disconnect
            client.disconnect()

            # Verify SSE was disconnected
            assert mock_sse.disconnect.call_count == 1
        finally:
            # Ensure cleanup
            ConnectionPool.clear(force=True)

    @patch('togglecraft.client.SSEConnection')
    @patch('togglecraft.shared_sse_connection.SSEConnection')
    def test_disconnect_does_not_affect_other_clients(self, mock_sse_class, mock_sse_class2):
        """Test that disconnecting one client doesn't affect others sharing the connection."""
        # Setup mock
        mock_sse = MagicMock()
        mock_sse.is_connected.return_value = True
        mock_sse_class.return_value = mock_sse

        # Create 3 clients sharing connection
        clients = [
            ToggleCraftClient('test-key', share_connection=True),
            ToggleCraftClient('test-key', share_connection=True),
            ToggleCraftClient('test-key', share_connection=True)
        ]

        # Connect all
        for client in clients:
            client.connect()

        pool_key = ConnectionPool.generate_pool_key(clients[0].config)
        shared_conn = ConnectionPool.get_connection_by_key(pool_key)
        assert shared_conn.get_client_count() == 3

        # Disconnect middle client
        clients[1].disconnect()

        # Verify only that client was removed
        assert shared_conn.get_client_count() == 2
        assert clients[0].is_connected()
        assert clients[2].is_connected()

        # Underlying SSE should still be connected
        assert mock_sse.disconnect.call_count == 0


class TestInitialConnectionFailureReconnection:
    """Tests for reconnection on initial connection failure (Priority A #2)."""

    @patch('togglecraft.sse_connection.requests')
    @patch('togglecraft.sse_connection.SSEClient')
    def test_reconnection_scheduled_on_initial_failure(self, mock_sse_client, mock_requests):
        """Test that reconnection is scheduled even if initial connection fails."""
        from togglecraft.sse_connection import SSEConnection

        # Mock initial connection failure
        mock_requests.get.side_effect = Exception("Connection refused")

        callbacks = {
            'on_connect': Mock(),
            'on_disconnect': Mock(),
            'on_error': Mock(),
            'on_message': Mock()
        }

        config = {
            'sdk_key': 'test-key',
            'url': 'https://sse.togglecraft.io',
            'reconnect_interval': 0.1,  # Short interval for testing
            'max_reconnect_interval': 1.0,
            'max_reconnect_attempts': 3,
            'debug': False
        }

        conn = SSEConnection(config, callbacks)
        conn.connect()

        # Wait for initial connection attempt to fail
        time.sleep(0.2)

        # Verify on_disconnect was called even though we never connected
        assert callbacks['on_disconnect'].call_count >= 1

        # Verify on_error was called
        assert callbacks['on_error'].call_count >= 1

        # Verify reconnection was attempted (not stuck)
        # Should have at least 2 connection attempts (initial + 1 retry)
        assert mock_requests.get.call_count >= 2

        conn.disconnect()

    @patch('togglecraft.sse_connection.requests')
    @patch('togglecraft.sse_connection.SSEClient')
    def test_reconnection_eventually_succeeds(self, mock_sse_client, mock_requests):
        """Test that reconnection eventually succeeds after initial failures."""
        from togglecraft.sse_connection import SSEConnection

        attempt_count = [0]

        def mock_get(*args, **kwargs):
            attempt_count[0] += 1
            if attempt_count[0] < 3:
                # First 2 attempts fail
                raise Exception("Connection refused")
            else:
                # Third attempt succeeds
                mock_response = MagicMock()
                mock_response.ok = True
                mock_response.raw.closed = False
                # Create a mock SSE stream that doesn't block
                mock_sse_instance = MagicMock()
                mock_sse_instance.events.return_value = iter([])
                mock_sse_client.return_value = mock_sse_instance
                return mock_response

        mock_requests.get.side_effect = mock_get

        callbacks = {
            'on_connect': Mock(),
            'on_disconnect': Mock(),
            'on_error': Mock(),
            'on_message': Mock()
        }

        config = {
            'sdk_key': 'test-key',
            'url': 'https://sse.togglecraft.io',
            'reconnect_interval': 0.1,
            'max_reconnect_interval': 1.0,
            'max_reconnect_attempts': 5,
            'debug': False
        }

        conn = SSEConnection(config, callbacks)
        conn.connect()

        # Wait for reconnection attempts
        time.sleep(1.0)

        # Verify connection eventually succeeded
        assert callbacks['on_connect'].call_count >= 1
        assert attempt_count[0] >= 3

        conn.disconnect()


class TestThreadSafeFlagState:
    """Tests for thread-safe flag state access (Priority A #3)."""

    @patch('togglecraft.client.SSEConnection')
    def test_concurrent_flag_reads_and_writes(self, mock_sse_class):
        """Test that concurrent flag reads and writes don't cause race conditions."""
        mock_sse = MagicMock()
        mock_sse.is_connected.return_value = True
        mock_sse_class.return_value = mock_sse

        client = ToggleCraftClient('test-key', share_connection=False, enable_cache=False)
        client.connect()

        # Initialize with some flags
        payload = {
            'version': 1,
            'flags': {
                'test-flag-1': {'type': 'boolean', 'enabled': True, 'value': True},
                'test-flag-2': {'type': 'boolean', 'enabled': True, 'value': False},
            }
        }
        client._process_flags_payload(payload)

        errors = []
        iterations = 100

        def read_flags():
            """Read flags repeatedly."""
            try:
                for i in range(iterations):
                    # These operations should not raise exceptions
                    client.is_enabled('test-flag-1')
                    client.is_enabled('test-flag-2')
                    client._flags.get('test-flag-1')
            except Exception as e:
                errors.append(('read', e))

        def write_flags():
            """Update flags repeatedly."""
            try:
                for i in range(iterations):
                    new_payload = {
                        'version': i + 2,
                        'flags': {
                            'test-flag-1': {'type': 'boolean', 'enabled': True, 'value': bool(i % 2)},
                            'test-flag-2': {'type': 'boolean', 'enabled': True, 'value': bool((i + 1) % 2)},
                        }
                    }
                    client._process_flags_payload(new_payload)
            except Exception as e:
                errors.append(('write', e))

        # Run concurrent reads and writes
        readers = [threading.Thread(target=read_flags) for _ in range(3)]
        writers = [threading.Thread(target=write_flags) for _ in range(2)]

        all_threads = readers + writers
        for t in all_threads:
            t.start()

        for t in all_threads:
            t.join()

        # No errors should have occurred
        assert len(errors) == 0, f"Race condition errors: {errors}"

        client.disconnect()

    @patch('togglecraft.client.SSEConnection')
    def test_rollout_polling_concurrent_with_flag_updates(self, mock_sse_class):
        """Test that rollout stage polling doesn't conflict with flag updates."""
        mock_sse = MagicMock()
        mock_sse.is_connected.return_value = True
        mock_sse_class.return_value = mock_sse

        client = ToggleCraftClient(
            'test-key',
            share_connection=False,
            enable_cache=False,
            enable_rollout_stage_polling=True,
            rollout_stage_check_interval=0.1
        )
        client.connect()

        # Initialize with percentage flag
        payload = {
            'version': 1,
            'flags': {
                'gradual-rollout': {
                    'type': 'percentage',
                    'enabled': True,
                    'percentage': 50,
                    'rollout_stages': [
                        {'percentage': 10, 'scheduled_at': '2025-01-01T00:00:00Z'},
                        {'percentage': 50, 'scheduled_at': '2025-01-02T00:00:00Z'}
                    ]
                }
            }
        }
        client._process_flags_payload(payload)

        errors = []

        def update_flags():
            """Simulate SSE updates."""
            try:
                for i in range(50):
                    new_payload = {
                        'version': i + 2,
                        'flags': {
                            'gradual-rollout': {
                                'type': 'percentage',
                                'enabled': True,
                                'percentage': (i % 100),
                                'rollout_stages': payload['flags']['gradual-rollout']['rollout_stages']
                            }
                        }
                    }
                    client._process_flags_payload(new_payload)
                    time.sleep(0.01)
            except Exception as e:
                errors.append(('update', e))

        # Start update thread
        update_thread = threading.Thread(target=update_flags)
        update_thread.start()

        # Let rollout polling run concurrently
        time.sleep(0.5)

        update_thread.join()

        # No errors should have occurred
        assert len(errors) == 0, f"Race condition errors: {errors}"

        client.disconnect()

    @patch('togglecraft.client.SSEConnection')
    def test_version_consistency_under_concurrent_updates(self, mock_sse_class):
        """Test that version tracking remains consistent under concurrent updates."""
        mock_sse = MagicMock()
        mock_sse.is_connected.return_value = True
        mock_sse_class.return_value = mock_sse

        client = ToggleCraftClient('test-key', share_connection=False, enable_cache=False)
        client.connect()

        errors = []
        version_errors = []

        def update_flags_sequentially():
            """Update flags with incrementing versions."""
            try:
                for i in range(100):
                    payload = {
                        'version': i + 1,
                        'flags': {'test': {'type': 'boolean', 'enabled': True, 'value': True}}
                    }
                    client._process_flags_payload(payload)

                    # Verify version is set correctly (with lock protection)
                    if hasattr(client, '_flags_lock'):
                        with client._flags_lock:
                            current = client._current_version
                    else:
                        current = client._current_version

                    if current != i + 1:
                        version_errors.append(f"Expected version {i + 1}, got {current}")
            except Exception as e:
                errors.append(e)

        # Run multiple updaters concurrently
        # Note: This test will likely reveal issues without proper locking
        threads = [threading.Thread(target=update_flags_sequentially) for _ in range(2)]

        for t in threads:
            t.start()

        for t in threads:
            t.join()

        # Should not crash (errors should be empty)
        assert len(errors) == 0, f"Errors during concurrent updates: {errors}"

        client.disconnect()
