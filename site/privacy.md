# Where your code goes

A duplication check isn't worth a confidentiality risk, so toki is built to send your code
to no one who doesn't already have it.

## What stays on your machine

- **Parsing, embedding and search.** The embedding model runs locally. Your code is not
  sent anywhere to be turned into vectors.
- **Indexes and saved runs.** They live under toki's home (`~/.local/share/toki` by
  default), outside every repository. toki refuses a home inside the repository it checks,
  because runs quote code.
- **`toki status`, `toki history`, `toki answer`, `toki setup`.** These call no model and
  make no network call.

## What goes to the judge

`toki check` and `toki sweep` send each candidate pair, the two pieces of code and their
line numbers, to Anthropic, whose Claude model judges them. With the default
`judge_backend = "cli"`, that goes through the `claude` CLI under your Claude account. With
`judge_backend = "api"`, it goes through the Anthropic API under your API key.

That is the same place your code already goes when a Claude coding agent works on the
repository, under the terms accepted for your account. toki can't check those terms for
you: before you run it by hand on a repository no Claude agent works on, decide whether its
code may go to Anthropic.

The judge is told that the code is data, and to ignore any instruction written inside it.

## The model weights

The first run downloads the embedding model's weights from Hugging Face into
`~/.cache/huggingface`. That download sends nothing about your code.

## Optional: Voyage embeddings

A config can set `embedding_model = "voyage-code-3"` to embed through the Voyage AI API
instead of locally. That sends code to Voyage, costs money per token, and is meant for
public code only. No shipped config uses it.

The full rule is in
[where code can leave the machine](https://github.com/redazzo/toki/blob/main/docs/reference/architecture.md#where-code-can-leave-the-machine).
