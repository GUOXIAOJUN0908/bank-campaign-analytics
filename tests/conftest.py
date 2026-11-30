import pytest

from campaign_data import generate, to_sqlite


@pytest.fixture(scope="session")
def tables():
    """The analysis dataset (8,000 customers)."""
    return generate(scale=25)


@pytest.fixture(scope="session")
def con(tables):
    return to_sqlite(tables)
