"""Main ToggleCraft client class."""

import logging
import re
import threading
import time
from collections import defaultdict
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

try:
    import requests
except ImportError:
    requests = None  # type: ignore

from .cache import Cache
from .connection_pool import ConnectionPool
from .evaluator import Evaluator
from .sse_connection import SSEConnection
from .utils import create_cache_key, generate_jitter


class ToggleCraftClient:
    """
    Main ToggleCraft client for feature flag evaluation.

    Provides real-time feature flag management with SSE streaming,
    local evaluation, and smart caching.
    """

    def __init__(self, sdk_key: str, **config):
        """
        Initialize the ToggleCraft client.

        Args:
            sdk_key: SDK key from ToggleCraft dashboard
            **config: Additional configuration options

        Configuration Options:
            url (str): SSE server URL (default: https://sse.togglecraft.io)
            api_domain (str): API domain for HTTP requests (default: https://togglecraft.io)
            heartbeat_domain (str): Heartbeat endpoint domain (default: https://togglecraft.io)
            enable_cache (bool): Enable caching (default: True)
            cache_adapter (str): Cache adapter type (only 'memory' is supported)
            cache_ttl (int): Cache TTL in seconds (default: 300)
            share_connection (bool): Share SSE connections (default: True)
            connection_pool_key (str): Custom pool key (optional)
            enable_rollout_stage_polling (bool): Enable rollout stage polling (default: True)
            rollout_stage_check_interval (int): Rollout check interval in seconds (default: 60)
            fetch_jitter (int): Max jitter in milliseconds (default: 1500)
            debug (bool): Enable debug logging (default: False)
            logger: Logger instance (optional)
        """
        if not sdk_key:
            raise ValueError('sdk_key is required')

        # Configuration
        self.config = {
            'sdk_key': sdk_key,
            'url': 'https://sse.togglecraft.io',
            'api_domain': 'https://togglecraft.io',
            'heartbeat_domain': 'https://togglecraft.io',
            'enable_cache': True,
            'cache_adapter': 'memory',
            'cache_ttl': 300,
            'reconnect_interval': 1.0,
            'max_reconnect_interval': 30.0,
            'max_reconnect_attempts': 10,
            'slow_reconnect_interval': 60.0,
            'share_connection': True,
            'connection_pool_key': None,
            'enable_rollout_stage_polling': True,
            'rollout_stage_check_interval': 60,
            'fetch_jitter': 1500,
            'heartbeat_interval': 300,  # 5 minutes
            'debug': False,
            'logger': None,
            **config
        }

        # Initialize logger
        if self.config['logger']:
            self.logger = self.config['logger']
        else:
            self.logger = logging.getLogger('togglecraft.client')
        
        # Set log level based on debug flag
        if self.config['debug']:
            self.logger.setLevel(logging.DEBUG)
        else:
            self.logger.setLevel(logging.INFO)

        # Initialize components
        self.evaluator = Evaluator()

        # Initialize cache
        self.cache: Optional[Cache] = None
        if self.config['enable_cache']:
            self.cache = Cache(ttl=self.config['cache_ttl'])

        # Event listeners
        self._listeners: Dict[str, List[Callable]] = defaultdict(list)
        self._listeners_lock = threading.Lock()

        # State
        self._ready = threading.Event()
        self._flags: Dict[str, Dict] = {}
        self._current_version: Optional[int] = None
        self._project_key: Optional[str] = None
        self._environment_key: Optional[str] = None
        self._fetch_in_progress = threading.Lock()
        
        # Thread safety for flag state (RLock allows recursive acquisition)
        self._flags_lock = threading.RLock()

        # Rollout stage polling
        self._rollout_stage_percentages: Dict[str, int] = {}
        self._rollout_stage_thread: Optional[threading.Thread] = None
        self._should_poll_rollout_stages = False

        # Connection
        self.connection: Optional[Any] = None
        self._using_shared_connection = False

        # Initialize connection
        self._initialize_connection()

        # Enable debug on connection pool if debug is enabled
        if self.config['debug'] and self.config['share_connection']:
            ConnectionPool.set_debug(True)

    def connect(self) -> None:
        """Connect to the SSE server and retrieve initial flags."""
        try:
            # Try to load from cache first
            if self.cache:
                cached_flags = self.cache.get_all_flags()
                if cached_flags:
                    self._flags = cached_flags
                    self.evaluator.update_flags(cached_flags)
                    self._log('Loaded flags from cache')

            # Connect to SSE server
            if self._using_shared_connection:
                self.connection.connect(self)
            else:
                self.connection.connect()

            self._log('Connected to ToggleCraft')

        except Exception as e:
            self.handle_error(e)
            raise

    def disconnect(self) -> None:
        """Disconnect from the SSE server."""
        self._log('Disconnecting from SSE')

        # Stop rollout stage polling
        self._stop_rollout_stage_polling()

        if self.connection:
            # Check if using shared connection
            if hasattr(self.connection, 'remove_client'):
                # Shared connection - just remove this client
                try:
                    self.connection.remove_client(self)
                    self._log('Removed from shared connection pool')
                except Exception as e:
                    self._log(f'Error removing client from pool: {e}')
            else:
                # Dedicated connection - safe to disconnect
                self.connection.disconnect()
                self._log('Disconnected dedicated connection')

        self._ready.clear()

    def reconnect(self) -> None:
        """Reconnect to the SSE server."""
        self.emit('reconnecting')
        if self.connection:
            return self.connection.reconnect()

    def is_connected(self) -> bool:
        """
        Check if connected to SSE server.

        Returns:
            True if connected, False otherwise
        """
        if not self.connection:
            return False
        return self.connection.is_connected()

    def is_ready(self) -> bool:
        """
        Check if the client is ready with flags loaded.

        Returns:
            True if ready, False otherwise
        """
        return self._ready.is_set()

    def wait_for_ready(self, timeout: float = 5.0) -> None:
        """
        Wait for the client to be ready with flags loaded.

        Args:
            timeout: Timeout in seconds

        Raises:
            TimeoutError: If timeout is reached
        """
        if not self._ready.wait(timeout):
            raise TimeoutError('Timeout waiting for client to be ready')

    def is_enabled(
        self,
        flag_key: str,
        context: Optional[Dict] = None,
        default: bool = False
    ) -> bool:
        """
        Evaluate a boolean feature flag.

        Args:
            flag_key: The flag identifier
            context: Evaluation context with user/request/device data
            default: Default value if flag doesn't exist

        Returns:
            True if flag is enabled, False otherwise

        Example:
            >>> client.is_enabled('dark-mode', {'user': {'id': '123'}})
            True
        """
        result = self.evaluator.evaluate_boolean(flag_key, context, default)

        # Cache the result
        if self.cache and context:
            cache_key = create_cache_key(flag_key, context)
            self.cache.set(f"eval:{cache_key}", result, ttl=60)

        return result

    def get_variant(
        self,
        flag_key: str,
        context: Optional[Dict] = None,
        default: Optional[str] = None
    ) -> Optional[str]:
        """
        Get the variant for a multivariate flag.

        Args:
            flag_key: The flag identifier
            context: Evaluation context
            default: Default variant if flag doesn't exist

        Returns:
            Variant key as string, or None if not found

        Example:
            >>> client.get_variant('button-color', {'user': {'id': '123'}})
            'red'
        """
        result = self.evaluator.evaluate_multivariate(flag_key, context, default)

        # Cache the result
        if self.cache and context:
            cache_key = create_cache_key(flag_key, context)
            self.cache.set(f"eval:{cache_key}", result, ttl=60)

        return result

    def is_in_percentage(
        self,
        flag_key: str,
        context: Optional[Dict] = None,
        default: bool = False
    ) -> bool:
        """
        Check if user is included in percentage rollout.

        Args:
            flag_key: The flag identifier
            context: Evaluation context (user.id required for consistency)
            default: Default value if flag doesn't exist

        Returns:
            True if user is in percentage, False otherwise

        Example:
            >>> client.is_in_percentage('new-algorithm', {'user': {'id': '123'}})
            False
        """
        result = self.evaluator.evaluate_percentage(flag_key, context, default)

        # Cache the result
        if self.cache and context:
            cache_key = create_cache_key(flag_key, context)
            self.cache.set(f"eval:{cache_key}", result, ttl=60)

        return result

    def get_percentage(self, flag_key: str) -> Optional[int]:
        """
        Get the current percentage value of a flag.

        Args:
            flag_key: The flag identifier

        Returns:
            Current percentage (0-100) or None if not a percentage flag
        """
        return self.evaluator.get_percentage(flag_key)

    def evaluate(
        self,
        flag_key: str,
        context: Optional[Dict] = None,
        default: Any = False
    ) -> Any:
        """
        Evaluate any flag type (auto-detects type).

        Args:
            flag_key: The flag identifier
            context: Evaluation context
            default: Default value

        Returns:
            Evaluated value based on flag type
        """
        return self.evaluator.evaluate(flag_key, context, default)

    def get_all_flag_keys(self) -> List[str]:
        """
        Get all flag keys.

        Returns:
            List of flag keys
        """
        return self.evaluator.get_flag_keys()

    def get_flag_metadata(self, flag_key: str) -> Optional[Dict]:
        """
        Get flag metadata.

        Args:
            flag_key: The flag identifier

        Returns:
            Flag metadata dictionary or None
        """
        return self.evaluator.get_flag_metadata(flag_key)

    def has_flag(self, flag_key: str) -> bool:
        """
        Check if a flag exists.

        Args:
            flag_key: The flag identifier

        Returns:
            True if flag exists, False otherwise
        """
        return self.evaluator.has_flag(flag_key)

    def on(self, event: str, callback: Callable) -> None:
        """
        Add an event listener.

        Events:
            ready: Client has loaded flags and is ready
            flags_updated: Flags have been updated
            disconnected: SSE connection lost
            reconnecting: Attempting to reconnect
            error: Error occurred
            rollout_stage_changed: Rollout stage percentage changed

        Args:
            event: Event type
            callback: Callback function
        """
        with self._listeners_lock:
            self._listeners[event].append(callback)

    def once(self, event: str, callback: Callable) -> None:
        """
        Add a one-time event listener.

        Args:
            event: Event type
            callback: Callback function
        """
        def wrapper(*args, **kwargs):
            callback(*args, **kwargs)
            self.off(event, wrapper)

        self.on(event, wrapper)

    def off(self, event: str, callback: Optional[Callable] = None) -> None:
        """
        Remove an event listener.

        Args:
            event: Event type
            callback: Specific callback to remove (or None to remove all)
        """
        with self._listeners_lock:
            if callback is None:
                self._listeners[event] = []
            else:
                self._listeners[event] = [
                    cb for cb in self._listeners[event] if cb != callback
                ]

    def emit(self, event: str, *args, **kwargs) -> None:
        """Emit an event to all listeners."""
        with self._listeners_lock:
            listeners = self._listeners[event].copy()

        for callback in listeners:
            try:
                callback(*args, **kwargs)
            except Exception as e:
                self._log(f'Error in {event} listener: {e}')

    def close(self) -> None:
        """
        Close the client and clean up resources.
        
        Alias for destroy() that's more intuitive for users.
        Can be called multiple times safely.
        """
        self.destroy()
    
    def destroy(self) -> None:
        """Clean up resources and stop background tasks."""
        self._log('Destroying client instance')

        # Stop rollout stage polling
        self._stop_rollout_stage_polling()

        # Handle cleanup based on connection type
        if self._using_shared_connection and self.connection:
            self.connection.remove_client(self)
        elif self.connection:
            self.disconnect()

        # Clean up cache
        if self.cache:
            self.cache.destroy()

        # Clear all listeners
        with self._listeners_lock:
            self._listeners.clear()

        # Clear state
        self.connection = None
        self._flags = {}
        self._ready.clear()
    
    def __enter__(self) -> 'ToggleCraftClient':
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Context manager exit - ensures cleanup."""
        self.close()

    # Internal methods

    def _initialize_connection(self) -> None:
        """Initialize the connection (shared or dedicated)."""
        # Try to get a shared connection from the pool
        shared_connection = ConnectionPool.get_connection(self.config)

        if shared_connection:
            # Use shared connection
            self.connection = shared_connection
            self._using_shared_connection = True
            self._log('Using shared SSE connection')
        else:
            # Create dedicated SSE connection
            callbacks = {
                'on_message': self.handle_flags_update,
                'on_connect': self.handle_connect,
                'on_disconnect': self.handle_disconnect,
                'on_error': self.handle_error
            }

            self.connection = SSEConnection(self.config, callbacks)
            self._using_shared_connection = False
            self._log('Using dedicated SSE connection')

    def handle_connect(self) -> None:
        """Handle SSE connection event."""
        self._log('SSE connected')

    def handle_disconnect(self) -> None:
        """Handle SSE disconnection event."""
        self._ready.clear()
        self.emit('disconnected')

    def handle_error(self, error: Exception) -> None:
        """
        Handle error event.

        Args:
            error: The error that occurred
        """
        self._log(f'Error: {error}')
        self.emit('error', error)

    def handle_flags_update(self, payload: Dict) -> None:
        """
        Handle flags update from SSE.

        Args:
            payload: Message payload
        """
        self._log(f'Received message: {payload}')

        # Handle version update notification
        if payload.get('type') == 'version_update':
            self._handle_version_update(payload)
            return

        # Handle full flags payload
        if 'flags' in payload:
            self._process_flags_payload(payload)

    def _handle_version_update(self, data: Dict) -> None:
        """Handle version update notification from SSE."""
        version = data.get('version')
        project_key = data.get('project_key')
        environment_key = data.get('environment_key')

        # Store project and environment keys from first message
        if project_key and not self._project_key:
            self._project_key = project_key
        if environment_key and not self._environment_key:
            self._environment_key = environment_key

        # Check if we already have this version
        if self._current_version == version:
            self._log(f'Already have version {version}')
            return

        self._log(
            f'New version available: old={self._current_version}, '
            f'new={version}, changed_flag={data.get("changed_flag")}'
        )

        # Apply jitter to prevent thundering herd (only on updates, not initial)
        is_initial = self._current_version is None
        jitter_ms = 0 if is_initial else generate_jitter(self.config['fetch_jitter'])

        # Offload fetch to background thread to avoid blocking SSE event loop
        def background_fetch():
            if jitter_ms > 0:
                self._log(f'Applying {jitter_ms}ms jitter before fetching')
                time.sleep(jitter_ms / 1000.0)
            self._fetch_flags_via_http(version)

        fetch_thread = threading.Thread(
            target=background_fetch,
            name=f'ToggleCraft-FetchV{version}',
            daemon=True
        )
        fetch_thread.start()

    def _fetch_flags_via_http(self, version: int) -> None:
        """Fetch flags via HTTP using versioned URL."""
        # Prevent concurrent fetches
        if not self._fetch_in_progress.acquire(blocking=False):
            self._log('Fetch already in progress, skipping')
            return

        try:
            if not self._project_key or not self._environment_key:
                self._log('Project/environment keys not available yet, cannot fetch')
                return

            # Build versioned URL
            versioned_url = (
                f"{self.config['api_domain']}/api/v1/flags/"
                f"{self._project_key}/{self._environment_key}/v/{version}"
            )

            self._log(f'Fetching flags from {versioned_url}')

            # Fetch with automatic redirect following
            if requests is None:
                raise ImportError("requests library is required for HTTP fetching")

            response = requests.get(
                versioned_url,
                headers={'Accept': 'application/json'},
                allow_redirects=True,
                timeout=10
            )

            response.raise_for_status()

            # Parse payload
            payload = response.json()

            # Process flags
            self._process_flags_payload(payload)

            self._log(
                f'Flags updated via HTTP: version={payload.get("version")}, '
                f'flagCount={len(payload.get("flags", {}))}'
            )

        except Exception as e:
            self._log(f'Failed to fetch flags via HTTP: {e}')
            self.handle_error(e)

        finally:
            self._fetch_in_progress.release()

    def _process_flags_payload(self, payload: Dict) -> None:
        """Process a full flags payload."""
        self._log('Processing flags payload')

        with self._flags_lock:
            self._flags = payload.get('flags', {})
            
            # Update version tracking
            if 'version' in payload:
                self._current_version = payload['version']

        # Update evaluator (thread-safe internally)
        self.evaluator.update_flags(self._flags)

        # Update cache
        if self.cache:
            self.cache.set_all_flags(self._flags)

        # Initialize rollout stage tracking
        self._initialize_rollout_stage_tracking()

        # Mark as ready on first update
        if not self._ready.is_set():
            self._ready.set()
            self.emit('ready')

            # Start rollout stage polling
            if self.config['enable_rollout_stage_polling']:
                self._start_rollout_stage_polling()

        # Emit flags updated event
        self.emit('flags_updated', self._flags)

    def _initialize_rollout_stage_tracking(self) -> None:
        """Initialize tracking of current percentages for rollout stage detection."""
        with self._flags_lock:
            self._rollout_stage_percentages = {}

            for flag_key, flag in self._flags.items():
                if flag.get('type') == 'percentage' and flag.get('rollout_stages'):
                    self._rollout_stage_percentages[flag_key] = (
                        self.evaluator.get_current_percentage_for_flag(flag)
                    )

    def _start_rollout_stage_polling(self) -> None:
        """Start polling for rollout stage changes."""
        if self._rollout_stage_thread and self._rollout_stage_thread.is_alive():
            return

        self._should_poll_rollout_stages = True
        self._rollout_stage_thread = threading.Thread(
            target=self._rollout_stage_polling_loop,
            name='ToggleCraft-RolloutPolling',
            daemon=True
        )
        self._rollout_stage_thread.start()

        interval = self.config['rollout_stage_check_interval']
        self._log(f'Starting rollout stage polling (interval: {interval}s)')

    def _stop_rollout_stage_polling(self) -> None:
        """Stop rollout stage polling."""
        self._should_poll_rollout_stages = False
        self._rollout_stage_thread = None
        self._log('Stopped rollout stage polling')

    def _rollout_stage_polling_loop(self) -> None:
        """Background thread that polls for rollout stage changes."""
        interval = self.config['rollout_stage_check_interval']

        while self._should_poll_rollout_stages:
            time.sleep(interval)
            self._check_rollout_stage_changes()

    def _check_rollout_stage_changes(self) -> None:
        """Check if any rollout stages have transitioned."""
        changed_flags = []

        # Acquire lock for reading flags and rollout state
        with self._flags_lock:
            for flag_key, flag in self._flags.items():
                if flag.get('type') != 'percentage':
                    continue
                if not flag.get('rollout_stages'):
                    continue

                old_percentage = self._rollout_stage_percentages.get(flag_key)
                new_percentage = self.evaluator.get_current_percentage_for_flag(flag)

                if old_percentage != new_percentage:
                    self._rollout_stage_percentages[flag_key] = new_percentage
                    changed_flags.append({
                        'key': flag_key,
                        'old_percentage': old_percentage,
                        'new_percentage': new_percentage
                    })

                    self._log(
                        f'Rollout stage changed for {flag_key}: '
                        f'{old_percentage}% → {new_percentage}%'
                    )

        if changed_flags:
            # Clear evaluation cache for changed flags
            self._clear_evaluation_cache_for_flags([f['key'] for f in changed_flags])

            # Emit event
            self.emit('rollout_stage_changed', {
                'flags': changed_flags,
                'timestamp': datetime.utcnow().isoformat()
            })

    def _clear_evaluation_cache_for_flags(self, flag_keys: List[str]) -> None:
        """Clear evaluation cache for specific flags."""
        if not self.cache:
            return

        self._log(f'Clearing evaluation cache for flags: {", ".join(flag_keys)}')

        for flag_key in flag_keys:
            self.cache.clear_by_prefix(f"eval:{flag_key}:")

    def _log(self, message: str) -> None:
        """Log debug message if debug is enabled."""
        if self.config['debug']:
            # Sanitize message to prevent SDK key leakage
            sanitized_message = self._sanitize_log_message(message)
            self.logger.debug(sanitized_message)
    
    def _sanitize_log_message(self, message: str) -> str:
        """Remove sensitive data like SDK keys from log messages."""
        # Mask SDK key if it appears in message
        if self.config['sdk_key'] in message:
            message = message.replace(self.config['sdk_key'], '***')
        
        # Mask SDK key in URLs (sdk_key=xxx pattern)
        message = re.sub(r'sdk_key=[^&\s]+', 'sdk_key=***', message)
        
        return message
