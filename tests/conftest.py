"""Shared pytest fixtures."""
import pytest

from app.main import reset_extract_rate_limiter


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    reset_extract_rate_limiter()
    yield
    reset_extract_rate_limiter()
