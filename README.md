# ToggleCraft Python SDK

A lightweight, real-time feature flag SDK for Python applications. Thread-safe, production-ready, and built for modern Python.

## Why ToggleCraft?

- 🚀 **Real-time Updates** - Instant flag changes via Server-Sent Events
- 🧵 **Thread-Safe** - Built for multi-threaded environments (Gunicorn, Celery, etc.)
- 💾 **Smart Caching** - Works offline with memory or Redis support
- 🔒 **Production Ready** - Comprehensive test coverage and battle-tested
- 🌐 **Universal** - Works with Django, Flask, FastAPI, and standalone Python
- ♻️ **Auto-reconnection** - Resilient connection handling with exponential backoff

## Installation

```bash
pip install togglecraft

# Or with Redis support
pip install togglecraft[redis]
```

## Quick Start

### Basic Usage

```python
from togglecraft import ToggleCraftClient

# Initialize client
client = ToggleCraftClient(sdk_key='your-sdk-key')

# Connect and wait for flags
client.connect()
client.wait_for_ready()

# Use your flags
if client.is_enabled('dark-mode', {'user': {'id': '123'}}):
    enable_dark_mode()
```

### Context Manager Pattern

```python
from togglecraft import ToggleCraftClient

with ToggleCraftClient(sdk_key='your-sdk-key') as client:
    client.wait_for_ready()

    if client.is_enabled('new-feature'):
        use_new_feature()
# Automatically cleaned up
```

## Basic Usage

### Boolean Flags

Simple on/off feature toggles:

```python
if client.is_enabled('dark-mode', {'user': {'id': '123'}}):
    enable_dark_mode()
```

### Multivariate Flags

A/B/n testing with multiple variants:

```python
variant = client.get_variant('checkout-flow', {'user': {'id': '123'}})

if variant == 'one-page':
    render_one_page_checkout()
elif variant == 'multi-step':
    render_multi_step_checkout()
else:
    render_default_checkout()
```

### Percentage Rollouts

Gradual feature rollouts:

```python
if client.is_in_percentage('new-algorithm', {'user': {'id': '123'}}):
    use_new_algorithm()
else:
    use_legacy_algorithm()
```

## Configuration

```python
client = ToggleCraftClient(
    # Required
    sdk_key='your-sdk-key',

    # Optional - Common settings
    enable_cache=True,
    cache_adapter='memory',  # 'memory' or 'redis'
    cache_ttl=300,           # seconds
    debug=False
)
```

**Need more control?** See [Advanced Configuration](#advanced-configuration)

## Evaluation Context

The context object provides data for targeting rules:

```python
context = {
    'user': {
        'id': 'user-123',           # Required for consistent evaluation
        'email': 'user@example.com',
        'plan': 'premium',
        # Add any custom attributes
        'role': 'admin',
        'company_id': 'acme-corp'
    },
    'request': {
        'ip': '192.168.1.1',
        'country': 'US'
    },
    'device': {
        'type': 'mobile',
        'os': 'iOS'
    }
}

client.is_enabled('premium-feature', context)
```

You can add any custom properties - the SDK evaluates all attributes using dot notation (e.g., `user.role`, `request.country`).

## Framework Integration

### Django

```python
# settings.py
from togglecraft import ToggleCraftClient

TOGGLECRAFT_CLIENT = ToggleCraftClient(
    sdk_key=os.environ['TOGGLECRAFT_SDK_KEY'],
    logger=logging.getLogger('togglecraft')
)
TOGGLECRAFT_CLIENT.connect()

# views.py
from django.conf import settings

def dashboard_view(request):
    client = settings.TOGGLECRAFT_CLIENT

    if client.is_enabled('premium-dashboard', {'user': {'id': str(request.user.id)}}):
        return render(request, 'premium_dashboard.html')
    else:
        return render(request, 'standard_dashboard.html')
```

[Full Django Integration Example →](examples/django_integration.py)

### Flask

```python
from flask import Flask, g
from togglecraft import ToggleCraftClient

app = Flask(__name__)

togglecraft_client = ToggleCraftClient(sdk_key=app.config['TOGGLECRAFT_SDK_KEY'])
togglecraft_client.connect()

@app.before_request
def before_request():
    g.togglecraft = togglecraft_client

@app.route('/dashboard')
def dashboard():
    if g.togglecraft.is_enabled('new-dashboard', {'user': {'id': session['user_id']}}):
        return render_template('new_dashboard.html')
    else:
        return render_template('old_dashboard.html')
```

[Full Flask Integration Example →](examples/flask_integration.py)

## Event Handling

Listen for real-time updates:

```python
# Flags are ready
client.on('ready', lambda: print('Client ready!'))

# Flags updated in real-time
client.on('flags_updated', lambda flags: print(f'Flags updated: {len(flags)}'))

# Connection lost
client.on('disconnected', lambda: print('Disconnected - using cached flags'))

# Error occurred
client.on('error', lambda error: print(f'Error: {error}'))
```

## Error Handling

Always provide default values and handle errors gracefully:

```python
# Safe evaluation with defaults
is_enabled = client.is_enabled('feature', context, default=False)
# Returns False if flag doesn't exist or on error

# Handle connection errors
try:
    client.connect()
except Exception as e:
    print(f'Failed to connect: {e}')
    # App still works with cached values or defaults
```

## Best Practices

1. **Initialize Once** - Create a single client instance and reuse it
2. **Always Provide Context** - Include at least `user.id` for consistent evaluation
3. **Use Default Values** - Handle missing flags gracefully
4. **Clean Up on Shutdown** - Call `client.destroy()` when closing

```python
# On application shutdown
import atexit
atexit.register(client.destroy)
```

## API Reference

**Core Methods:**
- `is_enabled(flag_key, context=None, default=False)` - Check boolean flags
- `get_variant(flag_key, context=None, default=None)` - Get multivariate variant
- `is_in_percentage(flag_key, context=None, default=False)` - Check percentage rollout
- `get_percentage(flag_key)` - Get current percentage value

**Connection:**
- `connect()` - Connect to SSE server
- `disconnect()` - Disconnect from server
- `is_ready()` - Check if client has flags loaded
- `is_connected()` - Check if connected to SSE
- `wait_for_ready(timeout=5.0)` - Wait for client to be ready

**Metadata:**
- `get_all_flag_keys()` - Get list of all flag keys
- `get_flag_metadata(flag_key)` - Get flag metadata
- `has_flag(flag_key)` - Check if flag exists

**Event Listeners:**
- `on(event, callback)` - Add event listener
- `once(event, callback)` - Add one-time listener
- `off(event, callback=None)` - Remove listener

**Lifecycle:**
- `destroy()` - Clean up resources

## Advanced Configuration

Full configuration options:

```python
client = ToggleCraftClient(
    # Required
    sdk_key='your-sdk-key',

    # Connection
    url='https://sse.togglecraft.io',
    api_domain='https://togglecraft.io',
    heartbeat_domain='https://togglecraft.io',
    share_connection=True,
    connection_pool_key=None,  # Custom pool key

    # Reconnection
    reconnect_interval=1.0,           # seconds
    max_reconnect_interval=30.0,
    max_reconnect_attempts=10,
    slow_reconnect_interval=60.0,

    # Caching
    enable_cache=True,
    cache_adapter='memory',  # 'memory' or 'redis'
    cache_ttl=300,           # seconds
    redis_client=None,       # Required if cache_adapter='redis'

    # Rollout Stages
    enable_rollout_stage_polling=True,
    rollout_stage_check_interval=60,  # seconds

    # Jitter
    fetch_jitter=1500,  # milliseconds

    # Logging
    debug=False,
    logger=None  # Optional logging.Logger instance
)
```

### Redis Cache Adapter

```python
import redis
from togglecraft import ToggleCraftClient

redis_client = redis.Redis(host='localhost', port=6379, db=0)

client = ToggleCraftClient(
    sdk_key='your-sdk-key',
    cache_adapter='redis',
    redis_client=redis_client
)
```

### Connection Pooling

By default, multiple SDK instances with the same `sdk_key` share a single SSE connection. Disable this for dedicated connections:

```python
client = ToggleCraftClient(
    sdk_key='your-sdk-key',
    share_connection=False  # Dedicated connection
)
```

## Examples

Check out the `examples/` directory for:
- **basic_usage.py** - Complete Python integration
- **django_integration.py** - Django middleware, template tags, management commands
- **flask_integration.py** - Flask blueprints, decorators, template functions

## Troubleshooting

**Client not connecting?**
- Verify your SDK key is correct
- Check that you called `connect()` before using the client
- Ensure your firewall allows connections to `sse.togglecraft.io`

**Flags not updating?**
- Verify the SSE connection is established (`client.is_connected()`)
- Check the logs for error messages
- Enable debug mode: `debug=True`

**Import errors?**
- Ensure you've installed dependencies: `pip install requests sseclient-py`
- For Node.js-style SSE, install: `pip install sseclient-py`

## Requirements

- **Python 3.8+**
- **Dependencies:**
  - `requests>=2.31.0` - HTTP client for API requests
  - `sseclient-py>=1.8.0` - SSE (EventSource) client

## Thread Safety

This SDK is fully thread-safe and production-ready for:
- **Gunicorn** - Multi-worker WSGI server
- **uWSGI** - Multi-threaded/multi-process server
- **Celery** - Distributed task queue
- **Any multi-threaded Python environment**

All critical sections use proper locking (`threading.Lock`, `threading.Event`) for thread safety.

## Documentation

- [Examples](examples/) - Complete integration examples
- [Python SDK Plan](../../python_sdk_plan.md) - Detailed implementation plan

## License

MIT

## Contributing

Contributions are welcome! Please open an issue or submit a pull request on GitHub.

## Support

- **Documentation:** [GitHub Repository](https://github.com/togglecraft/python-sdk)
- **Issues:** [GitHub Issues](https://github.com/togglecraft/python-sdk/issues)
- **Security:** See [SECURITY.md](SECURITY.md) for reporting vulnerabilities
