"""Tests for Evaluator class."""

import pytest

from togglecraft.evaluator import Evaluator


class TestEvaluator:
    """Tests for Evaluator class."""

    def test_initialization(self):
        """Test evaluator initialization."""
        evaluator = Evaluator()
        assert evaluator.get_flag_keys() == []

    def test_update_flags(self, boolean_flag):
        """Test updating flags."""
        evaluator = Evaluator()
        flags = {'test-flag': boolean_flag}
        evaluator.update_flags(flags)

        assert evaluator.has_flag('test-flag')
        assert 'test-flag' in evaluator.get_flag_keys()

    def test_evaluate_boolean_enabled(self, boolean_flag):
        """Test evaluating enabled boolean flag."""
        evaluator = Evaluator()
        evaluator.update_flags({'test-flag': boolean_flag})

        result = evaluator.evaluate_boolean('test-flag', {})
        assert result is True

    def test_evaluate_boolean_disabled(self, boolean_flag):
        """Test evaluating disabled boolean flag."""
        evaluator = Evaluator()
        boolean_flag['enabled'] = False
        evaluator.update_flags({'test-flag': boolean_flag})

        result = evaluator.evaluate_boolean('test-flag', {})
        assert result is False

    def test_evaluate_boolean_missing_flag(self):
        """Test evaluating non-existent boolean flag."""
        evaluator = Evaluator()
        result = evaluator.evaluate_boolean('missing-flag', {}, default=True)
        assert result is True

    def test_evaluate_boolean_with_rules(self, boolean_flag):
        """Test evaluating boolean flag with targeting rules."""
        evaluator = Evaluator()

        boolean_flag['rules'] = [
            {
                'conditions': [
                    {
                        'attribute': 'user.plan',
                        'operator': 'equals',
                        'values': ['premium']
                    }
                ],
                'value': True
            }
        ]
        evaluator.update_flags({'test-flag': boolean_flag})

        # Premium user should get True
        result = evaluator.evaluate_boolean('test-flag', {
            'user': {'plan': 'premium'}
        })
        assert result is True

        # Free user should get default flag value
        result = evaluator.evaluate_boolean('test-flag', {
            'user': {'plan': 'free'}
        })
        assert result is True  # Falls through to flag.value

    def test_evaluate_multivariate_default(self, multivariate_flag):
        """Test evaluating multivariate flag returns default variant."""
        evaluator = Evaluator()
        evaluator.update_flags({'test-flag': multivariate_flag})

        # Should return a variant (consistent for same user)
        result = evaluator.evaluate_multivariate('test-flag', {
            'user': {'id': 'user-123'}
        })
        assert result in ['control', 'variant-a', 'variant-b']

    def test_evaluate_multivariate_disabled(self, multivariate_flag):
        """Test evaluating disabled multivariate flag."""
        evaluator = Evaluator()
        multivariate_flag['enabled'] = False
        evaluator.update_flags({'test-flag': multivariate_flag})

        result = evaluator.evaluate_multivariate('test-flag', {}, default='fallback')
        assert result == 'fallback'

    def test_evaluate_multivariate_missing(self):
        """Test evaluating non-existent multivariate flag."""
        evaluator = Evaluator()
        result = evaluator.evaluate_multivariate('missing-flag', {}, default='fallback')
        assert result == 'fallback'

    def test_evaluate_percentage_in_range(self, percentage_flag):
        """Test evaluating percentage flag."""
        evaluator = Evaluator()
        percentage_flag['percentage'] = 100  # 100% should always be True
        evaluator.update_flags({'test-flag': percentage_flag})

        result = evaluator.evaluate_percentage('test-flag', {
            'user': {'id': 'user-123'}
        })
        assert result is True

    def test_evaluate_percentage_zero(self, percentage_flag):
        """Test evaluating percentage flag at 0%."""
        evaluator = Evaluator()
        percentage_flag['percentage'] = 0
        evaluator.update_flags({'test-flag': percentage_flag})

        result = evaluator.evaluate_percentage('test-flag', {
            'user': {'id': 'user-123'}
        })
        assert result is False

    def test_evaluate_percentage_consistent(self, percentage_flag):
        """Test percentage evaluation is consistent for same user."""
        evaluator = Evaluator()
        evaluator.update_flags({'test-flag': percentage_flag})

        context = {'user': {'id': 'user-123'}}
        result1 = evaluator.evaluate_percentage('test-flag', context)
        result2 = evaluator.evaluate_percentage('test-flag', context)

        assert result1 == result2

    def test_evaluate_percentage_disabled(self, percentage_flag):
        """Test evaluating disabled percentage flag."""
        evaluator = Evaluator()
        percentage_flag['enabled'] = False
        evaluator.update_flags({'test-flag': percentage_flag})

        result = evaluator.evaluate_percentage('test-flag', {
            'user': {'id': 'user-123'}
        })
        assert result is False

    def test_get_percentage(self, percentage_flag):
        """Test getting current percentage value."""
        evaluator = Evaluator()
        evaluator.update_flags({'test-flag': percentage_flag})

        result = evaluator.get_percentage('test-flag')
        assert result == 50

    def test_get_percentage_missing_flag(self):
        """Test getting percentage for non-existent flag."""
        evaluator = Evaluator()
        result = evaluator.get_percentage('missing-flag')
        assert result is None

    def test_has_flag(self, boolean_flag):
        """Test checking if flag exists."""
        evaluator = Evaluator()
        evaluator.update_flags({'test-flag': boolean_flag})

        assert evaluator.has_flag('test-flag') is True
        assert evaluator.has_flag('missing-flag') is False

    def test_get_flag_keys(self, boolean_flag, multivariate_flag):
        """Test getting all flag keys."""
        evaluator = Evaluator()
        flags = {
            'flag-1': boolean_flag,
            'flag-2': multivariate_flag
        }
        evaluator.update_flags(flags)

        keys = evaluator.get_flag_keys()
        assert set(keys) == {'flag-1', 'flag-2'}

    def test_get_flag_metadata(self, boolean_flag):
        """Test getting flag metadata."""
        evaluator = Evaluator()
        evaluator.update_flags({'test-flag': boolean_flag})

        metadata = evaluator.get_flag_metadata('test-flag')
        assert metadata['type'] == 'boolean'
        assert metadata['enabled'] is True

    def test_get_flag_metadata_missing(self):
        """Test getting metadata for non-existent flag."""
        evaluator = Evaluator()
        metadata = evaluator.get_flag_metadata('missing-flag')
        assert metadata is None

    def test_evaluate_auto_detects_type(self, boolean_flag, multivariate_flag, percentage_flag):
        """Test evaluate method auto-detects flag type."""
        evaluator = Evaluator()
        evaluator.update_flags({
            'bool-flag': boolean_flag,
            'multi-flag': multivariate_flag,
            'pct-flag': percentage_flag
        })

        bool_result = evaluator.evaluate('bool-flag', {})
        assert isinstance(bool_result, bool)

        multi_result = evaluator.evaluate('multi-flag', {'user': {'id': '123'}})
        assert isinstance(multi_result, str)

        pct_result = evaluator.evaluate('pct-flag', {'user': {'id': '123'}})
        assert isinstance(pct_result, bool)
