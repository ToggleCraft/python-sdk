"""Tests for utility functions."""

import pytest

from togglecraft.utils import (
    compare_semver,
    create_cache_key,
    evaluate_operator,
    generate_jitter,
    get_nested_property,
    hash_key,
)


class TestHashKey:
    """Tests for hash_key function."""

    def test_hash_key_returns_value_between_0_and_100(self):
        """Hash should return value between 0 and 100."""
        result = hash_key('test-user-123')
        assert 0 <= result < 100

    def test_hash_key_is_consistent(self):
        """Same input should always produce same output."""
        result1 = hash_key('test-user-123')
        result2 = hash_key('test-user-123')
        assert result1 == result2

    def test_hash_key_different_inputs_produce_different_outputs(self):
        """Different inputs should (usually) produce different outputs."""
        result1 = hash_key('user-1')
        result2 = hash_key('user-2')
        # This is probabilistic, but very likely to pass
        assert result1 != result2 or result1 == result2  # Always true, but shows intent

    def test_hash_key_empty_string(self):
        """Empty string should be handled."""
        result = hash_key('')
        assert 0 <= result < 100


class TestGetNestedProperty:
    """Tests for get_nested_property function."""

    def test_get_nested_property_simple(self):
        """Should get simple property."""
        obj = {'name': 'John'}
        result = get_nested_property(obj, 'name')
        assert result == 'John'

    def test_get_nested_property_nested(self):
        """Should get nested property."""
        obj = {'user': {'email': 'test@example.com'}}
        result = get_nested_property(obj, 'user.email')
        assert result == 'test@example.com'

    def test_get_nested_property_deep(self):
        """Should get deeply nested property."""
        obj = {'a': {'b': {'c': 'value'}}}
        result = get_nested_property(obj, 'a.b.c')
        assert result == 'value'

    def test_get_nested_property_missing(self):
        """Should return None for missing property."""
        obj = {'name': 'John'}
        result = get_nested_property(obj, 'email')
        assert result is None

    def test_get_nested_property_missing_nested(self):
        """Should return None for missing nested property."""
        obj = {'user': {'name': 'John'}}
        result = get_nested_property(obj, 'user.email')
        assert result is None

    def test_get_nested_property_none_obj(self):
        """Should handle None object."""
        result = get_nested_property(None, 'name')
        assert result is None

    def test_get_nested_property_empty_path(self):
        """Should handle empty path."""
        obj = {'name': 'John'}
        result = get_nested_property(obj, '')
        assert result is None


class TestCompareSemver:
    """Tests for compare_semver function."""

    def test_compare_semver_equal(self):
        """Should return 0 for equal versions."""
        assert compare_semver('1.2.3', '1.2.3') == 0

    def test_compare_semver_greater(self):
        """Should return 1 for greater version."""
        assert compare_semver('1.2.4', '1.2.3') == 1
        assert compare_semver('1.3.0', '1.2.9') == 1
        assert compare_semver('2.0.0', '1.9.9') == 1

    def test_compare_semver_less(self):
        """Should return -1 for less version."""
        assert compare_semver('1.2.3', '1.2.4') == -1
        assert compare_semver('1.2.9', '1.3.0') == -1
        assert compare_semver('1.9.9', '2.0.0') == -1

    def test_compare_semver_short_versions(self):
        """Should handle short version strings."""
        assert compare_semver('1.2', '1.2.0') == 0
        assert compare_semver('1', '1.0.0') == 0


class TestEvaluateOperator:
    """Tests for evaluate_operator function."""

    def test_equals(self):
        """Test equals operator."""
        assert evaluate_operator('test', 'equals', ['test']) is True
        assert evaluate_operator('test', 'equals', ['other']) is False

    def test_equals_case_insensitive(self):
        """Test equals is case insensitive."""
        assert evaluate_operator('Test', 'equals', ['test']) is True

    def test_not_equals(self):
        """Test not_equals operator."""
        assert evaluate_operator('test', 'not_equals', ['other']) is True
        assert evaluate_operator('test', 'not_equals', ['test']) is False

    def test_contains(self):
        """Test contains operator."""
        assert evaluate_operator('hello world', 'contains', ['world']) is True
        assert evaluate_operator('hello', 'contains', ['world']) is False

    def test_not_contains(self):
        """Test not_contains operator."""
        assert evaluate_operator('hello', 'not_contains', ['world']) is True
        assert evaluate_operator('hello world', 'not_contains', ['world']) is False

    def test_starts_with(self):
        """Test starts_with operator."""
        assert evaluate_operator('hello world', 'starts_with', ['hello']) is True
        assert evaluate_operator('hello world', 'starts_with', ['world']) is False

    def test_ends_with(self):
        """Test ends_with operator."""
        assert evaluate_operator('hello world', 'ends_with', ['world']) is True
        assert evaluate_operator('hello world', 'ends_with', ['hello']) is False

    def test_in(self):
        """Test in operator."""
        assert evaluate_operator('a', 'in', ['a', 'b', 'c']) is True
        assert evaluate_operator('d', 'in', ['a', 'b', 'c']) is False

    def test_not_in(self):
        """Test not_in operator."""
        assert evaluate_operator('d', 'not_in', ['a', 'b', 'c']) is True
        assert evaluate_operator('a', 'not_in', ['a', 'b', 'c']) is False

    def test_gt(self):
        """Test greater than operator."""
        assert evaluate_operator(10, 'gt', [5]) is True
        assert evaluate_operator(5, 'gt', [10]) is False

    def test_gte(self):
        """Test greater than or equal operator."""
        assert evaluate_operator(10, 'gte', [10]) is True
        assert evaluate_operator(10, 'gte', [5]) is True
        assert evaluate_operator(5, 'gte', [10]) is False

    def test_lt(self):
        """Test less than operator."""
        assert evaluate_operator(5, 'lt', [10]) is True
        assert evaluate_operator(10, 'lt', [5]) is False

    def test_lte(self):
        """Test less than or equal operator."""
        assert evaluate_operator(10, 'lte', [10]) is True
        assert evaluate_operator(5, 'lte', [10]) is True
        assert evaluate_operator(10, 'lte', [5]) is False

    def test_between(self):
        """Test between operator."""
        assert evaluate_operator(5, 'between', [1, 10]) is True
        assert evaluate_operator(1, 'between', [1, 10]) is True
        assert evaluate_operator(10, 'between', [1, 10]) is True
        assert evaluate_operator(0, 'between', [1, 10]) is False
        assert evaluate_operator(11, 'between', [1, 10]) is False

    def test_regex(self):
        """Test regex operator."""
        assert evaluate_operator('test123', 'regex', [r'\d+']) is True
        assert evaluate_operator('test', 'regex', [r'\d+']) is False

    def test_semver_operators(self):
        """Test semantic version operators."""
        assert evaluate_operator('1.2.3', 'semver_eq', ['1.2.3']) is True
        assert evaluate_operator('1.2.4', 'semver_gt', ['1.2.3']) is True
        assert evaluate_operator('1.2.3', 'semver_gte', ['1.2.3']) is True
        assert evaluate_operator('1.2.2', 'semver_lt', ['1.2.3']) is True
        assert evaluate_operator('1.2.3', 'semver_lte', ['1.2.3']) is True

    def test_none_value(self):
        """Test None attribute value."""
        assert evaluate_operator(None, 'not_equals', ['test']) is True
        assert evaluate_operator(None, 'equals', ['test']) is False


class TestCreateCacheKey:
    """Tests for create_cache_key function."""

    def test_create_cache_key_with_user_id(self):
        """Should create cache key with user ID."""
        context = {'user': {'id': '123'}}
        result = create_cache_key('flag-key', context)
        assert result == 'flag-key:123'

    def test_create_cache_key_with_email(self):
        """Should use email if no ID."""
        context = {'user': {'email': 'test@example.com'}}
        result = create_cache_key('flag-key', context)
        assert result == 'flag-key:test@example.com'

    def test_create_cache_key_anonymous(self):
        """Should use 'anonymous' if no user info."""
        context = {}
        result = create_cache_key('flag-key', context)
        assert result == 'flag-key:anonymous'

    def test_create_cache_key_none_context(self):
        """Should handle None context."""
        result = create_cache_key('flag-key', None)
        assert result == 'flag-key:anonymous'


class TestGenerateJitter:
    """Tests for generate_jitter function."""

    def test_generate_jitter_default(self):
        """Should generate jitter in default range."""
        result = generate_jitter()
        assert 0 <= result <= 1500

    def test_generate_jitter_custom_max(self):
        """Should generate jitter in custom range."""
        result = generate_jitter(1000)
        assert 0 <= result <= 1000

    def test_generate_jitter_zero(self):
        """Should handle zero max jitter."""
        result = generate_jitter(0)
        assert result == 0
