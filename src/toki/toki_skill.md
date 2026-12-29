---
name: toki
description: Use toki, the duplicate-code tool, for anything but the check of a branch before its commit (toki-check does that). Use when asked to find copied or near-copied code across a repository, to sweep it, to set toki up or see whether it works here, to update its files after an upgrade, or to say what past checks found.
---

# toki

toki finds code that copies or re-writes other code in the same git repository. It judges
nothing and changes no code: it reports, and you decide.

## Choose the command

| What is wanted | What to run |
|---|---|
| Check the work on a branch, or decide what a check found | the `toki-check` skill, or `toki check` |
| Find copies across the whole repository | `toki sweep`, as below |
| Is toki set up here, and does it work? | `toki status`: it names each problem with its fix |
| Set a repository up, or update its toki files after an upgrade | `toki setup` |
| What past checks found, and how it was answered | `toki history` |

Run them inside the repository. `toki <command> --help` gives a command's options.

- If `toki` is not installed, say so and stop: whether to install it is the user's choice.
- When a command fails, its message says what to do.
- `toki setup` asks before it writes each file, and with no terminal it writes nothing and
  prints what it would write. Show the user that, and run `toki setup --yes` once they agree.
  It keeps a config already there, replaces the toki section and toki's skills with the
  current ones, and never commits.

## Sweep a repository

A sweep reads one commit, not work that is not committed: `HEAD`, or the one
`toki sweep --rev <commit>` names.

1. **Choose the folders.** `toki status` says which source folders the config names and how
   many files are under them. A sweep looks only there, and leaves out tests and generated
   code. **When the config names none, it looks at nothing**, and still says that it found no
   group of copies: name the folders that hold the code, as below. If the folders are not
   what was asked for, leave the repository's config as it is: copy `.toki/config.toml` to a
   file outside the repository (with none, start one with `extends = "<config>"`, the shipped
   config `toki status` names), change the
   copy, see what it covers with `toki status --config <file>`, and give it to
   `toki sweep --config <file>`.
   - Other folders: set `source_roots` to them, from the repository's top. It uses the same
     index.
   - Tests too, or a folder left out: also set `exclude_globs`, and a `version` that no other
     config has (such as `"<config>-sweep"`). That list replaces the one in use, so name all that
     should still be left out: installed packages, build output, generated code. It makes an
     index of its own: add `--home <temporary folder>` to keep that out of the
     repository's indexes, and delete the folder after.
2. **Run it.** `toki sweep --out <file outside every repository>` prints a summary and writes
   the whole report as JSON. Start it in the background: it takes a few minutes when it must
   first make an index.
3. **Read the groups.** `copies` are the same code, perhaps with names or literals changed;
   even so, sharing it may not be right. `near copies` only look alike to the embedding
   model, and many are not copies. The order does not say which matter, so do not stop at
   the top. In the JSON, start from `roll_up`: each entry of its `findings` is one group, or
   several whose code nests, likely one problem, and `places` names the files that hold
   several, each problem by its first group. Line numbers are the commit's:
   `git show <commit>:<file>` shows that code.
4. **Decide each group.** `toki instructions --decide` prints how to decide the pairs a
   check finds. Decide each pair in a group's `pairs` by those rules (one member, the centre,
   with each other one), then a group of three or more as they say for one function written
   several times. The swept commit is `<base>`. What the rules say of this branch's changes
   and of the lines a check prints does not apply, and there is nothing to record with
   `toki answer`. What they say of making a change and testing it does apply.
5. **Declare a copy that is meant.** Most groups you keep need nothing more. An entry is
   only for real copies that the project keeps apart on purpose, such as an old module beside its
   successor. They come back in every sweep until `.toki/sweep.toml`, committed in the
   repository, names them:

   ```toml
   [[deliberate]]
   paths = ["src/old/**", "src/new/**"]
   reason = "the old module stays until the next major release"
   ```

   An entry hides every pair between its paths, later ones too, and what is meant is for the
   user to say: show the user the entry, with the narrowest paths and a real reason, and
   write it once they agree.
6. **Report** how many groups there were and how many problems they come to, each problem you
   changed or would change, with its files and why, each entry you propose or wrote,
   and how many groups you kept.

If you were asked only for a report, change no code and write no `.toki/sweep.toml`: say what
you would do.
