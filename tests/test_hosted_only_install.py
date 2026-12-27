"""An install for hosted models carries no torch, transformers or huggingface_hub (the
`local` extras hold them): with all three missing, `status` finds no problem and `sweep`
embeds through the service a config names. Real git and a stub service on the loopback; CI
installs the extras, so only this test would see an import of one on the hosted path."""

import hashlib
import http.server
import json
import sys
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
from fixtures import CliRepo
from test_pipeline import SUM_PRICES

LOCAL_ONLY = ("torch", "transformers", "huggingface_hub")


class _Embeddings(http.server.BaseHTTPRequestHandler):
    """OpenAI's `/embeddings` reply, with a vector made from each text's hash."""

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        texts = [body["input"]] if isinstance(body["input"], str) else body["input"]
        data = [
            {"index": i, "embedding": [b / 255 for b in hashlib.sha256(t.encode()).digest()]}
            for i, t in enumerate(texts)
        ]
        reply = json.dumps({"data": data, "model": body["model"]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(reply)))
        self.end_headers()
        self.wfile.write(reply)

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def service() -> Iterator[str]:
    server = http.server.HTTPServer(("127.0.0.1", 0), _Embeddings)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1/embeddings"
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture
def repo(tmp_path: Path, service: str, monkeypatch: pytest.MonkeyPatch) -> CliRepo:
    for name in LOCAL_ONLY:
        monkeypatch.setitem(sys.modules, name, None)  # makes `import name` raise ImportError
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    config = (
        'version = "t1"\nembedding_model = "some-embedder"\n'
        f'embedding_url = "{service}"\nembedding_max_tokens = 512\n'
    )
    files = {
        "src/cart/total.ts": SUM_PRICES,
        "src/cart/copy.ts": SUM_PRICES.replace("sumPrices", "orderTotal"),
    }
    return CliRepo(tmp_path, files, config)


def test_status_finds_no_problem_without_the_local_models_packages(
    repo: CliRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    code, document = repo.document_of(capsys, "status")
    assert code == 0
    assert [name for name, item in document["items"].items() if item["problem"]] == []


def test_a_sweep_embeds_through_the_service_without_the_local_models_packages(
    repo: CliRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    code, document = repo.document_of(capsys, "sweep", "--rev", "main")
    assert code == 0, document
    assert document["groups"], document
