# Design 00 — Commercial-parity overview

Goal: reach practical feature parity with commercial poker study tools — GTO
Wizard is the reference, with nods to PioSOLVER where it's the better model —
as a **local, CLI/TUI, scriptable** tool. Parity means matching the four
product pillars (Study, Practice, Analyze, custom solving), not the SaaS
around them.

This doc is the map: the parity matrix, the invariants every phase must keep,
the phase sequence, and the honest out-of-scope list. Each area has its own
design doc (`01`–`07`).

## Invariants (every phase must keep these)

1. **License seam.** The trainer never links `postflop-solver`. The solver is
   only ever reached across a process boundary (shell-out for one-shot solves;
   a long-lived `solve-gen serve` subprocess speaking line-delimited JSON for
   tree sessions — see 01). AGPL stays inside `crates/solve-gen`. The preflop
   generator `crates/preflop-gen` is MIT/Apache original code and must never
   link the solver either (both seams are cargo-tree test-enforced).
2. **Neutral, versioned data formats.** Everything the trainer reads is a
   format defined in `src/solution.rs` (or a sibling), never the solver's own
   serialization. Formats carry a version and old files keep parsing.
3. **CLI-first.** Every feature is scriptable (flags, stdin/stdout, CSV/JSONL
   out). The TUI is a view over the same data, never the only door. This is
   where we *beat* GTO Wizard: Pio-style scripting falls out for free.
4. **Local and offline.** No accounts, no network. Long solves are a fact of
   life on local hardware; the design answer is caching + curated snapshots,
   not a server farm.

## Parity matrix

| GTO Wizard capability | Today | Plan |
|---|---|---|
| Browse strategy grid (13×13) per node | ✅ `table`, 3 nodes/flop | — |
| Browse the **whole game tree** (any line, any runout) | ✅ `table --board` tree browser | — |
| Range / EV / equity views, filters | ✅ `s/w/e/y` lenses + `f` bucket filter | — |
| Runouts report (strategy across all turn/river cards) | ✅ `o` runouts view at chance nodes | — |
| Aggregate flop reports (all flops, sortable by texture) | ✅ `report` (+`--csv`, texture rollups) | — |
| Blockers / range-vs-range equity tools | ✅ range-vs-range `equity` (+histogram) + blocker panel column | — |
| Single-node drills, EV-loss scoring | ✅ `drill gto` | — |
| Range-builder drills + leak buckets | ✅ `drill range` | — |
| **Full-hand practice** (flop→river vs. equilibrium villain) | ✅ `drill hand` (`--board` spots; curated-library sampling not yet built) | — |
| **Reach-pruned postflop tables** (offline flop+turn strategy, live-solve off the frontier) | ✅ `solve-gen tables` → `drill hand` / `table --board` read a table when generated | — |
| **Instant tables for any flop** (GTO-Wizard feel: canonical 1,755-flop store + suit relabeling at lookup, exact) | ✅ iso lookup + `all-1755` / grounded-line manifests + `--from` hash alignment + local web flop entry; the store itself fills over idle weeks | [08](08-instant-flops.md) |
| **Public flop lookup on Pages** (preflop chart → type the flop → grounded grids, no server) | ✅ quantized `.bin.gz` export + `tables-web` release asset + preflop→tables hand-off; 21 grounded lines (cash-hu55 ×5, cash89/mtt89 by arrival mass) + curated texture-25, ~950 MB of the 1 GB cap | [10](10-pages-flop-lookup.md) |
| Persistent session stats, leak trends | ✅ `stats` over `history.jsonl` | — |
| Preflop charts + preflop drills | ✅ solved 6-max charts (`crates/preflop-gen` MCCFR: cash depth ladder 5–150bb, limps + BB option), EV-loss `drill preflop`, web tree browser | [07](07-preflop-solver.md) |
| Formation breadth (positions, 3-bet pots, stack depths, rake) | ✅ config-side (5 formations, rake, manifests); breadth tiers solve locally | data-gen → [02](02-solution-library.md) |
| Hand-history import & leak analysis | ✅ `analyze` (PS+GG import, EV-loss scoring, blunder replay, `--jsonl`) | — |
| Custom spot solving (ranges/sizes/stacks) | ✅ `--board` + knobs | — |
| **Nodelocking** (lock villain, re-solve exploit) | ✅ lock editor + presets + saved lock files | — |
| ICM / MTT postflop | ❌ (engine lacks it) — preflop ICM ✅ via `preflop-gen` payout vectors | research → [06](06-solver-capabilities.md); preflop → [07](07-preflop-solver.md) |
| Multiway postflop | ❌ (engine is 2-player) — preflop multiway ✅ in `preflop-gen` (no-Nash caveat, 07) | out of scope → [06](06-solver-capabilities.md) |

## The keystone: from extracted nodes to tree sessions

Today one solve is flattened into three `SolvedSpot` JSON snapshots and the
solved tree is thrown away. Almost every missing feature above — tree
browsing, runouts, multi-street drills, hand-history scoring, nodelocking —
needs access to *arbitrary nodes* of the solved tree.

Exporting full trees is the obvious-but-wrong fix: a Pio-style full save runs
50–500 MB **per flop**. The design answer (doc 01) is to keep the solved game
hot inside a long-lived `solve-gen serve` subprocess and query nodes over
stdio JSON. The license seam is untouched (process boundary), no new tree
format exists, and node queries are instant once the ~30 s–4 min solve (or a
cache hit) completes. `SolvedSpot` snapshots remain the instant, offline path
for curated drills.

For multi-street **table play** across many flops, `solve-gen tables` adds a
third, offline path: a reach-pruned walk of the solved tree stores strategy at
frequently-reached flop+turn decision nodes only (line-addressed JSONL,
`src/postflop_table.rs`), ~MB/flop instead of the ~10 GB full game. `drill
hand` and `table --board` read a table when one is generated and live-solve
transparently off the pruned frontier (river, rare lines) — the same
process-boundary seam, no solver linked into the trainer.

## Phases

Continues the README's phases 0–3. Sizes are relative (S/M/L). **All of
P4–P10 are shipped**; the table is kept for the dependency map.

| Phase | Deliverable | Size | Needs | Doc |
|---|---|---|---|---|
| **P4** | `solve-gen serve` + `TreeSession`: query any node of a solved game | L | — | [01](01-tree-protocol.md) |
| **P5** | Multi-street full-hand drill + persistent stats/leak profile | M | P4 | [04](04-training-mode.md) |
| **P6** | Library v2: formations, preflop chart files, manifests, rake, config-hash cache keys | M | — (parallel to P4) | [02](02-solution-library.md) |
| **P7** | Study browser v2: tree walking, range/EV/EQ views, runouts | M | P4 | [03](03-study-mode.md) |
| **P8** | Aggregate flop reports + equity/blocker tools — done | M | P6 | [03](03-study-mode.md) |
| **P9** | `analyze`: hand-history import, EV-loss + leak report | L | P4, P6 | [05](05-analyze.md) |
| **P10** | Nodelocking end-to-end (lock, re-solve, compare) + presets + saved-lock files — done | M | P4, P7 | [06](06-solver-capabilities.md) |
| **P11** | Preflop MCCFR solver + solved chart library (6-max, size menus, antes, ICM) — done | L | — | [07](07-preflop-solver.md) |
| **P12** | Public flop lookup on Pages: quantized table export, release-asset transport, preflop→tables hand-off — done | M | 08 store, 07 charts | [10](10-pages-flop-lookup.md) |
| — | ICM postflop (solver fork), bunching, multiway postflop | research | — | [06](06-solver-capabilities.md) |
| — | MTT sparring bot: chart bots at any stack depth (nearest rung in log space), postflop hand-off on stored lines; midpoint rungs below 34bb | proposed 2026-12-05 | 07 charts, 08 store | [11](11-mtt-bot.md) |
| — | Turn/river value net → depth-limited flop solves (GPU R&D; would cut bulk-gen cost ~10×) — phases a+b shipped: `export-value-corpus` + `train/`; 200-epoch net 2.7–3.4% pot MAE; phase c works on srp-btn-bb: `train/dls.py` depth-limited flop solve with net leaves is 2.7% pot from the full solver on held-out flops after three rounds of off-equilibrium labels (`solve-gen turn-solve`, 490k labels, fleet); follow-up: one joint net (`value-net-offeq6.pt`) serves all five curated formations at 1.8–3.4% pot live; grounded tiers, exploitability and a permissive Rust solver deferred | parked 2026-09-28 | 08 store as corpus | [09](09-value-net.md) |

P4 and P6 were independent and both unblocked most of the rest; P4 was the
keystone. What remains open: spot filters + curated-library sampling for
`drill hand` (04 M3), the P10 deferred trio (06), and letting the all-1755 /
grounded-line generation queues finish (08 — machinery shipped, the store
fills over idle weeks).

## Risks

- **Solve latency locally.** 30 s–4 min per uncached spot. Mitigations:
  config-hash cache of solver saves (01), curated snapshot library (02), and
  an explicit `--solve-budget` in analyze (05). Never pretend to be fast.
- **Upstream solver pin.** `postflop-solver` ships breaking changes without
  version bumps; we pin a rev. Vendoring is the escape hatch if the repo
  disappears. Capability facts in doc 06 are verified against the pinned rev.
- **Data growth.** ~200 KB JSON per node snapshot today; a 95-flop ×
  2-formation library ≈ 100–150 MB. Fine. Trigger for compression/indexing:
  library > 1 GB or load > 2 s (02).
- **HH format drift.** Site exporters change; parser is versioned golden-file
  tested (05).

## Out of scope (deliberately, with reasons)

- **Web/GUI, cloud, accounts, content library** — different product. CLI/TUI
  covers the study loop; a GUI can wrap the CLI later without new core.
- **Multiway postflop solving** — the engine is 2-player and multiway
  equilibria lack Nash guarantees anyway; even commercial multiway is
  approximate. Revisit only if a credible engine appears (06).
- **Solve-speed parity with GTO Wizard AI** — theirs is a datacenter + NN
  approximator. Local caching is our answer, not model inference. (Narrow
  exception under study: an offline value net to cheapen *our own* bulk
  generation and off-tree lookups — [09](09-value-net.md), parked.)
- **Real-time play assistance (HUD)** — out; ethically and ToS-fraught.
