# Where your code goes

A duplication check isn't worth a confidentiality risk, so toki is built to send your code
to no one. Under the shipped configs, nothing toki does sends code off your machine.

## What stays on your machine

- **Parsing, embedding, search and proofs.** The embedding model runs locally, and the
  hashes behind a proof are computed locally. Your code is not sent anywhere to be turned
  into vectors.
- **Findings.** toki asks no language model about a pair: it reports facts, and the coding
  agent that runs it decides. Nothing outside the machine reads the pairs it finds.
- **Indexes and saved runs.** They live under toki's home (`~/.local/share/toki` by
  default), outside every repository. toki refuses a home inside the repository it checks,
  because runs quote code.
- **`toki status`, `toki history`, `toki answer`, `toki setup`.** These call no model and
  make no network call.

The coding agent that reads the findings is another matter: it sends what it reads to its
own provider under its own terms, as it does for the rest of its work. toki adds nothing to
that.

## The model weights

The first run downloads the embedding model's weights from Hugging Face into
`~/.cache/huggingface`. That download sends nothing about your code.

## Optional: Voyage embeddings

A config can set `embedding_model = "voyage-code-3"` to embed through the Voyage AI API
instead of locally. That sends code to Voyage, costs money per token, and is meant for
public code only. No shipped config uses it.

The full rule is in
[where code can leave the machine](https://github.com/redazzo/toki/blob/main/docs/reference/architecture.md#where-code-can-leave-the-machine).
