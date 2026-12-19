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

## Optional: hosted embeddings

You can name a hosted embedding service in your repository's config to embed there instead
of locally: any service with OpenAI's embeddings API, such as OpenRouter
(`embedding_url = "https://openrouter.ai/api/v1/embeddings"`, with the model in
`embedding_model` and the name of the variable holding your key in `embedding_key_env`),
or Voyage AI (`embedding_model = "voyage-code-3"`). This sends your code
to that service, the whole codebase when the index is built, and bills per token. Naming the
service in a config is not enough: toki sends nothing until you approve the service for that
repository, which `toki setup` asks, showing its host and the variable your key is read from.
The approval is kept outside the repository, so a branch or a clone cannot give it. toki
does not check whether the repository is public, so approve only a service your code may go
to. No shipped preset uses one.

See
[where code can leave the machine](https://github.com/redazzo/toki/blob/main/docs/reference/architecture.md#where-code-can-leave-the-machine)
for the governing architecture rule.
