"""SSE (Server-Sent Events) connection manager for ToggleCraft."""

import json
import logging
import random
import re
import threading
import time
from typing import Any, Callable, Dict, Optional
from urllib.parse import urlencode

try:
    import requests
    from sseclient import SSEClient
except ImportError:
    requests = None  # type: ignore
    SSEClient = None  # type: ignore


class SSEConnection:
    """
    Manages persistent SSE connection with automatic reconnection and heartbeat.

    CRITICAL: Heartbeats are only sent when the SSE connection is actually OPEN
    to prevent zombie connection billing issues.
    """

    def __init__(self, config: Dict[str, Any], callbacks: Dict[str, Callable]):
        """
        Initialize SSE connection.

        Args:
            config: Connection configuration
            callbacks: Event callbacks (on_message, on_connect, on_disconnect, on_error)
        """
        if requests is None or SSEClient is None:
            raise ImportError(
                "SSE dependencies not installed. Install with: pip install requests sseclient-py"
            )

        self.config = config
        self.callbacks = callbacks

        # Initialize logger
        if config.get('logger'):
            self.logger = config['logger']
        else:
            self.logger = logging.getLogger('togglecraft.sse')
        
        # Set log level based on debug flag
        if config.get('debug'):
            self.logger.setLevel(logging.DEBUG)

        # Connection state
        self.connected = False
        self.connection_id: Optional[str] = None
        self.reconnect_attempts = 0
        self.should_reconnect = True

        # Threads
        self._sse_thread: Optional[threading.Thread] = None
        self._heartbeat_thread: Optional[threading.Thread] = None
        self._reconnect_timer: Optional[threading.Timer] = None

        # SSE client
        self._sse_client = None
        self._sse_response = None

        # Lock for thread safety
        self._lock = threading.Lock()

    def connect(self) -> None:
        """Connect to the SSE server."""
        if self.connected:
            return

        self.should_reconnect = True
        self._start_connection()

    def disconnect(self) -> None:
        """Disconnect from the SSE server."""
        self._log('Disconnecting')
        self.should_reconnect = False
        self.connection_id = None

        # Stop heartbeat
        self._stop_heartbeat()

        # Cancel reconnect timer
        if self._reconnect_timer:
            self._reconnect_timer.cancel()
            self._reconnect_timer = None

        # Stop SSE connection
        self._stop_connection()

        self.connected = False

    def reconnect(self) -> None:
        """Reconnect to the SSE server."""
        self.disconnect()
        self.should_reconnect = True
        self.reconnect_attempts = 0
        self.connect()

    def is_connected(self) -> bool:
        """Check if connected to SSE server."""
        return self.connected

    def _start_connection(self) -> None:
        """Start SSE connection in background thread."""
        self._sse_thread = threading.Thread(
            target=self._connect_sse,
            name='ToggleCraft-SSE',
            daemon=True
        )
        self._sse_thread.start()

    def _stop_connection(self) -> None:
        """Stop SSE connection thread."""
        try:
            if self._sse_response:
                self._sse_response.close()
        except Exception:
            pass

        self._sse_client = None
        self._sse_response = None

    def _connect_sse(self) -> None:
        """Connect to SSE server using EventSource protocol."""
        try:
            # Build SSE URL with channel identifier
            base_url = self.config.get('url', 'https://sse.togglecraft.io')
            if base_url.endswith('/cable'):
                base_url = base_url[:-6]

            sse_url = f"{base_url}/events"

            channel_identifier = json.dumps({
                'channel': 'FlagsChannel',
                'sdk_key': self.config['sdk_key']
            })

            params = {'identifier': channel_identifier}
            full_url = f"{sse_url}?{urlencode(params)}"

            self._log(f'Connecting to {full_url}')

            # Create SSE connection
            self._sse_response = requests.get(
                full_url,
                stream=True,
                timeout=(10, None),  # 10s connection timeout, no read timeout
                headers={'Accept': 'text/event-stream'}
            )

            if not self._sse_response.ok:
                raise Exception(f"HTTP {self._sse_response.status_code}")

            self._sse_client = SSEClient(self._sse_response)

            # Mark as connected
            self.connected = True
            self.reconnect_attempts = 0

            # Start heartbeat
            self._start_heartbeat()

            # Notify connection
            self._call_callback('on_connect')

            # Read SSE events
            for event in self._sse_client.events():
                if not self.should_reconnect:
                    break

                if event.data:
                    try:
                        data = json.loads(event.data)
                        self._handle_message(data)
                    except json.JSONDecodeError:
                        self._log(f'Failed to parse SSE message: {event.data}')

        except Exception as e:
            self._log(f'SSE error: {e}')
            self._call_callback('on_error', e)
            self._handle_disconnection()

    def _handle_message(self, data: Dict) -> None:
        """
        Handle incoming SSE message.

        Args:
            data: Parsed message data
        """
        self._log(f'Received message: {data}')

        # Extract connection ID if present
        if 'connection_id' in data:
            if self.connection_id != data['connection_id']:
                self._log(f"Connection ID received: {data['connection_id']}")
                self.connection_id = data['connection_id']

        # Pass to callback
        self._call_callback('on_message', data)

    def _handle_disconnection(self) -> None:
        """Handle disconnection and schedule reconnection."""
        # Always clear state and handle reconnection, even if never connected
        # This ensures reconnection works on initial connection failure
        was_connected = self.connected
        
        # Always clear state
        self.connected = False
        self.connection_id = None

        # Stop heartbeat
        self._stop_heartbeat()

        # Call disconnect callback
        self._call_callback('on_disconnect')

        # Schedule reconnection if enabled
        if self.should_reconnect:
            self._schedule_reconnection()

    def _schedule_reconnection(self) -> None:
        """Schedule reconnection with hybrid exponential backoff."""
        # Hybrid approach: Switch to slow mode after max attempts
        max_attempts = self.config.get('max_reconnect_attempts', 10)

        if self.reconnect_attempts >= max_attempts:
            # Slow reconnection mode
            interval = self.config.get('slow_reconnect_interval', 60.0)
            self._log(
                f'Max fast reconnection attempts reached, '
                f'switching to slow mode (every {interval}s)'
            )
        else:
            # Fast reconnection with exponential backoff
            self.reconnect_attempts += 1
            base_interval = self.config.get('reconnect_interval', 1.0)
            max_interval = self.config.get('max_reconnect_interval', 30.0)

            interval = min(
                base_interval * (2 ** (self.reconnect_attempts - 1)),
                max_interval
            )

            self._log(
                f'Scheduling reconnection attempt {self.reconnect_attempts}/'
                f'{max_attempts} in {interval}s'
            )

        # Schedule reconnection
        self._reconnect_timer = threading.Timer(interval, self._reconnect_attempt)
        self._reconnect_timer.name = 'ToggleCraft-Reconnect'
        self._reconnect_timer.daemon = True
        self._reconnect_timer.start()

    def _reconnect_attempt(self) -> None:
        """Attempt to reconnect."""
        if self.should_reconnect:
            self._log('Attempting reconnection...')
            self._start_connection()

    def _start_heartbeat(self) -> None:
        """Start heartbeat thread."""
        if self._heartbeat_thread and self._heartbeat_thread.is_alive():
            return

        self._heartbeat_thread = threading.Thread(
            target=self._heartbeat_loop,
            name='ToggleCraft-Heartbeat',
            daemon=True
        )
        self._heartbeat_thread.start()

        heartbeat_interval = self.config.get('heartbeat_interval', 300)  # 5 minutes
        self._log(f'Heartbeat started (interval: {heartbeat_interval}s with 0-30s jitter)')

    def _stop_heartbeat(self) -> None:
        """Stop heartbeat thread."""
        # Thread will exit naturally when connected=False
        self._heartbeat_thread = None
        self._log('Heartbeat stopped')

    def _heartbeat_loop(self) -> None:
        """Background thread that sends periodic heartbeats."""
        heartbeat_interval = self.config.get('heartbeat_interval', 300)  # 5 minutes

        while self.connected and self.should_reconnect:
            # Wait for heartbeat interval
            time.sleep(heartbeat_interval)

            # Add 0-30s jitter to prevent thundering herd
            jitter = random.randint(0, 30)
            time.sleep(jitter)

            # Send heartbeat if still connected
            if self.connected and self.connection_id:
                self._send_heartbeat()

    def _send_heartbeat(self) -> None:
        """
        Send heartbeat via HTTP POST.

        CRITICAL: Only send when connection is actually established
        to prevent zombie connection billing.
        """
        # Double-check connection state
        if not self.connected:
            self._log('Skipping heartbeat - not connected')
            return

        if not self.connection_id:
            self._log('Skipping heartbeat - connection ID not yet received')
            return

        # CRITICAL: Check if SSE response is still active
        if not self._sse_response:
            self._log('Skipping heartbeat - SSE stream not initialized')
            return
        
        # Defensive check for raw attribute and closed state
        if not hasattr(self._sse_response, 'raw'):
            self._log('Skipping heartbeat - SSE response malformed')
            return
        
        if getattr(self._sse_response.raw, 'closed', True):
            self._log('Skipping heartbeat - SSE stream is closed')
            return

        try:
            heartbeat_domain = self.config.get('heartbeat_domain', 'https://togglecraft.io')
            heartbeat_url = f"{heartbeat_domain}/api/v1/heartbeat"

            self._log(f'Sending heartbeat to {heartbeat_url}')

            response = requests.post(
                heartbeat_url,
                headers={
                    'Content-Type': 'application/json',
                    'X-SDK-Key': self.config['sdk_key'],
                    'X-Connection-ID': self.connection_id
                },
                timeout=10
            )

            if response.ok:
                data = response.json()
                self._log(f'Heartbeat successful: {data}')
            elif response.status_code == 404:
                # Connection not found on server - reconnect
                self._log('Connection not found on server, reconnecting')
                self.disconnect()
                self.reconnect()
            else:
                self._log(f'Heartbeat failed: {response.status_code}')

        except Exception as e:
            self._log(f'Heartbeat request failed: {e}')
            # Don't disconnect on heartbeat failure - might be temporary

    def _call_callback(self, callback_name: str, *args) -> None:
        """Safely call a callback."""
        callback = self.callbacks.get(callback_name)
        if callback:
            try:
                callback(*args)
            except Exception as e:
                self._log(f'Error in {callback_name} callback: {e}')

    def _log(self, message: str) -> None:
        """Log debug message if debug is enabled."""
        if self.config.get('debug', False):
            # Sanitize message to prevent SDK key leakage
            sanitized_message = self._sanitize_log_message(message)
            self.logger.debug(sanitized_message)
    
    def _sanitize_log_message(self, message: str) -> str:
        """Remove sensitive data like SDK keys from log messages."""
        sdk_key = self.config.get('sdk_key', '')
        
        # Mask SDK key if it appears in message
        if sdk_key and sdk_key in message:
            message = message.replace(sdk_key, '***')
        
        # Mask SDK key in URLs (sdk_key=xxx pattern)
        message = re.sub(r'sdk_key=[^&\s]+', 'sdk_key=***', message)
        
        return message
