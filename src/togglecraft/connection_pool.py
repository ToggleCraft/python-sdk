"""Connection pool manager for SSE connections."""

import hashlib
import logging
import threading
from typing import Any, Dict, List, Optional

from .shared_sse_connection import SharedSSEConnection

# Module-level logger
logger = logging.getLogger('togglecraft.pool')


class ConnectionPool:
    """
    Singleton connection pool that manages shared SSE connections.

    Ensures that multiple SDK instances can share the same SSE connection
    when using the same SDK key.
    """

    _connections: Dict[str, SharedSSEConnection] = {}
    _lock = threading.Lock()
    _debug = False

    @classmethod
    def get_connection(cls, config: Dict[str, Any]) -> Optional[SharedSSEConnection]:
        """
        Get or create a shared connection.

        Args:
            config: Client configuration

        Returns:
            SharedSSEConnection instance or None if sharing is disabled
        """
        # If connection sharing is disabled, return None
        if not config.get('share_connection', True):
            cls._log('Connection sharing disabled for this client')
            return None

        pool_key = cls.generate_pool_key(config)
        cls._log(f'Getting connection for pool key: {pool_key}')

        with cls._lock:
            connection = cls._connections.get(pool_key)

            if connection:
                cls._log(
                    f'Reusing existing connection for {pool_key} '
                    f'({connection.get_client_count()} clients)'
                )
            else:
                # Create new shared SSE connection
                cls._log(f'Creating new shared SSE connection for {pool_key}')
                connection = SharedSSEConnection(config, pool_key)
                cls._connections[pool_key] = connection

                # Set up cleanup when connection has no more clients
                connection.on_empty(lambda: cls._remove_empty_connection(pool_key))

            return connection

    @classmethod
    def generate_pool_key(cls, config: Dict[str, Any]) -> str:
        """
        Generate a pool key from configuration.

        Args:
            config: Client configuration

        Returns:
            Pool key string (safe for logging - SDK key is hashed)
        """
        # Allow custom pool key for advanced users
        if 'connection_pool_key' in config:
            return config['connection_pool_key']

        # Generate key from connection parameters
        url = config.get('url', 'https://sse.togglecraft.io')
        sdk_key = config['sdk_key']
        
        # Hash SDK key to prevent leakage in logs
        sdk_key_hash = hashlib.sha256(sdk_key.encode()).hexdigest()[:10]
        
        return f"{url}:{sdk_key_hash}"

    @classmethod
    def get_stats(cls) -> Dict[str, Any]:
        """
        Get statistics about the connection pool.

        Returns:
            Dictionary with pool statistics
        """
        with cls._lock:
            connections_list = []
            for key, conn in cls._connections.items():
                connections_list.append({
                    'key': key,
                    'client_count': conn.get_client_count(),
                    'is_connected': conn.is_connected()
                })

            return {
                'total_connections': len(cls._connections),
                'connections': connections_list
            }

    @classmethod
    def clear(cls, force: bool = False) -> None:
        """
        Clear all connections.

        Args:
            force: If True, forcefully disconnect all connections
        """
        with cls._lock:
            if force:
                for connection in cls._connections.values():
                    connection.force_disconnect()

            cls._connections.clear()

    @classmethod
    def set_debug(cls, enabled: bool) -> None:
        """
        Enable or disable debug logging.

        Args:
            enabled: Whether to enable debug logging
        """
        cls._debug = enabled
        
        # Set logger level
        if enabled:
            logger.setLevel(logging.DEBUG)
        else:
            logger.setLevel(logging.INFO)

        # Also enable debug on existing connections
        with cls._lock:
            for connection in cls._connections.values():
                connection.set_debug(enabled)

    @classmethod
    def get_connection_count(cls) -> int:
        """
        Get the number of active connections.

        Returns:
            Number of active connections
        """
        with cls._lock:
            return len(cls._connections)

    @classmethod
    def get_total_client_count(cls) -> int:
        """
        Get the total number of clients across all connections.

        Returns:
            Total number of clients
        """
        with cls._lock:
            return sum(conn.get_client_count() for conn in cls._connections.values())

    @classmethod
    def has_connection(cls, pool_key: str) -> bool:
        """
        Check if a specific pool key has an active connection.

        Args:
            pool_key: The pool key to check

        Returns:
            True if connection exists, False otherwise
        """
        with cls._lock:
            return pool_key in cls._connections

    @classmethod
    def get_connection_by_key(cls, pool_key: str) -> Optional[SharedSSEConnection]:
        """
        Get connection by pool key (for testing/debugging).

        Args:
            pool_key: The pool key

        Returns:
            SharedSSEConnection or None
        """
        with cls._lock:
            return cls._connections.get(pool_key)

    @classmethod
    def _remove_empty_connection(cls, pool_key: str) -> None:
        """
        Remove an empty connection from the pool.

        Args:
            pool_key: The pool key to remove
        """
        with cls._lock:
            cls._log(f'Removing empty connection for {pool_key}')
            cls._connections.pop(pool_key, None)

    @classmethod
    def _log(cls, message: str) -> None:
        """Log debug message if debug is enabled."""
        if cls._debug:
            logger.debug(message)
