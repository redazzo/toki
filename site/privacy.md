# Where your code goes

Checking for duplicate code shouldn't mean leaking your codebase. Under the shipped configs,
toki never sends source code off your machine.

## What stays local

- **Parsing, embedding, search, and hash proof:** Everything runs locally. No code is sent to
  an external API to generate vectors or hashes.
- **Findings and sweep groups:** toki makes no external LLM calls to evaluate matches. It
  emits facts locally, and your coding agent decides.
- **Indexes and saved runs:** Stored under toki's home (`~/.local/share/toki` by default),
  outside your repositories unless you choose otherwise. Runs quote source code, so if you
  put the home inside the repo being checked, toki writes a `.gitignore` into its folder
  there and git ignores it; `git add -f` still adds it, and a tool that copies the folder
  without reading `.gitignore` (a Docker build context, `rsync`, a zip) takes the runs too.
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
or Voyage AI (`embedding_model = "voyage-code-3"`). This sends your code to that service,
the whole codebase when the index is made, and bills per token. `toki status` shows the
service's host and the variable your key is read from, and every check, index and sweep
names them before it sends code. A branch or a cloned repository's config can name any host,
and any environment variable as the key, so read an untrusted repository's
`.toki/config.toml` before you run toki there. toki does not check whether the repository is
public, so name only a service your code may go to. No shipped config uses one.

See
[where code can leave the machine](https://github.com/redazzo/toki/blob/main/docs/reference/architecture.md#where-code-can-leave-the-machine)
for the governing architecture rule.
