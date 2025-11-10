"""Shared SSE connection wrapper for ToggleCraft."""

import logging
import threading
from typing import Any, Callable, Dict, Optional, Set

from .sse_connection import SSEConnection


class SharedSSEConnection:
    """
    Wraps SSEConnection to allow multiple client instances to share a single connection.

    This minimizes server connections and reduces bandwidth usage.
    """

    def __init__(self, config: Dict[str, Any], pool_key: str):
        """
        Initialize shared SSE connection.

        Args:
            config: Connection configuration
            pool_key: Unique key for this connection in the pool
        """
        self.config = config
        self.pool_key = pool_key
        self.clients: Set[Any] = set()
        self.connection: Optional[SSEConnection] = None
        self.last_payload: Optional[Dict] = None
        self.is_connecting = False
        self.lock = threading.RLock()
        self.on_empty_callback: Optional[Callable] = None

        # Initialize logger
        if config.get('logger'):
            self.logger = config['logger']
        else:
            self.logger = logging.getLogger('togglecraft.shared_sse')
        
        # Set log level based on debug flag
        if config.get('debug'):
            self.logger.setLevel(logging.DEBUG)

    def add_client(self, client: Any) -> None:
        """
        Add a client to this shared connection.

        If connection is already established, simulates initialization for the new client.

        Args:
            client: The ToggleCraftClient instance
        """
        with self.lock:
            self._log(f'Adding client (total: {len(self.clients) + 1})')
            self.clients.add(client)

            # If connection is already established, simulate initialization
            if self.is_connected() and self.last_payload:
                self._log('Connection already established - simulating initialization')

                # Simulate connection event
                if hasattr(client, 'handle_connect'):
                    try:
                        client.handle_connect()
                    except Exception as e:
                        self.logger.error(f'Error in handle_connect: {e}')

                # Send cached flags
                if hasattr(client, 'handle_flags_update'):
                    try:
                        client.handle_flags_update(self.last_payload)
                    except Exception as e:
                        self.logger.error(f'Error in handle_flags_update: {e}')

    def remove_client(self, client: Any) -> None:
        """
        Remove a client from this shared connection.

        If no clients remain, cleans up the connection.

        Args:
            client: The ToggleCraftClient instance
        """
        with self.lock:
            self._log(f'Removing client (remaining: {len(self.clients) - 1})')
            self.clients.discard(client)

            # If no more clients, clean up
            if not self.clients:
                self._log('No more clients, closing shared connection')
                self._cleanup()
                if self.on_empty_callback:
                    self.on_empty_callback()

    def connect(self, client_to_add: Optional[Any] = None) -> None:
        """
        Connect to the SSE server.

        Args:
            client_to_add: Optional client to add when connecting
        """
        with self.lock:
            # If already connecting, just add the client
            if self.is_connecting:
                self._log('Connection already in progress')
                if client_to_add:
                    self.clients.add(client_to_add)
                return

            # If already connected, just add the client
            if self.is_connected():
                self._log('Already connected')
                if client_to_add:
                    self.add_client(client_to_add)
                return

            self.is_connecting = True

        try:
            self._create_connection()
            if client_to_add:
                self.add_client(client_to_add)
        finally:
            with self.lock:
                self.is_connecting = False

    def disconnect(self) -> None:
        """Disconnect from the SSE server."""
        self._log('Disconnect called')
        if self.connection:
            self.connection.disconnect()

    def force_disconnect(self) -> None:
        """Force disconnect (used by pool cleanup)."""
        self._log('Force disconnecting')
        if self.connection:
            self.connection.disconnect()
        with self.lock:
            self.clients.clear()

    def reconnect(self) -> None:
        """Reconnect to the SSE server."""
        self._log('Reconnecting')

        # Notify all clients about reconnection
        with self.lock:
            clients_copy = self.clients.copy()

        for client in clients_copy:
            if hasattr(client, 'emit'):
                try:
                    client.emit('reconnecting')
                except Exception:
                    pass

        if self.connection:
            self.connection.reconnect()
        else:
            self.connect()

    def is_connected(self) -> bool:
        """Check if connected."""
        return bool(self.connection and self.connection.is_connected())

    def get_client_count(self) -> int:
        """Get the number of connected clients."""
        with self.lock:
            return len(self.clients)

    def on_empty(self, callback: Callable) -> None:
        """
        Set callback for when connection becomes empty.

        Args:
            callback: Function to call when no clients remain
        """
        self.on_empty_callback = callback

    def set_debug(self, enabled: bool) -> None:
        """
        Enable or disable debug logging.

        Args:
            enabled: Whether to enable debug logging
        """
        self.config['debug'] = enabled
        if self.connection:
            self.connection.config['debug'] = enabled

    def _create_connection(self) -> None:
        """Create the actual SSE connection."""
        self._log('Creating new SSE connection')

        callbacks = {
            'on_message': self._handle_message,
            'on_connect': self._handle_connect,
            'on_disconnect': self._handle_disconnect,
            'on_error': self._handle_error
        }

        self.connection = SSEConnection(self.config, callbacks)
        self.connection.connect()

    def _handle_message(self, payload: Dict) -> None:
        """
        Handle incoming SSE message.

        Broadcasts to all connected clients.

        Args:
            payload: Message payload
        """
        with self.lock:
            client_count = len(self.clients)
            self._log(f'Broadcasting message to {client_count} clients')

            # Cache the last payload for new clients
            if 'flags' in payload:
                self.last_payload = payload

            # Broadcast to all clients
            clients_copy = self.clients.copy()

        for client in clients_copy:
            if hasattr(client, 'handle_flags_update'):
                try:
                    client.handle_flags_update(payload)
                except Exception as e:
                    self.logger.error(f'Error handling flags update in client: {e}')

    def _handle_connect(self) -> None:
        """Handle SSE connection event."""
        self._log('SSE connected')

        # Notify all clients
        with self.lock:
            clients_copy = self.clients.copy()

        for client in clients_copy:
            if hasattr(client, 'handle_connect'):
                try:
                    client.handle_connect()
                except Exception as e:
                    self.logger.error(f'Error handling connect in client: {e}')

    def _handle_disconnect(self) -> None:
        """Handle SSE disconnection event."""
        self._log('SSE disconnected')

        # Notify all clients
        with self.lock:
            clients_copy = self.clients.copy()

        for client in clients_copy:
            if hasattr(client, 'handle_disconnect'):
                try:
                    client.handle_disconnect()
                except Exception as e:
                    self.logger.error(f'Error handling disconnect in client: {e}')

    def _handle_error(self, error: Exception) -> None:
        """
        Handle SSE error event.

        Args:
            error: The error that occurred
        """
        self._log(f'SSE error: {error}')

        # Broadcast error to all clients
        with self.lock:
            clients_copy = self.clients.copy()

        for client in clients_copy:
            if hasattr(client, 'handle_error'):
                try:
                    client.handle_error(error)
                except Exception as e:
                    self.logger.error(f'Error handling error in client: {e}')

    def _cleanup(self) -> None:
        """Clean up resources."""
        self._log('Cleaning up shared connection')

        if self.connection:
            self.connection.disconnect()
            self.connection = None

        self.last_payload = None
        self.is_connecting = False

    def _log(self, message: str) -> None:
        """Log debug message if debug is enabled."""
        if self.config.get('debug', False):
            self.logger.debug(f'[pool:{self.pool_key}] {message}')
