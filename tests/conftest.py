import os
import sys

import pytest

# Main.py reads MONGO_URI at import time. MongoClient connects lazily, so a
# dummy value is enough here, the tests never talk to a real database.
os.environ.setdefault("MONGO_URI", "mongodb://localhost:27017")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import Main  # noqa: E402


class FakeCollection:
    def __init__(self, docs):
        self.docs = docs
        self.queries = []

    def find(self, query, projection=None):
        self.queries.append(query)
        return list(self.docs)


class FakeDB:
    def __init__(self, docs):
        self.reviewsData = FakeCollection(docs)


@pytest.fixture
def make_client(monkeypatch):
    """Return a function that builds a test client backed by the given review docs."""

    def _make(docs):
        fake = FakeDB(docs)
        monkeypatch.setattr(Main, "db", fake)
        return Main.app.test_client(), fake

    return _make
