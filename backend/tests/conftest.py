import os

import pytest

# Keep tests independent of the developer's .env: a restrictive Host
# allowlist makes the TrustedHost checks deterministic even with DEV_MODE on.
os.environ.setdefault("WYB_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")

from app.core import rate_limit  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    rate_limit.reset()
    yield
    rate_limit.reset()
