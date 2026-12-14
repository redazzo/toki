"""In-memory fakes of every port, so stages are tested without models, git or network."""

from fakes.embedder import FakeEmbedder
from fakes.parser import FakeParser
from fakes.repo import FakeRepo
from fakes.store import FakeStore
from fakes.vector_index import FakeVectorIndex

__all__ = ["FakeEmbedder", "FakeParser", "FakeRepo", "FakeStore", "FakeVectorIndex"]
