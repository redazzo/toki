# Fragment detection: building, splitting and labelling the real copied-fragments set

Builds `fragments-real-v1` from the [fragment harvest](./2026-12-02-fragment-harvest.md)'s
candidates, splits it, labels it blind and records the user's audit, then freezes it. On
branch `test/copied-fragments`, on top of `b59f5d9`. No embedding model, no judge, no API
call. This entry decides only whether the set is big enough to freeze; nothing is searched
or judged on it here.

## Question

Is the set big enough to read the judged rule on? The rule, set before the build (the
effort's decisions D4 and D5):

- **Build** (D4): one synthetic base per repository, the pinned commit with every case's copy
  and control removed; each case's patch re-adds its copy, as the run (`added`) or its whole
  function (`new`), in equal parts by seed; the copy's side by seed.
- **Split** (D5): by group, seeded, two thirds held out, stratified by repository and shape,
  independent of the labels.
- **Labels** (D5): written blind, before any score or verdict, on worth acting on (would a
  reviewer consolidate it), with a kind. Then the user reads every held-out case labelled not
  worth and a seeded 10 of the worth ones; the user's call replaces the label.
- **Size** (D1): at least 30 held-out duplications labelled worth after the audit, else a
  repository is added (typescript-eslint, then puppeteer) before anything is scored.

## Arms

One: `experiments/fragment_cases.py` (SHA-256
`e0a44aa28f0c75dab1c1b2365341527ca5af5af0845cb1e9d72450e24953aed8`). Its rules are in
[the README](../README.md#datasets), `fragments-real-v<N>`.

## Dataset snapshot

typeorm `1.1.3` @ `7a2707cb`, mikro-orm `v7.2.13` @ `0b67de86`, ionic-framework `v9.0.14` @
`0bd03908` (`experiments/target.py`), and their harvest files under
`runs/2026-12-02-fragment-harvest/`. Output: `experiments/datasets/fragments-real-v1/`, its
`manifest.json` holding the SHA-256 of every input and output; labels in
`experiments/datasets/fragments-real-v1.labels.json` (SHA-256
`2482b442ca91008baa42a6be8cdfd03a7d4d70a9ee4b26b7c1ec8a3912d680c8`). Synthetic bases:

| Repository | Base commit | Base tree |
|---|---|---|
| typeorm | `47789ceeb2c98c9048a52a2d793c559a1ef2c191` | `2515a208b91962fde0b95adef1c22ada11cd70b0` |
| mikro-orm | `072e7d7f77d7c943f400aca39092a4438365d56f` | `69045cd8d9d75801446eb5966e1a222dcb54f745` |
| ionic-framework | `35fe19be0187b5c68009d991281cae7580a0a387` | `9ab9651f91fe3886ca6350d15b184c657c775f00` |

## Config

`config/v1.toml`, `version = "v1"` (read for `exclude_globs`, `source_roots` and the F4
floors). Constants: `SEED` 20261121, `HELD_OUT` 2/3, the harvest's `RUN` 4 and `NODES` 20.

## Metrics

Per repository, after the build:

| | typeorm | mikro-orm | ionic-framework | Total |
|---|---|---|---|---|
| Candidates (duplications + edited) | 81 | 86 | 117 | 284 |
| Cases / dropped | 54 / 27 | 60 / 26 | 71 / 46 | 185 / 99 |
| Duplications / edited | 48 / 6 | 50 / 10 | 64 / 7 | 162 / 23 |
| Patch shape `added` / `new` | 32 / 22 | 27 / 33 | 33 / 38 | 92 / 93 |
| Controls (run / function) | 37 (22 / 15) | 51 (24 / 27) | 41 (18 / 23) | 129 (64 / 65) |
| Held out / development cases | 38 / 16 | 39 / 21 | 43 / 28 | 120 / 65 |
| Held-out duplications, worth / not | 19 / 15 | 21 / 11 | 22 / 18 | **62 / 44** |
| Held-out edited, worth / not | 2 / 2 | 2 / 5 | 1 / 2 | 5 / 9 |
| Development duplications, worth / not | 9 / 5 | 13 / 5 | 11 / 13 | 33 / 23 |
| Development edited, worth / not | 2 / 0 | 2 / 1 | 2 / 2 | 6 / 3 |

Dropped items had a side that another case had already removed or needed kept
(`donor_removed`, `taken`): copies in three or more places, or a function removed whole for
`new`.

**The audit.** 74 held-out cases read: all 64 labelled not worth (55 duplications, 9 edited)
and a seeded 10 of the 56 labelled worth. The user took a second, independent read's
recommendations, "lean flip" counted as flip, and flipped 11, all not worth → worth, all
duplications: typeorm `d042`, `d043`, `d047`, `d053` (the `andWhere`/`orWhere` bodies copied
across the sibling query builders, which one helper in the shared `QueryBuilder` base would
replace) and ionic-framework `d001` (the overlay dismiss tail), `d003`, `d006`, `d012`,
`d018`, `d019` (the backdrop fade-in chain of the overlay animations) and `d067` (two text
renderers that both sanitise user text). The 10 worth labels stood. Held-out worth
duplications went from 51 (blind) to 62; every flip is recorded in the labels file's `audit`
with the blind label kept beside it.

## Decision

**Freeze `fragments-real-v1`.** 62 held-out duplications are labelled worth, over the 30 the
rule needs, so no repository is added. The held-out worth cases lean on two families the
audit flipped (4 where bodies and 5 backdrop chains, each one group), which the judged run
should report beside the total.
