"""Host drift: how far apart the vectors of one hosted model are when different hosts serve it.

    uv run python -m experiments.host_drift --out FILE [--model ID] [--hosts NAME ...]

Embeds `TEXTS` chunks of pypa/build's pinned source (40-line chunks over 200 characters, from
`src/build/*.py`) once per host through OpenRouter, each request pinned to one host with no
fallback, and prints the cosine per pair of hosts (mean, min, max). Code leaves only through
the package's hosted embedder (`OpenAICompatibleEmbedder`), from a public target; the key is
`OPENROUTER_API_KEY`. The log: `experiments/logs/2026-12-19-baseline-openrouter-smoke.md`.
"""

import argparse
import itertools
import json
from pathlib import Path

import numpy as np

from experiments.target import PYPA_BUILD, fetch
from toki.adapters.openai_embedder import OpenAICompatibleEmbedder, Service

URL = "https://openrouter.ai/api/v1/embeddings"
TEXTS = 20


def chunks(root: Path) -> list[str]:
    texts = []
    for f in sorted((root / "src" / "build").glob("*.py")):
        lines = f.read_text().splitlines()
        for i in range(0, len(lines), 40):
            chunk = "\n".join(lines[i : i + 40]).strip()
            if len(chunk) > 200:
                texts.append(chunk)
    return texts[:TEXTS]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", default="qwen/qwen3-embedding-8b")
    parser.add_argument("--hosts", nargs="+", default=["PrimeIntellect", "Nebius", "DeepInfra"])
    args = parser.parse_args()
    texts = chunks(fetch(PYPA_BUILD))
    vectors = {}
    for host in args.hosts:
        pinned = {"order": [host], "allow_fallbacks": False}
        # 8192: the adapter's one limit when this ran (ADR-0031 made it a setting).
        service = Service(URL, "OPENROUTER_API_KEY", host, 8192, extra=(("provider", pinned),))
        v = OpenAICompatibleEmbedder(args.model, service).embed(texts).astype(np.float64)
        vectors[host] = v / np.linalg.norm(v, axis=1, keepdims=True)
    pairs = {}
    for a, b in itertools.combinations(vectors, 2):
        c = (vectors[a] * vectors[b]).sum(axis=1)
        pairs[f"{a} vs {b}"] = {"mean": c.mean(), "min": c.min(), "max": c.max()}
        print(f"{a} vs {b}: mean {c.mean():.6f} min {c.min():.6f} max {c.max():.6f}")
    result = {"model": args.model, "texts": len(texts), "pairs": pairs}
    args.out.write_text(json.dumps(result, indent=2, default=float) + "\n")


if __name__ == "__main__":
    main()
