"""Gates for tests that need a real, disposable PostgreSQL database."""

import asyncio
import os
from unittest import IsolatedAsyncioTestCase, skipUnless


class DatabaseTestCase(IsolatedAsyncioTestCase):
    # Psycopg rejects the Proactor loop that Windows uses by default.
    loop_factory = asyncio.SelectorEventLoop


# Require a dedicated database name as well as an explicit local opt-in.
requires_integration_database = skipUnless(
    (
        os.environ.get("FAMILY_INTEGRATION_DB") == "1"
        and os.environ.get("POSTGRES_DB") == "family_test"
    )
    or (
        os.environ.get("GITHUB_ACTIONS") == "true"
        and os.environ.get("POSTGRES_DB") == "family_ci"
    ),
    "Local service tests require FAMILY_INTEGRATION_DB=1 and POSTGRES_DB=family_test",
)

# The HTTP flow creates the owner and expects an empty database, so it needs
# its own opt-in flag and a database nothing else is using.
requires_http_integration_database = skipUnless(
    (
        os.environ.get("FAMILY_HTTP_INTEGRATION_DB") == "1"
        and os.environ.get("POSTGRES_DB") == "family_http_test"
    )
    or (
        os.environ.get("GITHUB_ACTIONS") == "true"
        and os.environ.get("POSTGRES_DB") == "family_http_ci"
    ),
    "Set FAMILY_HTTP_INTEGRATION_DB=1 and POSTGRES_DB=family_http_test",
)
