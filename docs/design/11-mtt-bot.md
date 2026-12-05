# 11 — MTT sparring bot and the stack ladder

Status: **proposed** (2026-12-05). Nothing has been built yet; this document
records the plan and the one measurement behind it.

The goal is to play a 6-max tournament hand end to end against five opponents
driven by existing solved strategy data, at any stack depth rather than only
at the eight solved rungs. The bot is strictly an in-trainer opponent;
connecting it to any poker site's client is a non-goal.

## What the data covers

- **Preflop: full coverage.** `data/preflop/mtt{5,8,13,21,34,55,89,144}` hold
  a solved chart for every seat and every line above starter reach
  ([07](07-preflop-solver.md)).
- **Postflop: heads-up flops on stored lines.** Each rung has a manifest of
  grounded lines (`manifests/lines-mtt*.toml`) solved across all 1,755
  canonical flops ([08](08-instant-flops.md)). Flop and turn nodes are table
  lookups, and `run_hand_drill` (`src/trainer.rs`) already plays an
  equilibrium villain from flop to river on a `TableWalk`.

  | rung | stored lines | hands they carry to a flop |
  |---|---|---|
  | mtt5 | 20 | 6.0% |
  | mtt8 | 51 | 9.9% |
  | mtt13 | 10 | 11% |
  | mtt21 | 10 | 33% |
  | mtt34, mtt55, mtt89 | 10 each | not recorded in the manifest |

- **Not covered:**
  - Multiway flops, because the postflop engine is two-player
    ([06](06-solver-capabilities.md)).
  - Flops reached along lines outside the manifests.
  - Rivers, which are not stored; `TableWalk` goes live and solves
    (CPU-minutes).
  - Unequal stacks, since every chart assumes six equal stacks (07, caveats).
  - ICM postflop; all postflop play is chip-EV.

## Policy

At its core, the bot is a single lookup: given a rung, an action path, and
hole cards, it returns a sampled action.

- **Preflop:** look up the node with `PreflopCharts::node(path)` and sample
  from `strategy_for(class)`.
- **Postflop on a stored heads-up line:** reuse the villain logic that
  `run_hand_drill` already implements.

When a decision falls outside stored coverage, four fallbacks apply in order:

1. **Off-menu raise by the human.** Map it to the nearest menu size by ratio,
   reusing the rule `nearest` in `src/analyze.rs` already applies to hand
   histories.
2. **Preflop path not stored** (below starter reach). The bot checks when it
   can and folds otherwise. This is a `ponytail:` shortcut; each such node
   accounts for under 0.02% of hands.
3. **Flop on an unstored or multiway line.** Settle the hand at the flop by
   all-in equity, flag it in the output, and exclude it from postflop
   scoring.
4. **River.** Run a live solve. That is fine for a drill, though too slow for
   bulk self-play.

## Stack mapping

- **Rule:** select the nearest rung in log space, placing the cutoff at the
  geometric mean of each pair of neighbouring rungs.

  | between | 5–8 | 8–13 | 13–21 | 21–34 | 34–55 | 55–89 | 89–144 |
  |---|---|---|---|---|---|---|---|
  | cut (bb) | 6.3 | 10.2 | 16.5 | 26.7 | 43.2 | 70.0 | 113.2 |

- **Which stack:** the effective stack—the bot's own stack capped by the
  largest stack that can still act against it. This is a guess; the charts
  know nothing about unequal stacks.
- **Clamp:** when the chosen chart is deeper than the real stack, any chart
  raise that would commit more than a third of the real stack becomes a jam.
  The one-third threshold is provisional.
- **Postflop off the rung:** postflop tables are grounded at the rung's stack
  depth, so bets are read as pot fractions and capped by the real stack. This
  is an approximation with no measured error yet.

## Measurement: is log spacing the right model?

The question is whether charts change faster at short stacks. If they still
do so even on a log scale, cutting at the geometric mean would be wrong.

To measure this, `scripts/rung-distance.py` compares each pair of adjacent
rungs. For every decision node stored in both charts, it collapses actions to
fold / call-or-check / raise / all-in and computes the total-variation
distance between the two action mixes per hand class. It then averages those
distances over classes and nodes, weighted by how often that seat holds that
class at that node. The result is the share of decisions on which the two
charts disagree.

MTT 6-max:

| step | charts disagree | per bb | per log-unit of stack |
|---|---|---|---|
| 5→8 | 15.0% | 5.0% | 0.32 |
| 8→13 | 15.9% | 3.2% | 0.33 |
| 13→21 | 14.9% | 1.9% | 0.31 |
| 21→34 | 13.6% | 1.1% | 0.28 |
| 34→55 | 7.7% | 0.4% | 0.16 |
| 55→89 | 5.7% | 0.2% | 0.12 |
| 89→144 | 14.0% | 0.3% | 0.29 |

Findings:

- **Per big blind, change is about 30 times faster at the bottom** (5.0% per
  bb at 5→8 versus 0.17% at 55→89), so a linear scale would be badly wrong.
- **Per log-unit, change is flat from 5bb to 34bb** (0.28–0.33) and then
  about half. Log spacing is the right model where it matters, and above 34bb
  it overstates the change rather than understating it.
- **The other three ladders agree in shape.** Cash heads-up and MTT heads-up
  stay roughly flat to 34bb and then fall, with more noise. Cash 6-max falls
  more steadily, from 0.19–0.31 at the short end to about 0.05 above 55bb.
- **The choice of mean hardly moves the cut.** With rungs 1.6× apart, the
  harmonic, geometric, and arithmetic means all lie within 3% of each other
  (9.9, 10.2, and 10.5bb between 8 and 13). The data cannot separate them, and
  the bot would not notice.
- **Step size is the real error.** Adjacent rungs below 34bb disagree on
  about 15% of decisions, leaving a stack at the cut roughly 7% off either
  chart. Above 34bb, a whole step is 6–8%.

Caveats:

- **Calibration vintage.** Each rung from mtt5 through mtt89 carries its own
  calibrated R table, so part of every MTT step reflects the R difference
  rather than stack depth alone. The mtt144 chart dates from 2026-07-27 and
  predates calibration, which most likely explains the 89→144 outlier, though
  that has not been checked by re-solving it. By contrast, all cash and
  heads-up charts were solved in that same July pass on one shared R (the
  pre-calibration heuristic), so they compare stack depth alone.
- **Menu changes.** Open-jam leaves the betting menu at 34bb and deeper, so
  21→34 includes a menu change. Likewise, cash8 uses open sizes of 2 and
  2.5bb where its neighbours use 2.5 and 3.
- **Coverage.** Comparisons include only paths stored in both charts, which
  account for 70–100% of decision mass and are lowest at the short end.
- **Not a straight line.** On the MTT ladder, the distance from rung a to
  rung c is 0.71–0.89 of the two steps added together, so "7% off at the cut"
  is an estimate.
- **Solver noise.** There is no second seed to measure it directly; cash
  55→89 at 2.3% bounds it from above for 6-max.

## Proposed ladder change

1. **Test one in-between rung first.** Solve 10bb preflop only, twice: once
   on mtt8's R table and once on mtt13's, then measure each against both
   neighbours. That reveals where the equidistant point really lies and how
   much the R choice matters relative to stack depth. Each solve takes about
   15 minutes under `scripts/idle-run.sh`.
2. **If the 10bb chart lands about 7–8% from both neighbours, add the
   geometric midpoints below 34bb:** about 6, 10, 16, and 27bb, with exact
   values fixed after the test. Steps shrink from 1.6× to about 1.27×, which
   should bring a short-stack step down to about the 34→55 gap (7.7%).
   - Preflop only—four solves in total.
   - R selection: `r_table` in `crates/preflop-gen/src/icm.rs` currently
     falls back to mtt89's table for any ruleset without its own. A new short
     rung needs the nearest calibrated rung instead (the upgrade that
     function's `ponytail:` comment already names), or a blend of its two
     neighbours if the test shows that the R choice matters.
   - No postflop tables for the new rungs. A ten-line tier requires 17,550
     flop solves, so postflop play will borrow the nearest stored rung.

## Phases

- **A. Chart bots and stack mapping.** Add a new drill that plays one 6-max
  hand with the human in a random seat at `--stack <bb>` against five bots on
  the charts. Human decisions are scored by EV loss the way `drill preflop`
  scores them, and any hand that reaches a flop is settled by equity. No new
  data and no new dependency are needed.
- **B. Postflop hand-off.** Heads-up flops on stored lines continue on the
  existing hand-drill machinery. Everything else keeps the flagged phase A
  settlement.
- **C. Ladder test and midpoint rungs.** Independent of phases A and B;
  requires about an hour and a half of compute in total.
- **D. Session mode and self-play.** Carry stacks across hands with rising
  blinds, plus bots-only runs to compare charts—only if wanted. Self-play
  needs cheaper rivers first; the warm-start `resolve` in TODO §2 is the
  named route.

Checks that ship with phase A:

- A unit test verifying that every stack from 4bb to 200bb maps to the
  expected rung.
- A seeded bots-only preflop run of 1,000 hands confirming that chips are
  conserved and that each seat's first-in frequency matches its chart within
  sampling tolerance.

## Open questions

- **Purpose.** This document assumes a sparring opponent. A self-play harness
  would change the build order, putting phase D's river cost first.
- **Unequal stacks.** The effective-stack rule is untested, and the charts
  carry no ICM.
- **The jam clamp threshold.**
