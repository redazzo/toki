"""Protocols for every external service: Parser, Embedder, VectorIndex, Judge, Repo, Store.

Implemented in `yotadiff.adapters` (ADR-0001). Imports only `yotadiff.model`, and no I/O
module (the `boundaries` check).
"""

from yotadiff.ports.embedder import Embedder
from yotadiff.ports.judge import Judge
from yotadiff.ports.parser import Parser
from yotadiff.ports.repo import Repo
from yotadiff.ports.store import Store
from yotadiff.ports.vector_index import VectorIndex

__all__ = ["Embedder", "Judge", "Parser", "Repo", "Store", "VectorIndex"]
