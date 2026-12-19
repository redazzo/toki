# Where your code goes

Checking for duplicate code shouldn't mean leaking your codebase. Under the shipped configs,
toki never sends source code off your machine.

## What stays local

- **Parsing, embedding, search, and hash proof:** Everything runs locally. No code is sent to
  an external API to generate vectors or hashes.
- **Findings and sweep groups:** toki makes no external LLM calls to evaluate matches. It
  emits facts locally, and your coding agent decides.
- **Indexes and saved runs:** Stored under toki's home (`~/.local/share/toki` by default),
  outside all repositories. Because runs quote source code, toki refuses to use a home
  directory inside a repo.
- **`toki status`, `toki history`, `toki answer`, and `toki setup`:** Zero network or model
  calls.

Sweep reports don't quote source code, but they do list file paths and function names. For
private repos, write them outside any repository.

Your coding agent is separate: whatever findings it reads are sent to its own model provider
under your existing terms, just like the rest of your codebase. toki adds no extra exposure.

## Model weights

On your first run, toki downloads the embedding model weights from Hugging Face into
`~/.cache/huggingface`. No information about your code is transmitted during this download.

## Optional: Voyage embeddings

You can set `embedding_model = "voyage-code-3"` in a custom config to embed via the Voyage AI
API instead of locally. This sends code to Voyage, bills per token, and is meant for public
repos only. No shipped preset uses it.

See
[where code can leave the machine](https://github.com/redazzo/toki/blob/main/docs/reference/architecture.md#where-code-can-leave-the-machine)
for the governing architecture rule.
