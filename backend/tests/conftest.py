import os

import pytest

from app.db import connect


@pytest.fixture
def conn():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    # Everything runs inside one transaction that is rolled back, so stored data is untouched.
    with connect(url) as connection:
        connection.autocommit = False
        connection.execute("DELETE FROM documents")
        yield connection
        connection.rollback()
