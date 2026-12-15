# poker-trainer

A post-flop GTO poker trainer for the command line: you're dealt realistic
spots, you act, the trainer scores you against a solver's equilibrium.
Three-crate workspace: root `poker-trainer` (MIT OR Apache-2.0, lib + bin),
`crates/solve-gen` (AGPL-3.0-or-later — the only crate that links
`postflop-solver`, pinned to rev `9d1509f`), and `crates/preflop-gen`
(MIT OR Apache-2.0 — original preflop MCCFR, no solver link,
[design 07](docs/design/07-preflop-solver.md)).

## Hard rules

- **NEVER** add `postflop-solver` (or anything depending on it) to the root
  crate. Only `crates/solve-gen` links the solver. The test
  `trainer_never_links_the_solver` in `src/solution.rs` enforces this: if it
  fails, remove the dependency you added — do not touch the test.
- The solver is reached only across a **process boundary**:
  `solution::SolutionProvider` (file-backed snapshots, or a shell-out for
  one-shot solves) and `tree::TreeSession` driving `solve-gen serve` over
  line-delimited JSON stdio, protocol v2
  ([design 01](docs/design/01-tree-protocol.md)).
- **NEVER** commit new files under `data/solutions/` or `data/tables/`
  (gitignored by design — only the starter-8 solution tier is tracked; tables
  are never committed) and **never** `git add -f` there.
- **NEVER** hand-edit `data/solutions/*.json`, `data/tables/**`, or
  `data/preflop/**`: generated output. Regenerate instead (solution-library
  skill). Unlike solutions, the preflop starter tiers ARE committed — commit a
  regen only when the manifest or preflop-gen deliberately changed.
- **NEVER** run solver generation bare on this shared machine — wrap it in
  `scripts/idle-run.sh` (solution-library skill).
- **NEVER** run `table` or a bare `drill` in a headless session — they block
  on a TTY. The run-app skill has piped-stdin recipes for every command.
- Status claims in README/design docs can lag. The source of truth for what's
  shipped is the parity matrix in
  [docs/design/00-overview.md](docs/design/00-overview.md).
- Solo repo: commit directly to `main` with a clear, descriptive message. The
  definition of done below **must** pass first.

## Definition of done

CI (`.github/workflows/rust.yml`) runs exactly these four on
Ubuntu/macOS/Windows; all must pass before committing:

```sh
cargo fmt --check          # fix with: cargo fmt
cargo clippy --workspace --exclude solve-gen --all-targets --all-features -- -D warnings
RUSTDOCFLAGS="-D warnings" cargo doc --workspace --exclude solve-gen --no-deps --all-features
cargo test --workspace --exclude solve-gen --all-features
```

(`--exclude solve-gen` because building the AGPL solver is too heavy for CI;
gate solve-gen locally with `cargo clippy -p solve-gen` when you touch it.)

Three `#[ignore]` tests spawn a real solve (~2 s with a warm solve cache,
minutes cold): run `cargo test -- --ignored` only when touching `tree.rs`,
`LiveSolutionProvider`, or `solve-gen serve`.

## Layout

| path | what it is |
|---|---|
| `src/main.rs` | clap CLI: `drill {pot-odds,texture,gto,range,hand,preflop} \| table \| stats \| report \| analyze \| equity` |
| `src/solution.rs` | **the seam**: `SolutionProvider` trait, `SpotConfig`, `FORMATIONS` |
| `src/tree.rs` | `TreeSession` ↔ `solve-gen serve` (live tree walking) |
| `src/trainer.rs` | all drill loops + EV-loss scoring |
| `src/table.rs` | ratatui 13×13 grid TUI: browser, lenses, lock editor |
| `src/stats.rs` | JSONL decision history + leak aggregator |
| `src/analyze.rs` | PokerStars/GGPoker hand-history import → leak report |
| `src/report.rs` | aggregate flop reports + range-vs-range `equity` |
| `src/eval.rs` | Monte-Carlo equity + made-hand buckets (rs_poker) |
| `src/texture.rs` | objective flop-texture classification |
| `src/board.rs`, `src/range.rs` | **intentional stubs — do not flesh out** |
| `src/preflop.rs` | preflop chart format + loader (the seam `preflop-gen` writes to) |
| `src/postflop_table.rs` | reach-pruned postflop table format + loader (the seam `solve-gen tables` writes to); `TreeWalk`/`TableWalk` live in `src/tree.rs` |
| `src/iso.rs` | flop suit-isomorphism: canonical form + lookup-time relabeling ([design 08](docs/design/08-instant-flops.md)) — one stored table serves all 22,100 flops exactly |
| `src/ground.rs` | `<ruleset>:<line>` → `SpotConfig` — the single constructor behind every `--from` (trainer, solve-gen, manifests); hash alignment lives here |
| `crates/solve-gen/src/main.rs` | single-file AGPL generator: `gen \| solve \| tables \| serve` |
| `crates/preflop-gen/` | permissive preflop MCCFR generator (design 07) |
| `web/` | wasm catalog of the pure examples — **own workspace**, not a member; `cargo test` there runs natively; deployed by `pages.yml` |
| `tests/` | fixtures only; all unit tests are colocated in `src/` |

## Data

- `data/ranges/<formation>/{oop,ip}.txt` — one solver range string per file.
  Formations: `srp-btn-bb`, `srp-co-bb`, `srp-sb-bb`, `3bp-bb-btn`,
  `3bp-btn-co`.
- `data/solutions/<flop>-<confighash8>-<node>.json`, node ∈ `ip | oop-33 |
  oop-75`. Gotcha: the filename flop keeps the manifest's card order, but the
  `board` array inside is solver-sorted — sort both before comparing (see
  `flop_key` in `src/solution.rs`).
- `manifests/*.toml` — resumable (formation × flop set) generation lists.
  `starter-8` is committed; `texture-25` and larger regenerate locally.
- `manifests/preflop/<id>.toml` — one preflop ruleset (seats, blinds, ante,
  raise menus, optional ICM payouts) per file; solved by `preflop-gen` into
  `data/preflop/<id>/` (design 07).
- `data/preflop/<ruleset>/{header.json,starter.jsonl}` — committed solved
  preflop charts (path-addressed nodes); `charts.jsonl` (full export) is
  gitignored and regenerates via `preflop-gen gen` (~15 min per ruleset,
  idle-run it).
- `data/preflop-web/` — what the web UI serves (Pages + `serve-web.sh`): the
  calibrated-R charts from parked branch `calibrated-charts` (7a94edf). Kept
  apart from `data/preflop/` so the CLI's grounded table hashes don't move:
  `data/preflop/mtt89` already carries the calibrated chart (tables rebuilt
  2026-10-14; R-loop laps now run off-main, design 07), the cash rulesets
  still ground on the old charts,
  so the web's preflop→flop hand-off is exact for MTT and approximate for cash. Refresh: `git archive <rev> data/preflop | tar -x
  --transform 's,^data/preflop,data/preflop-web,'`.
- `data/tables/<formation_dir>/{header-<hash8>.json,<flop>-<hash8>.jsonl}` —
  reach-pruned postflop tables (never committed; `data/tables` is a
  **symlink into the bulk HDD store**, outside the repo): flop+turn decision
  nodes stored line-addressed, river/off-path live-solves. `drill hand` /
  `table --board` prefer a table when present — any suit-isomorphic stored
  flop serves exactly via `src/iso.rs` (design 08) — else the live tree.
  Grounded `--from <ruleset>:<line>` configs get dirs like `cash-hu55_r2.5-c`
  (`formation_dir` swaps `:` for `_`). Generation solves one game per flop
  (compression is the default now — ~7-12 GB RSS on srp-* formations, but
  grounded limped lines run much larger; the solver measures each flop and
  skips any over an auto memory budget — `MemAvailable`-based, or `--max-mem
  <GB>` — so a worst-case flop is deferred, not an OOM; ~1-5 min each) —
  **never run bare**, wrap in `scripts/idle-run.sh`, **always `--no-save-bins`
  on manifest runs** (a bin is 0.65-12 GB/flop), and **one job at a time**
  (measured: a second concurrent solve doesn't pay — memory-bandwidth-bound;
  design 08):
  `scripts/idle-run.sh cargo run -p solve-gen --release -- tables
  --manifest manifests/all-1755.toml --no-save-bins`.
  Line tiers queue behind it:
  `manifests/lines-{cash-hu34,cash-hu55,cash89,mtt-hu34,mtt89}.toml`.
  The solver bin cache also lives on the HDD
  (`~/.cache/poker-trainer/solves` is a symlink into the same store).
- `scripts/serve-web.sh` — local web viewer against the full table store
  (a `tables-web` export on the bulk store; `--export` refreshes it,
  `--build` rebuilds
  wasm). GitHub Pages serves the committed `data/tables-web` tier plus the
  grounded lines that `scripts/publish-tables-web.sh` uploads as the
  `tables-web` release asset (design 10; ~52 MB/line, 900 MB budget).

## Conventions

- `ponytail:` comments are the only TODO convention here (no TODO/FIXME):
  deliberate shortcuts with a named ceiling and upgrade path. Don't "fix" them
  unasked. List: `grep -rn "ponytail:" src crates`.
- Tests live in colocated `#[cfg(test)]` modules, not `tests/`.
- The root crate has few dependencies on purpose; adding one is a decision,
  not a default.
- A live solve is CPU-minutes and ~1 GB RAM. Never assume it's fast.

## Pointers

- Roadmap + what's shipped: [docs/design/00-overview.md](docs/design/00-overview.md)
- `serve` JSON protocol: [docs/design/01-tree-protocol.md](docs/design/01-tree-protocol.md)
- Solver capabilities, nodelocking, ICM/multiway stances: [docs/design/06-solver-capabilities.md](docs/design/06-solver-capabilities.md)
- Polite data-gen on this shared box: [docs/shared-machine-data-gen.md](docs/shared-machine-data-gen.md)
- Running/verifying the app headlessly: `.claude/skills/run-app/`
- Regenerating or extending the library: `.claude/skills/solution-library/`
