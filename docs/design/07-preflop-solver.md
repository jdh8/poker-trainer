# 07 — Preflop solver: solved 6-max charts (`crates/preflop-gen`)

Status: **shipped end to end** (M1–M8): solver, a committed eight-rung cash
depth ladder, EV-loss drill, web tree browser. The MCCFR core is validated
against published heads-up push/fold Nash (the `no_limps` reference game);
committed charts are shape-tested in CI.
Reverses the "preflop stays chart-data" stance of
[02](02-solution-library.md)/[06](06-solver-capabilities.md) — for preflop
only. The postflop engine's limits are unchanged.

## Why a second generator crate

GTO-Wizard-style preflop charts (6-max, multiple open/3-bet sizes, ICM,
antes) cannot come from `postflop-solver`: it is heads-up, postflop-rooted
(`BoardState::Flop`), chip-EV only. No open-source alternative covers the
requirement, and vendor charts are ToS-restricted and can't express custom
rule sets (arbitrary depths, limps, ICM, antes) anyway. So `crates/preflop-gen` implements the
standard recipe itself: external-sampling MCCFR over the 169 canonical hand
classes on a capped preflop betting tree.

License posture: preflop-gen is **MIT OR Apache-2.0** and must never link
`postflop-solver` (test-enforced once the crate grows deps, mirroring
`trainer_never_links_the_solver`). Unlike solve-gen, no process boundary is
needed — but it stays a separate crate because it's an offline generator,
not trainer code. The chart *format* lives in the trainer (`src/preflop.rs`)
and preflop-gen depends on the trainer, the same direction as solve-gen.

## Rulesets (`manifests/preflop/<id>.toml`)

One TOML per rule set: seats (acting order, blinds always the last two),
uniform effective stack, blinds, per-player dead ante, the raise menus
(`open_to_bb`, `threebet_mult`, `squeeze_mult`, `fourbet_mult`,
`fivebet_mult`, `jam_from_level`), `no_limps` (push/fold model — default off),
rake (`no flop no drop`), optional `icm_payouts` (absent =
chip-EV cash), and `[solver]` knobs (traversals, seed, export/starter reach).
The header written next to every solve echoes the config verbatim and carries
its FNV-1a `config_hash`; `gen` skips rulesets whose hash already matches
(the solve-gen resumability contract).

Shipped rulesets: the cash depth ladder `cash{5,8,13,21,34,55,89,144}` — 6-max,
5% rake capped at 3bb, chip-EV, SB-only limps, 3-bet menu `{3, 4}×`. A Fibonacci
ladder (each rung ≈ ×φ), shifted one index up from the HU set so 89bb is the
flagship and 144bb the deep rung (decisions below). `jam_from_level` rises with
depth (144/89/55bb jam only vs a 3-bet; 34bb offers the jam vs an open; 21bb and
shorter are open-jam/fold), so the short rungs are effectively push/fold while
still allowing the SB's limp.

The tournament ladder `mtt{5,8,13,21,34,55,89,144}` mirrors it — same 6-max seats,
depths, menus and SB-only limps — but swaps cash's rake for a **1 BB Big Blind
Ante** (`ante_bb = 1.0`, chip-EV, no ICM). `ante_bb` is the *total* dead ante
(not per-player), so a BBA is one field independent of seat count; because the
total is table-size-independent, each 6-max chart already subsumes the
short-handed endgame (its UTG+HJ-fold node *is* the 4-max BBA game). See §Rake &
ante.

The heads-up ladders split the same way. **Cash HU** `cash-hu{3,5,8,13,21,34,55,89,144}`
is the raked HU cash game — `seats = ["SB", "BB"]`, the SB completes the button
(`limp_scope = "sb"`), `{3, 4}×` 3-bet menu, 5% rake capped 3bb, chip-EV.
**MTT HU** `mtt-hu{3,5,8,13,21,34,55}` is the short, jam-heavy tournament game —
same seats, a **1 BB Big Blind Ante** (`ante_bb = 1.0`, no rake), single 3-bet
size, deeper `jam_from_level` floor. They replace the old zero-rake
`heads-up{3..89}` push/fold *tier*: the `no_limps` push/fold game survives as the
published-Nash validation reference (inline in the M3 cross-check, §Convergence),
it is just no longer shipped as a browsable data set. The web Table select now
reads **Cash 6-max · Cash HU · MTT 6-max · MTT HU** (the raked Cash HU trades the
old reference's exact-exploitability property for a realistic economy).

## Rake & ante — real-world calibration

Both economy knobs are pinned to a 2024–2026 survey of popular platforms and series
(full cited version: [../rake-ante-survey-2026.md](../rake-ante-survey-2026.md)):

- **Rake — validated, no change.** Online cash is near-universally ~5% "no flop no drop"
  with a small cap; the ladder's `rake_rate = 0.05` / `rake_cap_bb = 3.0` / unraked
  fold-wins is literally GGPoker Rush & Cash's structure (5% capped at 3bb). PokerStars
  ≈ $2.50 cap at NL100, WPT Global 4%, ACR flat $3 — all the same shape. Rake **tightens**
  ranges (marginal opens/flats that break even at 0 rake go negative), the mirror of the
  ante below.
- **Ante — `0` is right for cash, universal for tournaments.** Standard NLHE cash is
  blinds-only (antes are a niche high-stakes-live novelty). But every serious tournament
  (WSOP/EPT/WPT/Triton NLH since ~2018–19, plus PKO/satellite/turbo) runs an ante — live
  via the **big blind ante = 1bb**, online via a per-player ~⅛-bb ante; both put ≈1bb of
  dead money in the pot, making it ~40% bigger preflop and **widening** correct ranges.

**Tournament ladder — shipped** (`mtt{5..144}`, chip-EV). Its regime barely overlaps cash —
a tournament's decision-weighted play sits at **~10–40bb with an ante**, not 100bb without
one — so it is a distinct chart set, not a variation. It sets `rake_rate = 0` (tournament
juice is an entry fee, not a per-pot drop) and a **1 BB Big Blind Ante**. `ante_bb` is now
the *total* dead ante (`ante_bb = 1.0`), not per-player: a BBA is one table-size-independent
field, and for chip-EV who posts is irrelevant (the "only-BB-posts" mechanic matters only
under ICM, which the chip-EV tier defers). Because the total ante is table-size-independent,
each 6-max chart **subsumes the shorter tables** — its UTG+HJ-fold node (pot
`0.5 + 1.0 + 1.0 = 2.5bb`, CO/BTN/SB/BB to act) *is* the 4-max BBA game — so no separate
short-handed tier is needed. The cash tiers (6-max and HU) are unaffected
(`ante_bb = 0`); the HU tournament tier (`mtt-hu*`) takes the same 1 BB BBA. A true
ICM tier (add `icm_payouts`, where BB-posting would then matter) stays the open extension.

## The betting tree (`game.rs`)

A pure state machine — never materialized. Integer centi-bb pot math. Rules,
each a ruleset knob with a named ceiling:

- **Limps** (`limp_scope`): an unopened seat may fold, limp (call the big
  blind), or open. `all` lets every seat complete (the multiway limped pots);
  `sb` (the cash-ladder default) keeps only the small blind's completion — one
  2-way branch; `none` is the classic push/fold tree (fold-or-raise, no BB
  option), used by the HU Nash reference (`no_limps = true` is the back-compat
  shorthand for it). In a limped, unraised pot the BB has its option —
  **check** (`x`, closes the round to a flop) or raise over the limpers (open
  menu, absolute bb). A walk still ends the hand when everyone folds to the BB.
- Raise ladder: open (menu, absolute bb) → 3-bet (menu × the open; a single
  squeeze size once the open has a caller) → 4-bet (single size × the 3-bet)
  → 5-bet (single size × the 4-bet) → 6-bet jam-only. All-in joins the menu
  from `jam_from_level` on; menu sizes at/over the stack collapse into the
  jam. Facing a jam: fold/call.
- Multiway is otherwise uncapped (cold-calls, squeezes, cold-4-bets all
  legal); sampling makes the deep branches affordable.
- Uniform effective stacks, so all-in-for-less and reopening rules never
  arise.

Infosets are keyed by the packed public state (actor, folded/all-in masks,
commitments, bet, level) — histories differing only in when a never-invested
seat folded merge. Benign imperfect recall, standard for preflop solvers;
full-history keys are the memory-multiplying fallback if it ever bites.

Measured trees under the shipped menus (`preflop-gen tree`, pinned by
`shipped_tree_counts_are_pinned`) — after the 2026-07-26 open-menu trim to
`[2.5, 3]` (§Limp scope), ~⅓ smaller than the original `[2, 2.5, 3]`:

| ruleset | decisions | distinct states | edges | fold-wins | all-in SD (multi) | flops (multi) | depth |
|---|---|---|---|---|---|---|---|
| cash144 | 590,258 | 207,790 | 1,271,915 | 91,405 | 510,196 (307,096) | 80,057 (49,816) | 26 |
| cash89 | 590,258 | 207,790 | 1,271,915 | 91,405 | 510,196 (307,096) | 80,057 (49,816) | 26 |
| cash55 | 378,814 | 150,531 | 815,663 | 58,041 | 327,858 (198,150) | 50,951 (31,862) | 26 |
| cash34 | 91,166 | 58,536 | 195,199 | 12,873 | 79,740 (49,604) | 11,421 (7,416) | 21 |
| cash21 | 24,496 | 21,036 | 52,257 | 3,271 | 21,586 (13,738) | 2,905 (1,924) | 17 |
| cash13 | 12,576 | 11,312 | 26,721 | 1,575 | 11,162 (7,246) | 1,409 (960) | 16 |
| cash8 | 2,968 | 2,968 | 6,297 | 367 | 2,646 (1,754) | 317 (212) | 12 |
| cash5 | 1,272 | 1,272 | 2,673 | 135 | 1,150 (790) | 117 (84) | 11 |

(SB-only limps keep just the one 2-way completed branch — the multiway limped
pots that made the old all-seat tree ~8× larger at ~100bb are gone. cash89/144
share an identical tree shape — same `jam_from_level`, and no raise size reaches
either stack — so only their equilibria differ. The `jam_from_level` ladder makes
the shallower rungs collapse the deep 4-bet/5-bet branches into the jam; at
5–21bb the tree is essentially open-jam/fold plus the SB limp.)

## Limp scope — SB-only (shipped 2026-07-08)

Limps are gated to the **SB only** (`limp_scope = "sb"`, the cash-ladder
default). All-seat limps *were* the ~7× blow-up: early-position limps spawn
multiway limped pots (4/5/6-way flops plus a multiway BB option). An SB complete
is heads-up vs BB — one branch, a 2-way flop — so `sb` keeps the single
strategically load-bearing limp while shedding almost all of it (the measured
shrink at ~89–100bb was ~8×). The knob's other settings: `none` = push/fold (the
HU Nash reference; `no_limps = true` is the shorthand) · `all` = the full
multiway behaviour.

Deliberately **no per-seat open menus** — one global `open_to_bb` for all seats,
SB included. An isolated SB-vs-BB solve (100bb, cash rake, tested under both the
single- and three-size 3-bet menus) found SB's open sizing ≈ every other seat's:
2.5 and 3 both live, and offering 3.5/4 drew ~27% frequency for **+0.002–0.004 bb**
(noise) — flat EV above 2.5bb, i.e. size-*indifference*, not a wish to open bigger.

**Open menu trimmed to `[2.5, 3]` (2026-07-26).** The original `[2, 2.5, 3]`
carried a third size — the single least-used open at nearly every depth (0.7–7%
by rung, mostly <2% deep), removable for **≤0.01 mbb/hand ladder-wide** (measured
from the committed charts' per-action EVs). Dropping it (the "keep ≤2 aggressive
buttons / drop the least-used size per stack" simplification, all-in counted as a
button) leaves `[2.5, 3]` and shrinks the root subtree ~⅓ (cash89 885k→590k
decisions, cash21 −65%) at no measurable EV cost. Two short rungs keep the
min-open instead — `cash8 = [2, 2.5]`, `cash-hu8 = [2, 3]` — where the 2bb open is
the *dominant* size, not the crumb. 3-bet `{3,4}` is untouched (both sizes are
load-bearing: 3× IP, 4× OOP, §Re-raise menu).

**Short-rung menu check (2026-12-06).** Commercial charts under ~20bb use small
opens and limps; to test stalled R-loop rungs (`mtt13`, `mtt8`), both were
re-solved (500M hands each, landed R tables) with `[2, 2.5, 3]`, single-size
`[2]`/`[2.5]`/`[3]`, `limp_scope = "all"`, and a second `[2.5, 3]` seed (noise
ruler: <=0.7 mbb/hand seat root EV shift). With `[2, 2.5, 3]`, 2bb takes <=0.2%
at every seat except `mtt13` BTN (2.4% vs 19.2% at 3bb), opening-seat EVs
within 0.3 mbb/hand. Under `limp_scope = "all"`, UTG/HJ/CO limp <=0.2% and BTN
limps 3.0% (`mtt13`) or 0.1% (`mtt8`), limping-seat EVs within noise, while
infosets grow 5.5x (`mtt13`: 61.7k vs 11.3k) and 7.5x (`mtt8`: 15.9k vs 2.1k).
Rungs split on size: `mtt13` opens 3bb (12-20% UTG-BTN; 2.5bb 0.5-2.3%), `mtt8`
2.5bb (6.6-8.7%; 3bb 0.1-0.3%). Single-size root EV deltas vs `[2.5, 3]`
(mbb/hand):

| Rung | Opens | 6-seat delta range | Note (6-seat sum) |
| :--- | :--- | :--- | :--- |
| `mtt13` | `[3]` | -0.9 to +2.3 | free |
| `mtt13` | `[2.5]` | -35.1 to +0.1 | worst SB (-57) |
| `mtt13` | `[2]` | -74.1 to -16.9 | worst SB (-170) |
| `mtt8` | `[2.5]` | -1.4 to +0.2 | free |
| `mtt8` | `[2]` | -19.1 to -4.1 | worst BB (-49) |
| `mtt8` | `[3]` | -29.4 to -5.5 | worst BB (-69) |

In the costly variants all six seats lose together, impossible in a
constant-sum game: per-hero R is not zero-sum and fixes one class R across pot
sizes (see Caveats), so these deltas are R surplus shrinking ("the model does
not want this size"), not chips moving or real EV loss. Likewise, R was
measured only on committed-menu lines, so 2bb opens and non-SB limps use
borrowed R; settling them needs postflop tables for those lines. Menus stay
`[2.5, 3]` with `limp_scope = "sb"`: trimming `mtt13` to `[3]` or `mtt8` to
`[2.5]` is EV-free but changes the chart hash and orphans the rung's postflop
table store.

## Re-raise menu — 3-bet `{3, 4}`, multiplier-sized (shipped 2026-07-08)

The ladder ships `threebet_mult = [3, 4]`; the old `[2, 3, 4]` carried a dead
button and lost nothing by trimming to two. From the SB-vs-BB and `[BTN,SB,BB]`
diagnostics:

- **Drop the 2× min-3-bet.** ≤0.5% in *every* 3-bet spot measured — IP (BTN vs
  CO), both OOP blinds, and blind-vs-blind. A 2×-the-open 3-bet is too small to
  raise for value or fold equity, so the solver routes around it: dominated, not
  rare-but-crucial, so its near-zero frequency is a safe drop signal.
- **Don't add a 5×.** OOP piles onto the 4× ceiling (~8%), which *looks* like a
  wish to go bigger — but offering `{3,4,5,6}` makes the mass **spread evenly
  across 4/5/6** (not climb to 6×) for **+0.004 bb** (noise). Flat EV above 4×:
  size-indifference, not a binding ceiling. OOP wants *at least* 4× (3× is too
  small OOP) and nothing beyond it. Result: **`threebet_mult = [3.0, 4.0]`** —
  3× the IP size, 4× the OOP size, each earning its keep. 4-bets stay the single
  `[2.3]` (at 100bb the over-3-bet action is mostly fold/call/**jam** anyway).

Sizing stays **multiplicative** (× the open / × the prior raise), never absolute
bb: a reraise's correct size scales with the bet it raises over (a fixed-bb
3-bet is oversized vs small opens, undersized vs large ones). Opens stay
absolute-vs-BB because they have no prior raise to scale off — the deliberate
hybrid already in `game.rs`; pot-relative would be marginally more geometric but
isn't worth the machinery for the ante-free cash ladder.

**Methodology — the ceiling test.** Mass piling on a menu's top size is *not*
evidence the strategy wants bigger; as often it is flat-EV indifference. Raise
the ceiling and watch: mass that **climbs** to the new top is real; mass that
**spreads** is indifferent. This called three sizing decisions in a row (SB open
3.5/4, OOP 3-bet 5/6) — run it before widening any menu.

## Depth ladder — Fibonacci, shifted up one from HU (shipped 2026-07-08)

The old cash ladder `{5,10,15,20,32,50,75,100,150}` was ad-hoc — though it
already reached for log-spacing ("32 is the geometric mean of 20 and 50"). The
ladder now formalizes that instinct. The HU push/fold reference game was already
pure Fibonacci `{3,5,8,13,21,34,55,89}` (constant ×φ ≈ 1.618 per rung — uniform
log-spacing of stack depth; the shipped HU tiers have since split into Cash HU
`{3..144}` and MTT HU `{3..55}`, above). Give 6-max the **same ladder shifted up one
Fibonacci index**:

```
HU:     3   5   8  13  21  34  55  89
6-max:      5   8  13  21  34  55  89  144
```

Drop the 3bb jam-only floor (HU spin/hyper territory, not 6-max cash) and add a
144bb ceiling (≈ the retired 150 top). Same rung count, φ-spaced, and the two
formats stay one clean step apart, so "HU-89 vs 6max-89" names one depth.

- **89 replaces 100 as the flagship.** Fibonacci brackets 100 with 89 and 144;
  snap to 89 (~12% shallower, the nearest φ rung). No round-number depth is
  sacred to a trainer, and the SB-limp/`{3,4}` menu study (run at 100bb)
  transfers — 12% of depth doesn't move the sizing conclusions.
- **Keep the 5bb floor.** 6-way jam/fold ≠ HU jam/fold (Nash jam ranges tighten
  with more seats behind), and it's the cheapest tree in the ladder. Swapping the
  10/15/20/32/50/75 rungs for 8/13/21/34/55 is lateral, not a loss.
- **Cap at 144.** 233bb (next Fibonacci) is 200bb+ deep-cash niche and the most
  expensive tree (longest raise ladder before all-in) — add it when someone
  actually trains that deep.

**Zero marginal cost.** The SB-only-limp and `threebet_mult = [3, 4]` changes
already forced a full re-solve of every rung; re-depthing to Fibonacci rode that
same pass, so the new depths cost no extra generation time. `jam_from_level` is
assigned per depth: 144/89/55 jam only vs a 3-bet, 34 offers the jam vs an open,
21 and shorter are open-jam/fold. Solved at 1G traversals/rung — a 10× bump on
the initial 100M pass; the ~8× smaller SB-only tree already converged as well at
100M as the old all-limp ladder did at 500M, so 1G is headroom for the rare
multiway lines.

Measured rung-to-rung chart distance, and a proposal to add midpoint rungs
below 34bb: [11](11-mtt-bot.md).

## Node addressing (path grammar)

Tokens `f | c | x | r<to-bb> | ai` joined by `-`; the root is the empty string.
`c` is a call (a limp at the unopened root), `x` the BB's check. Raise amounts
are "raise to" in bb with trailing zeros trimmed (`r2.5`, `r17.25`). The acting
seat is implied by replaying the path (deterministic order), and stored
denormalized in each node. Example: `f-f-r2.5-f-c` = folded to CO, CO opens
2.5bb, BTN folds, SB calls — BB to act; `f-f-f-f-c-x` = folded to the SB, SB
completes, BB checks its option to a heads-up flop (the only limp `sb` scope
allows; `all` scope also reaches multiway limps like `c-c-c-c-c-x`).

## Output format (`src/preflop.rs`, format v1)

```
data/preflop/<ruleset>/header.json    # committed: config echo + hash + provenance + ev_unit
data/preflop/<ruleset>/starter.jsonl  # committed: nodes with reach >= starter_reach (0.002 ≈ 200-300 nodes, ~2 MB)
data/preflop/<ruleset>/charts.jsonl   # gitignored: full export, reach >= export_reach (0.0002)
data/preflop/index.json               # committed: ruleset ids, written by `gen`
data/preflop/equity-hu-169.json       # committed: exact 169x169 HU equity table
```

One `PreflopNode` per JSONL line: `path`, `seat`, `pot_bb`, `to_call_bb`,
`reach` (max-over-classes arrival probability — the drill's sampling weight
and the export prune key), parallel `actions` labels, `freqs[action][169]`,
optional `evs[action][169]`. Class order is the 13×13 grid row-major: index
`= row*13 + col` over ranks A..2; diagonal pairs, upper triangle suited
(`class_name`/`class_index` in `src/preflop.rs` are the canonical mapping —
`web/app.js` iterates the same order). EVs are in `ev_unit`: `"bb"` for cash,
`"payout"` (units of the payout vector) for ICM. `PreflopNode::strategy_for`
adapts one class to `solution::NodeStrategy`, so the drills' EV-loss scoring
is reused unchanged.

Loaders read `starter.jsonl` and let a locally regenerated `charts.jsonl`
extend/override it. Unknown-field headers parse (forward compat); newer
`version` values are rejected.

Data policy: the starter tier **is committed** (the web browser on Pages and
a fresh-clone drill need it) — the inverse of `data/solutions/`. Never
hand-edit `data/preflop/**`; commit regens only when the manifest or solver
deliberately changed. Custom local rulesets are gitignored wholesale.

## Solver core (M2–M5)

- **Algorithm**: external-sampling MCCFR, regret-matching+, quadratically
  weighted averaging (DCFR's γ = 2) with a **delayed-averaging warm-up**
  (first 20% of the budget updates regrets only, so averages and EVs never
  carry the early uniform-strategy noise). The solve is sample-variance-bound,
  not iteration-bound — measured 2026-09-28 by exact HU exploitability (10bb
  push/fold at 2M hands; mtt-hu21 check-down at 20M): DCFR regret discounting
  (α = 0.5–1.5) is 30–70% *worse*, merging K independent seeds' averages is
  ~2× worse than one seed with K× the hands, and γ = 2 over linear averaging
  gains ~5% (≈10% fewer hands for the same exploitability). Seeded and
  deterministic per seed+budget **for any thread count**: hands run in
  batches of 4096, each hand with its own RNG stream, reading the table as of
  the batch start; the batch's logged deltas merge in hand order.
  `--threads N` (default 1) buys wall-clock for one solve — 1M cash21/cash144
  hands: 68 s at 1 thread, 20 s at 4, 13 s at 8 (8 physical cores; SMT adds
  nothing; the serial merge is ~2.8 s of it) — batching cost no measurable
  exploitability. It buys no throughput, so a full-ladder re-solve still fans
  out single-threaded processes (one core each, under `idle-run.sh` on a
  shared box); threads are for re-solving one ruleset fast. Per hand a real 52-card
  deck is dealt (exact card removal for free); per-action EV exports as
  average counterfactual value (`cfv_sum / weight`), a value vs the evolving
  average profile.
- **Terminals**: fold-wins pay the pot unraked. All-in showdowns use the
  exact 169×169 class table heads-up; 3+-way showdowns sample ~200 runouts
  **from the hand's actual remaining deck** per visit — unbiased,
  blocker-exact, bounded cost. (A memoized class-tuple cache was tried and
  lost: 5/6-way tuples almost never repeat, so it degenerated to one fresh
  20k-board estimate per terminal plus unbounded memory.) Non-all-in pots
  that see a flop are valued as equity × a **realization factor** `R(class,
  position)` — *the* load-bearing approximation of the whole design. Since
  2026-09-27 the heads-up table is **measured**, not guessed:
  `scripts/calibrate-r.py` streams the flop-root records of every 2-player
  line in `data/tables` with a (near-)complete flop set, averages each
  class's solver-exact postflop EV over all flops (iso-multiplicity
  weighted; IP's pre-action EV is recovered by mixing its nodes with the
  OOP action probabilities given IP's blockers), divides by preflop-gen's
  own check-down value `(pot − rake) × class equity vs the villain range`,
  and blends sources by the class's share of the hero range. Output:
  `crates/preflop-gen/src/r_table.rs` (generated, provenance in its header).
  Classes no source takes to a flop keep the old hand-shape heuristic;
  multiway keeps a flat 0.96 per extra player (nothing 3+-way to calibrate
  against). Postflop rake beyond the preflop pot's is absorbed into R. An
  `R ≡ 1.0` check-down baseline stays behind `solve --check-down` for A/B.

  **The chart↔table loop and when it stops.** R is calibrated from the
  postflop tables, and the tables are grounded on the charts (their arrival
  ranges feed the config hash, [08](08-instant-flops.md)), so charts → tables
  → R → charts is a fixed-point iteration `R ← G(R)` on the 2×169 table.
  Re-solving a chart costs minutes to hours; rebuilding a ruleset's tables
  costs days to weeks, and every chart move orphans the tables grounded on
  it.

  **Measured on mtt89 (2026-10-14).** R₀ = `r_heuristic` (what the
  pre-calibration charts were solved under), R₁ = df8e0ae, R₂ = recalibrated
  over the rebuilt mtt89 tables; rms is range-weighted over the ten mtt89
  lines (`calibrate-r.py --hash` pins old vs rebuilt stores).
  - The second move is half the first (0.056 vs 0.121) but nearly orthogonal
    to it: ρ = ⟨R₂−R₁, R₁−R₀⟩ / ‖R₁−R₀‖² = −0.14 (≈ 0 unweighted). Aitken Δ²
    extrapolation, `R∞ = R₁ + (R₂−R₁)/(1−ρ)`, therefore buys nothing. The
    move is systematic, not noise: offsuit broadways drop 0.05–0.10 at both
    positions. **Superseded 2026-10-18:** the "R₁" here is the mtt89-only
    *measurement* of the old store, G(R₀), not df8e0ae (the pooled table the
    next chart was actually solved under), so these are differences of G
    outputs, not iteration steps. The `ok` mask also dropped the classes that
    don't reach a flop, and those are the ones that turned out to oscillate.

  **Lap 2 (2026-10-18): undamped, the loop does not converge.** With G =
  mtt89-only calibration and inputs as actually solved (R₁ = df8e0ae, R₂ =
  G(R₁)): residual ‖G(R)−R‖ = 0.128 at R₁, 0.126 at R₂; the gain along the
  step is −0.87 (OOP −0.98, a 2-cycle; IP −0.14, contracting). 75% of the OOP
  error is trash offsuits (43o, 53o, 63o, 52o, …). Under R₁ they never reach a
  flop, so the tiny-reach measurement reads an off-range hand that the
  villain doesn't expect, which realizes ≈ 1.3. The chart then defends them
  (reach 0.23), they realize ≈ 0.65 in range, and the next chart folds them
  again. Realization depends on the class's own frequency, and a chart
  solved under a constant R best-responds all the way, so undamped
  iteration flips. mtt55 lap 1 (under the same R₂) measures the same G to
  0.031 rms (OOP residual 0.24).
  - **Damping (retracted after lap 3, below):** lap 3 ran under
    `(R₂ + G(R₂))/2`. A per-class secant (two points, λ clipped to
    [−1.5, 0]) landed within 0.014 rms of the midpoint.
  - **Stop rule on the residual** ‖G(R_k)−R_k‖ ≤ 0.02, measured at the R
    the lap was solved under, not on the step ‖R_{k+1}−R_k‖, which damping
    shrinks by construction.
  - Thin-sample laps don't pay. Re-estimating the move from N random flops
    per line (the same flops on both stores, `--sample N --seed S`) leaves
    an rms error of 0.069 / 0.046 / 0.030 / 0.022 at N = 25 / 50 / 100 /
    200, roughly 1/√N, so tracking a 0.056 move to ±0.01 takes most of the
    1,469 flops. A lap is a full rebuild.
  - **R must not be pooled across formats.** HU-sourced R differs from
    mtt89's by 0.12 rms on mtt89's ranges (realization depends on the
    villain's range), and in the 25-source pool the non-mtt89 sources (53%
    of the weight, frozen during MTT laps) halve the apparent move and pull
    the fixed point 0.054 rms away from mtt89's own.

  **Lap 3 (2026-10-20): the 2-cycle was the estimator, not the game.**
  Damping took the residual from 0.148 to 0.064 (same weights), and 87% of
  what is left is OOP trash offsuits that R₃ ≈ 1.0 defends at ~1.5% of the
  range and that realize ≈ 0.7. They got there because the blend
  `Σ share·r / Σ share` has no notion of absolute evidence: R₂'s 43o = 1.33
  came from a **total** share of 0.02% (a 0.021% leak in one raised line,
  realizing 1.34 because the villain doesn't expect it). A sliver of a class
  that "should have been folded" set its R outright. The fix is shrinkage
  toward the R the lap was solved under, `G = (Σ share·r + κ·R)/(Σ share + κ)`
  (`calibrate-r.py --kappa`, default 0.005 of summed share): a folded class
  keeps its R, a defended one is measured. Re-scored on the existing dumps,
  κ = 0.005 makes R₁'s trash self-consistent (43o 0.66 → 0.69, where κ = 0
  read 1.33) and R₁'s residual 0.127 → 0.055. So no damping: **lap 4 runs
  under G_κ(R₃), undamped**, and the stop rule is on G_κ. A second-order
  leak stays open: one R per class pools the limped line (trash realizes
  ≈ 1.0 at pot 3) with raised pots (≈ 0.67), worth ~0.04 on the pooled value.

  **Lap 4 (2026-10-21): landed; κ damps the 2-cycle but does not kill it.**
  Under G_κ(R₃), undamped, the residual rms|G_κ(R₄) − R₄| is **0.027**
  (OOP 0.028, IP 0.027; the κ-residual at R₃ was 0.049, so it halved again;
  the unshrunk residual is 0.032). Outside the offsuit ≤ 9-high classes
  (7.8% of weight) it is 0.022, the noise of a lap; those classes alone are
  0.063, and they still straddle the fixed point: OOP trash has R₄ ≈ 0.85
  with G ≈ 0.70-0.78, IP trash R₄ ≈ 0.88 with G ≈ 1.06-1.16. The **gain along
  the step is −0.86** (Σw·ΔG·ΔR / Σw·ΔR²), so a full step overshoots by nearly
  its own length and the lap-to-lap bounce persists at κ = 0.005. The
  linear fixed point along the step sits at R₄ + 0.54·(G_κ(R₄) − R₄).
  Decision: **lap 4 is landed as-is** (chart, tables, R₄ on main: the
  non-trash residual is at noise), and **lap 5 runs under the damped step
  R₅ = R₄ + 0.54·(G_κ(R₄) − R₄)** to shrink the trash residual or show it
  cannot shrink. In parallel a chart-space check: the mtt89 chart re-solved
  under the full step G_κ(R₄) is diffed against the lap-4 chart in frequency
  and EV; if only the marginal classes move, the R loop is done for mtt89
  whatever the per-class residual says.

  **Lap 5 (2026-10-23): converged on the residual rule; landed.** Under the
  damped step R₅ = R₄ + 0.54·(G_κ(R₄) − R₄) (rms step 0.014) the residual
  rms|G_κ(R₅) − R₅| is **0.017** (OOP 0.014, IP 0.019; unshrunk 0.021),
  under the 0.02 stop. The gain along the step is −0.35 (cos −0.55): the
  bounce is still there but damped, and the trash classes have met in the
  middle (OOP K2o/K5o/Q5o R₅ ≈ 0.75 vs G ≈ 0.70; IP 32o/62o/73o R₅ ≈ 1.0 vs
  G ≈ 0.9). R₅, its chart and its tables are the mtt89 store. The
  chart-space check came back with a caveat about the ruler rather than the
  R: the mtt89 chart re-solved under the full step G_κ(R₄) differs from the
  lap-4 chart by 0.13 rms total variation per class (fold/call/raise
  collapsed, reach-weighted), but so does every pair of lap charts —
  lap 3→4 0.12, lap 4→5 0.09, lap 5→G_κ(R₄) 0.08 — and the movers are
  indifference flips (K7s UTG, 33 CO, A9o UTG, the BB's T4o/72o defends:
  EV gaps ≤ 0.05 bb, frequencies 0↔1), not macro shape. Open percentages
  move under a point from lap 3 on; the BB's defend-vs-open percentages
  moved 6-8 points at lap 3→4 (OOP trash R falling) and 1-3 points since.
  The per-action EVs in a chart are too noisy to score one chart's play
  under another's values (a chart against itself scores the same as any
  pair), so the frequency rms is the only chart-space ruler, and its noise
  floor is a same-R re-solve with another seed: seed 2 under R₅ differs
  from seed 1 by **0.033** rms (macro shapes identical to 0.1 point), so
  the lap-to-lap chart moves are real at 3-4× noise, but they are the
  marginal classes trading places at indifference while every open and
  defend percentage holds. By the chart-space rule as stated — only the
  marginal classes move — mtt89's R loop is done. Where the next rung's
  lap reads its chart diff, 0.03 is the floor and the macro table
  (`macro.py`, in the lap tooling kept outside the repo) is the ruler.

  **mtt55 lap 2 (2026-10-24): mtt55 wants its own R.** The confirming lap
  under mtt89's R₅ (17,550 flops, its own ten lines) gives
  rms|G55_κ(R₅) − R₅| = **0.027** (OOP 0.029, IP 0.026), and G55 sits 0.030
  from G89 at the same R₅. Lap 1 measured 0.031 under R₂, so the gap is the
  format, not the lap. It is structural, not the trash boundary: OOP
  offsuit aces and broadways realize ≈ 0.05 less at 55bb (ATo 0.80 → 0.73,
  AJo, A8o, KTo) and IP offsuit connectors ≈ 0.08 more (65o, 76o, 63o).
  In chart space the mtt55 chart re-solved under G55_κ(R₅) moves **0.134**
  from the R₅ chart, which is 4× the seed noise and the size of mtt89's
  lap 4 → G_κ(R₄) step (0.133). Opens hold within 1.6 points, but the BB
  defends 3-4 points differently (more vs CO, less vs HJ/UTG) and the SB
  raises half as often after a limp (9 → 4%). So R gained its ruleset
  dimension (`icm::r_table`; mtt55's table is `r_table_mtt55.rs`, every
  other ruleset keeps mtt89's), and **mtt55 lap 3 runs under the full step
  G55_κ(R₅)**.

  **mtt55 laps 3-4 (2026-10-25..27): converged on R55₄.** Lap 3 under the
  full step G55_κ(R₅) left rms|G − R| = 0.024 with gain −0.45 along the
  step: the IP offsuit connectors fell straight back to R₅ and the OOP
  trash offsuits overshot, the same oscillation as mtt89 lap 4. Lap 4 took
  the damped step R55₄ = R₅ + 0.54·(R55₃ − R₅) (linear prediction 0.013)
  and measured **0.016** (OOP 0.018, IP 0.015; unshrunk 0.019): converged.
  What's left is the OOP offsuit Ax (ATo, AJo, A7o) still ≈ 0.03 high and
  the IP offsuit queens/low offsuits ≈ 0.05 low, both under the bar. The
  linear model is about 30% optimistic (cos of successive residuals 0.31,
  so the residual rotates rather than just flipping), but one damped step
  was enough. R55₄ is `r_table_mtt55.rs`, and its chart is
  `data/preflop/mtt55`. Lessons for the next rung (mtt34): calibrate
  with κ from the first lap, warm-start from R55₄ rather than mtt89's R,
  and if that lap misses, take α ≈ 0.55 directly rather than a full step.

  **mtt34 laps 1-3 (2026-10-27..11-02): converged on R34₃.** The lines
  are `manifests/lines-mtt34.toml`: mtt55's top seven plus the HJ, BTN
  and UTG 2.5x opens vs the BB. Lap 1 warm-started from R55₄ and measured
  rms|G − R| = 0.041, with G34 sitting 0.043 from G55 at the same R, so
  mtt34 wants its own R even more than mtt55 did. Lap 2 took the damped
  step α = 0.55 straight away, as planned, and measured 0.023, with gain
  −0.54 along the step: the same overshoot as before (IP KQo, OOP AKo).
  Lap 3 stepped R34₃ = R34₂ + 0.65·(G34₂ − R34₂), with α = 1/(1 − gain),
  and measured **0.015** (OOP 0.014, IP 0.017; unshrunk 0.018):
  converged. The cosine between successive residuals is 0.03, so what's
  left is noise rather than a direction. The largest cells left are OOP
  AQo (≈ 0.08 high) and the light OOP AKo cell (≈ 0.13 low). R34₃ is
  `r_table_mtt34.rs`, and its chart is `data/preflop/mtt34`. Re-solving
  all 17,550 line tables under the new hashes after the ante fix (717e59e:
  lines no longer lose 1bb behind) put the residual against R34₃ at 0.0156
  (OOP 0.015, IP 0.016; unshrunk 0.018), vs 0.0154 pre-fix. The fix
  shifted G by 0.0034 and left the residual direction unchanged (pre/post
  cos 0.98). Still under the 0.02 bar, so R34₃ stays with no lap 4
  (2026-12-11).

  **mtt21 laps 1-4 (2026-11-02..11-06): converged on R21₄.** The lines
  are `manifests/lines-mtt21.toml`, the ten most-travelled. Lap 1
  warm-started from R34₃ and measured 0.030, with G21 sitting 0.031 from
  G34, so mtt21 gets its own key as well. Lap 2 took α = 0.55 and
  measured 0.021, just over the bar, with gain +0.10 along the step, so by
  the α rule lap 3 took the full step R21₃ = G21₂. That overshot: 0.026,
  gain −0.46. Part of the rise was the reach weights moving 21%; under
  lap 2's weights it was flat (0.0207). Lap 4 took the line-model minimum
  between the two, R21₄ = R21₂ + 0.476·(R21₃ − R21₂), predicted 0.013,
  and measured **0.015** (OOP 0.015, IP 0.015; unshrunk 0.018; 0.016
  under lap 3's weights): converged. The largest cells left are the OOP
  trash offsuits (94o, T5o: R ≈ 0.75–0.80, G ≈ 0.70). Lesson: once two
  laps bracket the fixed point, interpolating between them beats another
  α step. R21₄ is `r_table_mtt21.rs`, and its chart is `data/preflop/mtt21`.
  Re-solving all 17,550 line tables under the new hashes after the ante fix
  (717e59e: lines no longer lose 1bb behind) put the residual against R21₄
  at 0.0154 (OOP 0.016, IP 0.015; unshrunk 0.018), vs 0.0153 pre-fix. The
  fix shifted G by 0.0046 and left the residual direction unchanged
  (pre/post cos 0.96). Still under the 0.02 bar, so R21₄ stays with no lap
  5; the re-solved tables are now the served mtt21 store (2026-12-16).

  **mtt13 laps 1-3 (2026-11-06..11-27): landed on R13₃ above the bar.**
  The lines are `manifests/lines-mtt13.toml`. Lap 1 warm-started from R21₄
  and measured 0.051 (G13 sits 0.049 from G21: R compresses toward 1 at
  13bb), so mtt13 gets its own key. Lap 2 took α = 0.55 (step 0.028) and
  measured 0.030. Lap 3 took α = 0.55 again (step 0.016) and measured
  **0.0236** (OOP 0.017, IP 0.029; unshrunk 0.027; 0.021 under lap 2's
  weights). The gain along the step is −0.16, and the residual direction
  rotates (cos 0.46 between laps 2 and 3). The line-model zero sits at
  t = 0.71 between R13₂ and R13₃ but predicts 0.022, so no point on the line
  clears 0.02. What is left is IP trash offsuits (83o, 94o, 93o, 92o) at
  ~2% weight each, whose G moved +0.13 between laps while their R moved
  +0.05: the boundary-cell jump of mtt89 lap 3, and not a fixed point to
  chase. **Landed as is (user's call, 2026-11-27).** Expect another lap to
  buy ≈ 0.002 for a full 17,550-flop rebuild. The chart is not settled: lap
  2 → 3 moved it by collapsed TV 0.079 (lap 1 → 2: 0.113; seed noise
  0.025), mostly the opening fringe (76s, 54s, 62s, 85s at the first
  four seats). Treat mtt13's fringe opens as ±1 lap of noise. R13₃ is
  `r_table_mtt13.rs`, and its chart is `data/preflop/mtt13`. After the ante
  fix (717e59e: lines no longer lose 1bb behind), a full re-table measured
  0.0257 against R13₃ (OOP 0.022, IP 0.029) with the same residual
  direction (cos 0.94), and the fix itself moved G by 0.0087. R13₃ kept,
  no lap 4 (user's call, 2026-11-30).

  **mtt5 laps 1-4 (2026-11-27..12-01): landed on R5₄ above the bar.**
  Laps ran after the ante fix on the dev box, on every line with displayed
  flop mass (`manifests/lines-mtt5.toml`, 19-21 lines as the chart moved).
  Lap 1 warm-started from R13₃ and measured 0.1985 (full tables): OOP big
  pairs and IP suited connectors want R near 1 at 5bb. Laps 2-4 were
  steering laps on every 11th flop (stride 11 reads the lap-1 store's G
  within 0.010 rms; stride 10 aliases the suit-pattern order and misses by
  0.049) and measured 0.0722 (α = 0.55), 0.0434 (α = 0.88 = 1/(1 − gain))
  and 0.0418 (α = 1, gain ≥ 0). That is a stall: the R₃ → R₄ line model
  bottoms at 0.033. A full re-table of the lap-4 chart (20 lines × 1,755
  flops) reads **0.0330** (OOP 0.015, IP 0.044; unshrunk 0.035), 0.009
  under its steering read. What is left is IP broadway offsuits (KQo, KJo,
  KTo, QJo, K8o) and TT, whose G sits ~0.1 below R. **Landed as is (user's
  rule, 2026-11-30: a stall stops the loop).** The chart is settling: lap
  3 → 4 collapsed TV 0.069 (laps 1 → 2 → 3: 0.111, 0.132), mostly opening
  fringe (97s, J9s) and the responses to 3x opens. R5₄ is
  `r_table_mtt5.rs`, and its chart is `data/preflop/mtt5`.

  **mtt8 laps 1-5 (2026-12-01..12-05): landed on R8₄ above the bar.**
  Laps ran after the ante fix on the dev box, on every line with displayed
  flop mass (`manifests/lines-mtt8.toml`, 39-53 lines as the chart moved),
  all five as steering laps on every 11th flop. Lap 1 warm-started from
  R13₃ and measured 0.2185 (OOP 0.265, IP 0.159): R13₃ runs high at 8bb,
  with OOP AA-TT at R 1.5-1.7 against G 1.05-1.13. Lap 2 (α = 0.55)
  measured 0.1324 and undershot (gain +0.08, cos 0.86). Lap 3 (α = 1,
  R8₃ = G8₂) measured 0.0917 and overshot (gain −0.17, cos −0.25): the
  residual flipped sign, so the zero was bracketed between R8₂ and R8₃.
  Lap 4 took the line-model zero, R8₄ = R8₂ + 0.64·(R8₃ − R8₂), and
  measured 0.0727 (predicted 0.0656). Lap 5 (α = 0.90 from R8₄) measured
  0.0846, worse than lap 4, overshooting again (gain −0.34, cos −0.23).
  That is a stall: the R₄ → R₅ line model bottoms at 0.055. The loop
  stopped and the best lap, R8₄, lands. A full re-table of the lap-4 chart
  (51 lines × 1,755 flops, 0 skipped) reads **0.0727** (OOP 0.089, IP
  0.052; unshrunk 0.074), the same as its steering read to four digits
  (the sides moved by 0.003-0.004). What is left: OOP A8o/KJo at R
  0.75-0.80 against G 1.05, OOP JJ-AA at R 1.13-1.20 against G 1.02-1.08,
  IP 88/99 at R 1.06 against G 0.93-0.97, and IP A9o/KQo/KJs with G
  0.09-0.12 above R. **Landed as is (user's rule, 2026-11-30: a stall
  stops the loop).** This is the loosest landing on the ladder (mtt13
  0.024, mtt5 0.033), and unlike mtt5 the chart is not settling: collapsed
  TV between successive lap charts ran 0.136, 0.156, 0.095 (lap 3 → 4)
  and 0.116 (lap 4 → 5), and the live line count swung with it (46, 53,
  39, 51, 43). R8₄ is `r_table_mtt8.rs`, and its chart is
  `data/preflop/mtt8`.

  **Plan (agreed 2026-10-14).**
  1. **mtt89 first, the flagship.** Iterate full laps calibrated on mtt89's
     own ten lines only: re-solve the mtt89 chart under R_k, rebuild the
     ten lines, run `calibrate-r.py` over them for G(R_k), and step to
     R_{k+1} = R_k + α·(G_κ(R_k) − R_k), with α = 1 while the gain along the
     previous step is ≥ 0 and α = 1/(1 − gain) once it goes negative (lap 4
     above: gain −0.86 → α = 0.54). Stop when the lap's residual is ≲ 0.02 rms
     (about the noise of the check). Calibrate on the worker itself and
     copy only the converged lap's tables home. Laps first ran on a
     since-retired fleet node at 8 jobs × 64 threads (benchmarked at
     ≈ 400 flops/h, so ≈ 2 days per lap; 512 threads beat 256 by ~30%);
     they now run on a four-worker fleet at about 360 flops/h summed, two
     to three days per full lap. The last lap's
     tables become the store, and its chart and R land on main.
  2. **Then step down the MTT ladder** (mtt55 → mtt34 → …), each rung
     warm-started from the R its deeper neighbour converged to and lapped on
     its own lines the same way. Short rungs are push/fold-dominated, so R
     barely enters their charts; one lap that doesn't move them ends them.
     mtt13 showed the opposite failure: the residual flattens just above
     0.02 (0.051 → 0.030 → 0.024) because low-weight boundary cells jump
     rather than converge. Expect the same on every rung under 20bb
     (mtt8, mtt5, mtt-hu{13,8,5,3}, and the short cash rungs). mtt21, the
     shortest rung that converged, measured 0.015. Once a lap's line model
     can't reach the bar and the leftover sits in cells under ~3% weight,
     land the lap and record the residual and chart movement (Caveats).
  3. **Cash after MTT**, the same way, on its own R.

  R is keyed by ruleset (since mtt55 lap 2): `icm::r_table` maps a ruleset
  id to its generated table, `calibrate-r.py --out` writes one ruleset's
  table from that ruleset's lines, and rulesets without a table of their
  own use mtt89's (the nearest-deeper-rung fallback is still to come). A lap
  still runs in a side clone whose table carries the lap's R, so main's
  grounded hashes stay reachable until the lap lands.
  - Until a ruleset migrates, the web (`data/preflop-web/`, calibrated for
    all rulesets) and the CLI (`data/preflop/`) disagree for it, and the
    web's chart→flop hand-off lands on tables solved for the old ranges. The
    parked branch `calibrated-charts` holds the full calibrated set.
  - Never leave a `charts.jsonl` export beside `starter.jsonl` on a solver
    box: it overrides the committed chart at load and grounds to different
    hashes (the cause of cash89's half-stored lines).
- **ICM**: Malmuth–Harville over the paid places, applied at terminals.
  Split pots fold into the share vector; SeeFlop under ICM commits the
  ICM(E[stack]) ≈ E[ICM(stack)] approximation. `stack_bb` is the post-ante
  betting stack (antes are sunk, so they cancel from every action comparison
  while still inflating the contested pot).
- **Convergence**: unraked HU rulesets have exact best-response exploitability
  (per-player, constant-sum-corrected; the `no_limps` game is the M3 Nash
  cross-check). 6-max — and the raked Cash HU tier — run the manifest's hand budget
  (1G hands) and records the probe-set strategy drift in the header
  provenance. Wall-clock is **terminal-bound, not tree-bound**: the multiway
  all-in Monte-Carlo dominates, so push/fold rungs — which funnel most
  traversals into 3–6-way jams — cost the most despite the smallest trees. At
  1G, single-threaded, the eight rungs run ~8.7–13 h each (cash5, 1.9k states,
  is the *slowest* at ~13 h; cash144, 885k states, is not), fanned across spare
  cores as one overnight batch. Caveat: the drift is an L∞ (max) over a handful
  of high-reach probe nodes, so it floors around 0.06–0.09 — one
  genuinely-indifferent hand pins it — and does **not** track distance to
  equilibrium; macro shapes (RFI%, defense frequencies) stabilize early while
  the fine mixes keep moving. Push beyond 1G on just the deep rungs (55/89/144)
  if the rarely-reached lines still look noisy — there is no cheap header
  signal, diff against a hotter solve to tell.

## Consumers

- `drill preflop --ruleset <id>` (M6): sample a node by reach, deal a class
  combo, score EV-loss via `NodeStrategy` — retires the binary-chart drill.
  Stats records finally get preflop `ev_loss` and 169-class buckets.
- Web preflop tree browser (M7): pure-JS fetch of `starter.jsonl`, breadcrumb
  navigation, mixed-frequency 13×13 grids. Unstored deep lines render as
  "below starter reach".
- `data/ranges/` is **not** replaced: those files remain the postflop-solve
  inputs. A future `export-range` (weighted arrival ranges from a line) is
  named here, not built.

## Caveats (documented, deliberate)

- 3+-player CFR has no Nash-equilibrium guarantee; commercial preflop solvers
  ship the same caveat. Headers mark solves `cfr-approx-multiplayer`-style
  via provenance rather than claiming equilibrium.
- R-factor terminal valuation is calibrated heads-up only (see above); the
  multiway decay is a heuristic, a class's R is one number across pot types and
  SPRs, and per-hero R without joint normalization is not exactly zero-sum.
- The R-loop's ≤ 0.02 stop rule is a target, not a guarantee. mtt13
  landed at 0.024, and its chart still moves 0.08 TV per lap at the
  opening fringe (see the mtt13 entry). Every rung under 20bb is likely
  to stall the same way, on boundary cells whose realization jumps at the
  defend threshold (mtt21 converged at 0.015; mtt13 did not). A landed rung records its final residual and
  lap-over-lap chart TV in its lap entry.
- Tournament charts want per-seat stacks and future-game considerations
  eventually; the ladder of uniform-stack solves is the shipped
  approximation.

## Milestones

| # | lands | state |
|---|---|---|
| M1 | `src/preflop.rs` seam, `game.rs`, manifests, `tree`, pinned counts | ✅ |
| M2 | HU exact equity table + k-way MC cache; Malmuth–Harville + terminal valuer | ✅ |
| M3 | MCCFR core; HU push/fold vs published Nash (`#[ignore]`) | ✅ |
| M4 | R-factors, export, `solve`/`gen` CLI, cash100 solve + committed starter, license test | ✅ |
| M5 | cash depth ladder solves (limps + BB option) + committed-chart shape tests | ✅ |
| M6 | `drill preflop` v2 (EV-loss, reach sampling, `--ruleset`) | ✅ |
| M7 | web tree browser | ✅ |
| M8 | docs sweep (00/02/06/README/skill) | ✅ |
