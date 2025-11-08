#!/bin/bash
# Test runner script for ToggleCraft Python SDK

set -e

echo "🧪 Running ToggleCraft Python SDK Tests"
echo "========================================"

# Set PYTHONPATH to include src directory
export PYTHONPATH="${PWD}/src:${PYTHONPATH}"

# Run tests with pytest
python3 -m pytest tests/ -v --tb=short --cov=togglecraft --cov-report=term-missing

echo ""
echo "✅ All tests passed!"
