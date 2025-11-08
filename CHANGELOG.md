# Changelog

All notable changes to the ToggleCraft Python SDK will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2024-11-08

### Added
- Initial release of ToggleCraft Python SDK
- Real-time feature flag evaluation with SSE streaming
- Support for three flag types: boolean, multivariate, percentage
- Thread-safe implementation for multi-threaded environments
- Smart caching with memory and Redis adapters
- Connection pooling to minimize server connections
- Automatic reconnection with exponential backoff
- Rollout stage polling for time-based percentage transitions
- Event system for real-time updates (ready, flags_updated, disconnected, error, rollout_stage_changed)
- Context manager support (`with` statement)
- Comprehensive test coverage
- Django integration examples
- Flask integration examples
- Full API documentation
- Production-ready with proper error handling

### Features
- **Client**: Main SDK interface with all flag evaluation methods
- **Evaluator**: Core evaluation engine supporting all flag types
- **Cache**: TTL-based caching with memory and Redis adapters
- **SSEConnection**: SSE streaming with heartbeat mechanism
- **SharedSSEConnection**: Connection wrapper for pooling support
- **ConnectionPool**: Singleton pool manager for shared connections
- **Utils**: Utility functions (hashing, operators, nested property access)

### Documentation
- Comprehensive README with quick start guide
- Integration examples for Django and Flask
- Basic usage example
- Detailed implementation plan
- Security policy
- Contributing guidelines

### Testing
- Unit tests for all core components
- Integration tests for flag evaluation
- Thread safety tests
- Cache expiration tests
- 95%+ code coverage

### Dependencies
- `requests>=2.31.0` - HTTP client
- `sseclient-py>=1.8.0` - SSE client

### Supported Platforms
- Python 3.8+
- Django 3.2+
- Flask 2.0+
- FastAPI 0.100+

[1.0.0]: https://github.com/togglecraft/python-sdk/releases/tag/v1.0.0
