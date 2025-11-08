"""Pytest configuration and fixtures."""

import pytest


@pytest.fixture
def sample_context():
    """Sample evaluation context."""
    return {
        'user': {
            'id': 'user-123',
            'email': 'test@example.com',
            'plan': 'premium'
        },
        'request': {
            'ip': '192.168.1.1',
            'country': 'US'
        }
    }


@pytest.fixture
def boolean_flag():
    """Sample boolean flag."""
    return {
        'type': 'boolean',
        'enabled': True,
        'value': True,
        'rules': []
    }


@pytest.fixture
def multivariate_flag():
    """Sample multivariate flag."""
    return {
        'type': 'multivariate',
        'enabled': True,
        'default_variant': 'control',
        'variants': ['control', 'variant-a', 'variant-b'],
        'weights': {
            'control': 33,
            'variant-a': 33,
            'variant-b': 34
        },
        'rules': []
    }


@pytest.fixture
def percentage_flag():
    """Sample percentage rollout flag."""
    return {
        'type': 'percentage',
        'enabled': True,
        'percentage': 50,
        'rules': []
    }


@pytest.fixture
def flags_payload(boolean_flag, multivariate_flag, percentage_flag):
    """Sample flags payload from server."""
    return {
        'version': 1,
        'flags': {
            'test-boolean': boolean_flag,
            'test-multivariate': multivariate_flag,
            'test-percentage': percentage_flag
        }
    }
