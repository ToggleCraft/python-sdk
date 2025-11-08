"""Utility functions for ToggleCraft Python SDK."""

import re
from typing import Any, Dict, List, Optional


def hash_key(key: str) -> int:
    """
    Consistent hash function for percentage rollouts.

    CRITICAL: This must match JavaScript and Ruby implementations exactly!

    Returns a value between 0 and 100 for consistent percentage distribution.

    Args:
        key: The key to hash (typically "flag_key:user_id")

    Returns:
        Integer between 0 and 100
    """
    hash_val = 0
    for char in key:
        hash_val = ((hash_val << 5) - hash_val) + ord(char)
        hash_val &= 0xFFFFFFFF  # Convert to 32-bit integer (Python uses arbitrary precision)

    # Ensure we handle potential overflow by converting to signed 32-bit
    if hash_val >= 0x80000000:
        hash_val -= 0x100000000

    return abs(hash_val) % 100


def get_nested_property(obj: Dict, path: str) -> Any:
    """
    Deep get a nested property from a dictionary using dot notation.

    Args:
        obj: The dictionary to query
        path: The path to the property (e.g., "user.email")

    Returns:
        The value at the path or None

    Example:
        >>> get_nested_property({'user': {'email': 'test@example.com'}}, 'user.email')
        'test@example.com'
    """
    if not obj or not path:
        return None

    keys = path.split('.')
    current = obj

    for key in keys:
        if current is None:
            return None

        if isinstance(current, dict):
            current = current.get(key)
        else:
            return None

    return current


def compare_semver(version1: str, version2: str) -> int:
    """
    Compare semantic versions.

    Args:
        version1: First version string (e.g., "1.2.3")
        version2: Second version string (e.g., "1.3.0")

    Returns:
        -1 if version1 < version2
         0 if version1 == version2
         1 if version1 > version2
    """
    def parse_version(version: str) -> List[int]:
        """Parse version string into list of integers."""
        parts = version.split('.')
        return [int(p) for p in parts[:3]] + [0] * (3 - len(parts))

    v1_parts = parse_version(str(version1))
    v2_parts = parse_version(str(version2))

    for i in range(3):
        if v1_parts[i] > v2_parts[i]:
            return 1
        if v1_parts[i] < v2_parts[i]:
            return -1

    return 0


def evaluate_operator(attribute_value: Any, operator: str, condition_values: List[Any]) -> bool:
    """
    Evaluate a condition operator.

    Supports 14 different operators for flexible targeting rules.

    Args:
        attribute_value: The actual value from context
        operator: The operator to use
        condition_values: The values to compare against

    Returns:
        True if condition passes, False otherwise
    """
    # Handle None values
    if attribute_value is None:
        return operator in ['not_equals', 'not_in']

    if not condition_values:
        return False

    first_value = condition_values[0]

    # Convert to strings for string comparisons (case-insensitive)
    attr_str = str(attribute_value).lower()
    value_str = str(first_value).lower()

    if operator == 'equals':
        return attr_str == value_str

    elif operator == 'not_equals':
        return attr_str != value_str

    elif operator == 'contains':
        return value_str in attr_str

    elif operator == 'not_contains':
        return value_str not in attr_str

    elif operator == 'starts_with':
        return attr_str.startswith(value_str)

    elif operator == 'ends_with':
        return attr_str.endswith(value_str)

    elif operator == 'in':
        return any(str(v).lower() == attr_str for v in condition_values)

    elif operator == 'not_in':
        return all(str(v).lower() != attr_str for v in condition_values)

    elif operator == 'gt':
        try:
            return float(attribute_value) > float(first_value)
        except (ValueError, TypeError):
            return False

    elif operator == 'gte':
        try:
            return float(attribute_value) >= float(first_value)
        except (ValueError, TypeError):
            return False

    elif operator == 'lt':
        try:
            return float(attribute_value) < float(first_value)
        except (ValueError, TypeError):
            return False

    elif operator == 'lte':
        try:
            return float(attribute_value) <= float(first_value)
        except (ValueError, TypeError):
            return False

    elif operator == 'between':
        if len(condition_values) < 2:
            return False
        try:
            num = float(attribute_value)
            return float(condition_values[0]) <= num <= float(condition_values[1])
        except (ValueError, TypeError):
            return False

    elif operator == 'regex':
        try:
            pattern = re.compile(str(first_value))
            return bool(pattern.search(str(attribute_value)))
        except re.error:
            return False

    elif operator == 'semver_eq':
        return compare_semver(str(attribute_value), str(first_value)) == 0

    elif operator == 'semver_gt':
        return compare_semver(str(attribute_value), str(first_value)) > 0

    elif operator == 'semver_gte':
        return compare_semver(str(attribute_value), str(first_value)) >= 0

    elif operator == 'semver_lt':
        return compare_semver(str(attribute_value), str(first_value)) < 0

    elif operator == 'semver_lte':
        return compare_semver(str(attribute_value), str(first_value)) <= 0

    else:
        # Unknown operator
        return False


def create_cache_key(flag_key: str, context: Optional[Dict] = None) -> str:
    """
    Create a unique cache key for flag evaluation.

    Args:
        flag_key: The flag identifier
        context: The evaluation context

    Returns:
        Unique cache key string
    """
    if not context:
        return f"{flag_key}:anonymous"

    user_id = (
        get_nested_property(context, 'user.id') or
        get_nested_property(context, 'user.email') or
        'anonymous'
    )

    return f"{flag_key}:{user_id}"


def generate_jitter(max_jitter_ms: int = 1500) -> int:
    """
    Generate random jitter to prevent thundering herd.

    When many clients receive a version update simultaneously, jitter ensures
    they don't all fetch the new version at exactly the same time.

    Args:
        max_jitter_ms: Maximum jitter in milliseconds

    Returns:
        Random delay between 0 and max_jitter_ms
    """
    import random
    return random.randint(0, max_jitter_ms)
