"""Flag evaluation engine for ToggleCraft Python SDK."""

import threading
from datetime import datetime
from typing import Any, Dict, List, Optional
import uuid

from .utils import evaluate_operator, get_nested_property, hash_key


class Evaluator:
    """
    Evaluates feature flags based on rules and context.

    Supports three flag types:
    - Boolean: Simple on/off toggles
    - Multivariate: A/B/n testing with variants
    - Percentage: Gradual rollouts with consistent hashing
    """

    def __init__(self):
        """Initialize the evaluator."""
        self._flags: Dict[str, Dict] = {}
        self._lock = threading.Lock()

    def update_flags(self, flags: Dict[str, Dict]) -> None:
        """
        Update the flags data.

        Args:
            flags: Dictionary of flag_key -> flag_data
        """
        with self._lock:
            self._flags = flags or {}

    def evaluate_boolean(
        self,
        flag_key: str,
        context: Optional[Dict] = None,
        default: bool = False
    ) -> bool:
        """
        Evaluate a boolean feature flag.

        Evaluation flow:
        1. Check if flag exists → return default
        2. Check if flag enabled → return False
        3. Evaluate targeting rules in order → return rule.value if match
        4. Return flag.value (default value)

        Args:
            flag_key: The flag identifier
            context: Evaluation context with user/request/device data
            default: Default value if flag doesn't exist

        Returns:
            True if flag is enabled, False otherwise
        """
        context = context or {}

        with self._lock:
            flag = self._flags.get(flag_key)

        # Flag doesn't exist
        if not flag:
            return default

        # Flag is not a boolean type
        if flag.get('type') != 'boolean':
            return default

        # Flag is disabled
        if not flag.get('enabled', False):
            return False

        # Evaluate targeting rules
        rules = flag.get('rules', [])
        if rules:
            for rule in rules:
                if self._evaluate_rule(rule, context):
                    return rule.get('value', flag.get('value', default))

        # Return default flag value
        return flag.get('value', default)

    def evaluate_multivariate(
        self,
        flag_key: str,
        context: Optional[Dict] = None,
        default: Optional[str] = None
    ) -> Optional[str]:
        """
        Evaluate a multivariate feature flag.

        Evaluation flow:
        1. Check if flag exists → return default
        2. Check if flag enabled → return default
        3. Evaluate targeting rules → return rule.variant if match
        4. Use weighted distribution if weights defined → return variant
        5. Return flag.default_variant

        Args:
            flag_key: The flag identifier
            context: Evaluation context
            default: Default variant if flag doesn't exist

        Returns:
            Variant key as string, or None if not found
        """
        context = context or {}

        with self._lock:
            flag = self._flags.get(flag_key)

        # Flag doesn't exist
        if not flag:
            return default

        # Flag is not a multivariate type
        if flag.get('type') != 'multivariate':
            return default

        # Flag is disabled
        if not flag.get('enabled', False):
            return default

        # Evaluate targeting rules
        rules = flag.get('rules', [])
        if rules:
            for rule in rules:
                if self._evaluate_rule(rule, context):
                    return rule.get('variant') or flag.get('default_variant') or default

        # Use weighted distribution if weights are defined
        weights = flag.get('weights', {})
        if weights:
            variant = self._select_variant_by_weight(flag_key, weights, context)
            if variant:
                return variant

        # Return default variant
        return flag.get('default_variant') or default

    def evaluate_percentage(
        self,
        flag_key: str,
        context: Optional[Dict] = None,
        default: bool = False
    ) -> bool:
        """
        Evaluate a percentage rollout flag.

        Evaluation flow:
        1. Check if flag exists → return default
        2. Check if flag enabled → return False
        3. Evaluate targeting rules → return rule.enabled if match
        4. Get current percentage (considering rollout stages)
        5. If percentage <= 0 → return False
        6. If percentage >= 100 → return True
        7. Hash user ID consistently → return hash < percentage

        Args:
            flag_key: The flag identifier
            context: Evaluation context (user.id required for consistency)
            default: Default value if flag doesn't exist

        Returns:
            True if user is in percentage, False otherwise
        """
        context = context or {}

        with self._lock:
            flag = self._flags.get(flag_key)

        # Flag doesn't exist
        if not flag:
            return default

        # Flag is not a percentage type
        if flag.get('type') != 'percentage':
            return default

        # Flag is disabled
        if not flag.get('enabled', False):
            return False

        # Evaluate targeting rules first
        rules = flag.get('rules', [])
        if rules:
            for rule in rules:
                if self._evaluate_rule(rule, context):
                    # Return rule.enabled if specified, otherwise True
                    return rule.get('enabled', True)

        # Get current percentage (considering rollout stages)
        percentage = self.get_current_percentage_for_flag(flag)

        # Check percentage boundaries
        if percentage <= 0:
            return False
        if percentage >= 100:
            return True

        # Use consistent hashing based on user ID
        user_id = (
            get_nested_property(context, 'user.id') or
            get_nested_property(context, 'user.email') or
            str(uuid.uuid4())
        )

        hash_value = hash_key(f"{flag_key}:{user_id}")
        return hash_value < percentage

    def get_current_percentage_for_flag(self, flag: Dict) -> int:
        """
        Calculate the current percentage for a flag based on rollout stages.

        Rollout stages allow time-based percentage transitions.

        Args:
            flag: The percentage flag object

        Returns:
            The current percentage to use
        """
        # If no rollout stages, use base percentage
        rollout_stages = flag.get('rollout_stages', [])
        if not rollout_stages:
            return flag.get('percentage', 0)

        now = datetime.utcnow()
        active_stage = None
        latest_start_time = None

        # Find the most recent active stage
        for stage in rollout_stages:
            try:
                start_at = datetime.fromisoformat(stage['start_at'].replace('Z', '+00:00'))
                end_at = None
                if stage.get('end_at'):
                    end_at = datetime.fromisoformat(stage['end_at'].replace('Z', '+00:00'))

                # Check if stage is currently active
                is_active = start_at <= now and (end_at is None or end_at > now)

                if is_active and (latest_start_time is None or start_at > latest_start_time):
                    active_stage = stage
                    latest_start_time = start_at

            except (ValueError, KeyError):
                # Invalid stage format, skip it
                continue

        # Return active stage percentage, or fall back to base percentage
        if active_stage:
            return active_stage.get('percentage', flag.get('percentage', 0))

        return flag.get('percentage', 0)

    def get_percentage(self, flag_key: str) -> Optional[int]:
        """
        Get the current percentage value of a flag.

        Args:
            flag_key: The flag identifier

        Returns:
            Current percentage (0-100) or None if not a percentage flag
        """
        with self._lock:
            flag = self._flags.get(flag_key)

        if not flag or flag.get('type') != 'percentage':
            return None

        return self.get_current_percentage_for_flag(flag)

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
        with self._lock:
            flag = self._flags.get(flag_key)

        if not flag:
            return default

        flag_type = flag.get('type')

        if flag_type == 'boolean':
            return self.evaluate_boolean(flag_key, context, default)
        elif flag_type == 'multivariate':
            return self.evaluate_multivariate(flag_key, context, default)
        elif flag_type == 'percentage':
            return self.evaluate_percentage(flag_key, context, default)
        else:
            return default

    def has_flag(self, flag_key: str) -> bool:
        """
        Check if a flag exists.

        Args:
            flag_key: The flag identifier

        Returns:
            True if flag exists, False otherwise
        """
        with self._lock:
            return flag_key in self._flags

    def get_flag_keys(self) -> List[str]:
        """
        Get all flag keys.

        Returns:
            List of flag keys
        """
        with self._lock:
            return list(self._flags.keys())

    def get_flag_metadata(self, flag_key: str) -> Optional[Dict]:
        """
        Get flag metadata.

        Args:
            flag_key: The flag identifier

        Returns:
            Flag metadata dictionary or None
        """
        with self._lock:
            flag = self._flags.get(flag_key)

        if not flag:
            return None

        metadata = {
            'type': flag.get('type'),
            'enabled': flag.get('enabled', False)
        }

        flag_type = flag.get('type')

        if flag_type == 'multivariate':
            metadata['variants'] = flag.get('variants', [])
            metadata['default_variant'] = flag.get('default_variant')
        elif flag_type == 'percentage':
            metadata['percentage'] = flag.get('percentage', 0)

        return metadata

    def _evaluate_rule(self, rule: Dict, context: Dict) -> bool:
        """
        Evaluate a single rule.

        Rules contain conditions that must be evaluated with AND/OR logic.

        Args:
            rule: The rule to evaluate
            context: The evaluation context

        Returns:
            True if rule matches, False otherwise
        """
        conditions = rule.get('conditions', [])
        if not conditions:
            return False

        result = None
        previous_combinator = None

        for condition in conditions:
            condition_result = self._evaluate_condition(condition, context)

            if result is None:
                result = condition_result
            else:
                # Apply combinator logic
                combinator = previous_combinator or 'AND'
                if combinator == 'OR':
                    result = result or condition_result
                else:  # AND
                    result = result and condition_result

            previous_combinator = condition.get('combinator', 'AND')

            # Early exit for AND conditions
            if not result and previous_combinator == 'AND':
                return False

            # Early exit for OR conditions
            if result and previous_combinator == 'OR':
                return True

        return result or False

    def _evaluate_condition(self, condition: Dict, context: Dict) -> bool:
        """
        Evaluate a single condition.

        Args:
            condition: The condition to evaluate
            context: The evaluation context

        Returns:
            True if condition passes, False otherwise
        """
        attribute = condition.get('attribute')
        operator = condition.get('operator')
        values = condition.get('values', [])

        if not attribute or not operator:
            return False

        attribute_value = get_nested_property(context, attribute)
        return evaluate_operator(attribute_value, operator, values)

    def _select_variant_by_weight(
        self,
        flag_key: str,
        weights: Dict[str, int],
        context: Dict
    ) -> Optional[str]:
        """
        Select a variant based on weights using consistent hashing.

        Args:
            flag_key: The flag identifier
            weights: Dictionary of variant -> weight
            context: The evaluation context

        Returns:
            Selected variant or None
        """
        # Calculate total weight
        total_weight = sum(weights.values())
        if total_weight == 0:
            return None

        # Use consistent hashing
        user_id = (
            get_nested_property(context, 'user.id') or
            get_nested_property(context, 'user.email') or
            str(uuid.uuid4())
        )

        hash_value = hash_key(f"{flag_key}:{user_id}")
        scaled_hash = (hash_value / 100.0) * total_weight

        # Select variant based on hash
        accumulator = 0
        for variant, weight in weights.items():
            accumulator += weight
            if scaled_hash < accumulator:
                return variant

        # Fallback to last variant
        return list(weights.keys())[-1] if weights else None
