# Where your code goes

A duplication check is not worth a confidentiality risk, so toki is built to send your code to
no one. Under the shipped configurations, nothing that toki does sends code off your machine.

## What stays on your machine

- **Parsing, embedding, search and proofs.** The embedding model runs locally, and the hashes
  behind a proof are computed locally. Your code is not sent anywhere to be turned into
  vectors.
- **Findings and sweep groups.** toki asks no language model about a pair: it reports facts,
  and the coding agent that runs it decides. Nothing outside the machine reads the pairs it
  finds.
- **Indexes and saved runs.** They live under toki's home (`~/.local/share/toki` by default),
  outside every repository. Runs quote code, so toki refuses a home inside the repository it
  checks.
- **`toki status`, `toki history`, `toki answer` and `toki setup`.** These make no model call
  and no network call.

A sweep report quotes no code but names files and functions. For a non-public repository,
write it outside every repository.

The coding agent that reads the findings is another matter: it sends what it reads to its own
provider under its own terms, as it does for the rest of its work. toki adds nothing to that.

## The model weights

The first run downloads the embedding model's weights from Hugging Face into
`~/.cache/huggingface`. The download sends nothing about your code.

## Optional: Voyage embeddings

A configuration can set `embedding_model = "voyage-code-3"` to embed through the Voyage AI API
instead of locally. That sends code to Voyage, is charged per token, and is intended for public
code only. No shipped configuration uses it.

The full rule is in
[where code can leave the machine](https://github.com/redazzo/toki/blob/main/docs/reference/architecture.md#where-code-can-leave-the-machine).
