"""
ToggleCraft Python SDK

A lightweight, real-time feature flag SDK for Python applications.
"""

from .cache import Cache
from .client import ToggleCraftClient
from .connection_pool import ConnectionPool
from .evaluator import Evaluator
from .sse_connection import SSEConnection
from .shared_sse_connection import SharedSSEConnection
from .version import __version__

__all__ = [
    'ToggleCraftClient',
    'Cache',
    'Evaluator',
    'SSEConnection',
    'SharedSSEConnection',
    'ConnectionPool',
    '__version__',
]

# Default export for convenience
Client = ToggleCraftClient
