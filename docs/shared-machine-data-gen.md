# Running the solver on a shared machine

Regenerating the GTO solution library (`cargo run -p solve-gen`) is
**CPU-saturating**: `solve-gen` links [`postflop-solver`](https://github.com/b-inary/postflop-solver),
built with `rayon`, so each solve spins one worker per hardware thread and pegs
the whole box while it grinds the curated spots to equilibrium.

On a machine shared with colleagues, the cap has to come from the **OS**, not the
app. The policy below is what we use; it's wrapped in [`scripts/idle-run.sh`](../scripts/idle-run.sh).

## The policy: SCHED_IDLE, no quota

For a box that is **idle most of the time**, run the job in the `SCHED_IDLE`
scheduling class (plus the idle I/O class) and set **no CPU quota**:

```sh
scripts/idle-run.sh cargo run -p solve-gen --release
# expands to:  nice -n10  chrt --idle 0  ionice -c3  <command>
```

This is the *scavenger* pattern:

- **Uses 100% of spare capacity.** With no quota, a quiet box runs the job at
  full speed — a quota would just waste idle cores for no benefit.
- **Yields instantly when anyone shows up.** `SCHED_IDLE` tasks only get a core
  when no normal-priority task is runnable on it; a colleague's task preempts
  yours the moment it wakes there.

`solve-gen` already uses every core itself (one rayon worker per hardware
thread), so it owns the box on its own — don't launch several at once. This
is measured, not just etiquette (2026-07, Ryzen 8700F, dual-channel DDR5):
two concurrent 8-thread solves ran no faster than one 16-thread stream — a
single solve already saturates memory bandwidth, so extra jobs only split
it. `RAYON_NUM_THREADS` caps a job's workers if you ever need cores freed.

### Why SCHED_IDLE rather than `nice -19`

`nice -19` is the *same scheduling class* as everyone else, just at the lowest
weight — it still competes, and (see below) it does **not** reliably yield across
*users*. `SCHED_IDLE` is a distinct class strictly below all normal tasks:

- runs only on otherwise-idle CPU, with lower preemption latency;
- needs **no privilege** (de-prioritizing yourself is always allowed); and
- is **inherited by child processes**, so wrapping the parent (`cargo`) covers
  every solver thread it spawns.

We *also* prepend a cosmetic `nice -n10`: `SCHED_IDLE` ignores the nice value for
scheduling, but it's still stored on the task, so it shows up low-priority (blue) in `htop`.

Verify it took effect: `chrt -p <pid>` should print `SCHED_IDLE`. On a box
without `chrt` the script falls back to `nice -n19` and says so on stderr.

## What this does NOT cover

Scheduling priority arbitrates **CPU time on a core**. It does nothing about the
*shared* resources that often matter more, so even a perfectly-yielding job can
still slow a neighbour while both are actually running:

1. **Turbo / clock.** Many busy cores force the CPU down to all-core base clock,
   so a colleague's single-threaded job loses its turbo headroom (a silent
   ~20–40% tax). No priority or cgroup setting fixes this.
2. **Last-level cache & memory bandwidth.** Double-dummy / CFR search is
   transposition-table-heavy; flooding cores thrashes the shared L3 (on a 3D
   V-cache part, the very cache a latency-sensitive neighbour may depend on) and
   saturates memory bandwidth. Neither `nice` nor `cpu.weight` arbitrates these.
3. **Cross-user fairness.** On a modern `systemd` + cgroup-v2 box, CPU is split
   **per user slice first** (each `user-UID.slice` defaults to `cpu.weight=100`),
   and only *within* a slice does per-task priority apply. So against another
   *active user's parallel* job the kernel tends toward a ~50/50 split by slice,
   and your `nice`/`SCHED_IDLE` only re-orders your own tasks. (For the common
   case — a colleague's light or single-threaded job — they get what they need
   regardless, so this rarely bites.)

Because of (1) and (2), prefer to run off-hours when you can, rather than
assuming priority makes a flat-out box invisible.

## When to add a hard cap

If the box is **reliably busy** (not our usual case), priority isn't enough — add
a kernel-enforced ceiling via a transient `systemd` scope:

```sh
# ~6 cores' worth, low cross-user weight, RAM guard, still idle-class within it:
systemd-run --user --scope -p CPUQuota=600% -p CPUWeight=10 -p MemoryMax=12G \
  scripts/idle-run.sh cargo run -p solve-gen --release
```

- `CPUQuota=600%` — hard ceiling of 6 cores of CPU-time (kernel-enforced).
- `CPUWeight=10` — lowers *your slice's* share so it actually yields to other
  **users** (the lever `nice` lacks; see caveat 3).
- `MemoryMax` — the useful guard here: `postflop-solver` allocates a sizeable
  game tree per spot, so this stops a wide tree from OOM-ing colleagues.

## Fanning a bulk tier across the fleet

A `tables` tier (`manifests/all-1755.toml`, `manifests/lines-*.toml`) is one
sequential solve per flop — embarrassingly parallel across *boxes*, not
threads (a second solve on one box is a wash: memory-bandwidth-bound, see
caveat 2). `solve-gen tables` splits a manifest across processes with
`--stride N --offset K`: box K solves only the flops where `i % N == K`, so
the boxes produce **disjoint** sets and the per-formation `header-<hash>.json`
is a byte-identical idempotent write everywhere — merging is a plain `rsync`.

The blocker used to be RAM: an f32 solve is 14–24 GB RSS, so a 16 GB worker
OOM'd. 16-bit storage is now the **default** (half the RSS, ~12% faster, same
exploitability — the old `--compress` flag is gone). That fits srp-* formations
on a 16 GB box; grounded limped lines (high SPR → deep tree) run larger and some
won't fit a small worker at all. So the solver now **measures each flop before
allocating and skips any over a memory budget** — `--max-mem <GB>`, else 80% of
the box's current `MemAvailable`. A skipped flop leaves no `.jsonl`, so a
larger/less-loaded box picks it up: the fleet auto-partitions by free RAM.

The fleet is N boxes → `--stride N`, one distinct offset each (example: 3):

| offset | host | notes |
| --- | --- | --- |
| 0 | main box (has the bulk store) | writes straight to it; mops up skipped flops |
| 1 | worker A | local/shared `--out`; budget auto-skips flops it can't fit |
| 2 | worker B | local/shared `--out`; budget auto-skips flops it can't fit |

Each remote already has a checkout at `~/src/poker-trainer` (ranges and
manifests are committed) — `git pull`, then run. It must pass `--out <dir>`
(a local disk, or a big shared volume if the worker has one): the default
`data/tables` symlink into the bulk store only exists on the main box.

```sh
# On each worker (offset 1..N-1), in ~/src/poker-trainer: git pull, then —
# The in-job budget (default: 80% of MemAvailable) skips any flop too big for
# THIS box — resumable, the mop-up / main box gets it. Omit --max-mem to take
# the default; the MemoryMax scope is a cheap belt-and-braces backstop.
systemd-run --user --scope -p MemoryMax=50% \
  scripts/idle-run.sh cargo run -p solve-gen --release -- tables \
    --manifest manifests/all-1755.toml --no-save-bins \
    --stride 3 --offset 1 --out ~/poker-tables

# On the main box (offset 0), same manifest, default --out (the bulk store):
scripts/idle-run.sh cargo run -p solve-gen --release -- tables \
  --manifest manifests/all-1755.toml --no-save-bins \
  --stride 3 --offset 0
```

Then collect the remotes into the bulk store and run the mop-up pass on the
main box:

```sh
scripts/collect-shards.sh worker-a:poker-tables worker-b:poker-tables

# Mop-up = run the FULL manifest (no --stride) once on the main box (the most
# memory, so it clears flops the smaller workers skipped). The per-flop .jsonl
# gate skips everything the fleet produced and solves only leftovers — this
# doubles as the completeness check.
scripts/idle-run.sh cargo run -p solve-gen --release -- tables \
  --manifest manifests/all-1755.toml --no-save-bins
```

This makes the fleet self-partitioning: a small worker skips the handful of
wide, high-SPR flops it can't fit, and the big main box mops them up (the
`SKIPPED:` journal lines show what each box deferred). srp-* flops top out
around 12 GB compressed, but grounded limped lines go well past that — the
budget check, not a fixed cap, is what keeps every box safe. Don't build a
restart-supervisor unless a wedge actually recurs.

### Known cost of fixed striding (and the one change that would fix it)

A fixed `--stride` pays twice: a fast box finishes its residue and idles while
the slow ones grind out the tail, and every flop a small box skips waits for
the mop-up. Neither needs a scheduler. Today's answers are manual: when a box
finishes, collect, then point it at the slow boxes' residues with a wider
stride (the gate skips what is done); and the mop-up clears the skips.

If this ever matters, the fix is a **claim-aware gate**, not a central queue:
make the gate also skip a flop whose in-progress `<flop>-<hash>.jsonl.<pid>.tmp`
is younger than a few hours. Workers that share one `--out` then need no
stride at all — each takes the next unclaimed flop, fast boxes naturally do
more, and a big-memory box naturally absorbs what a small one skipped (a skip
leaves no claim). A stale `.tmp` from a dead worker ages out on its own. The
prerequisite is topology, not code: every worker must write the same store
(one worker cannot write the NFS pool, the main box does not mount it), so
until the fleet shares a volume this stays a note. Measured 2026-10-03 (mtt89 rebuild,
4-way stride): two 45 GB boxes at `--max-mem 26` skip almost nothing; the tail,
not the skips, is the waste.

## Surviving disconnect

- Run inside `tmux`/`screen`, or detach with
  `setsid nohup scripts/idle-run.sh cargo run -p solve-gen --release >run.log 2>&1 < /dev/null &`.
- The run is one-shot and the output is regenerable, so a dropped session just
  means re-running it — nothing to resume.
- `setsid` is the part that shields a detached run, not `nohup`. solve-gen
  installs a SIGHUP handler, which overrides the `SIG_IGN` `nohup` sets, so a
  hangup reaching the process drains it rather than being ignored. `setsid`
  detaches the controlling terminal, so no SIGHUP is sent in the first place.

The `scripts/poker-worker@.service` user service splits stop from restart, and
the signal each uses is chosen deliberately.

`systemctl --user stop` sends SIGTERM to the whole worker cgroup, releasing its
resources immediately. solve-gen leaves SIGTERM at its default disposition, so
this is a kernel kill that needs no cooperation — which is the point, because
the drain flag is only read between flops and so could never preempt a solve
already in flight. The unfinished flop remains absent because publication is
tmp+rename, so the `.jsonl` resume gate re-solves it on the next run. A stop
job does not trigger `Restart=on-failure`.

`systemctl --user restart` instead sends SIGHUP, which solve-gen handles as a
drain, and waits without a deadline for the current flop to publish before
replacing the process. The manifest then continues from the next unfinished
flop, making restart nearly a no-op for live work. Escalate a drain that will
not finish with a second signal, `systemctl --user kill --signal=SIGHUP`.

Why HUP for the graceful path when TERM is the usual choice: HUP already means
"the controlling process went away", so an orderly wind-down is its natural
reading, while TERM is left free to mean stop *now*. The payoff is that both
signals sit in systemd's clean-exit set (SIGTERM, SIGINT, SIGHUP, SIGPIPE), so
neither path parks the unit in `failed` — SIGKILL is not in that set, and using
it for stop meant every ordinary toggle needed a `reset-failed`. Keeping
SIGKILL out of routine use also keeps it meaningful: an actual SIGKILL now
signals a genuine abnormal death for `Restart=on-failure` to act on, rather
than being whitelisted as success.

For the drain to work at all, solve-gen must be the unit's *main* process, so
`ExecStart` names the built binary rather than going through `cargo run`. When
the main process exits while the cgroup still has members, systemd advances to
its `FINAL_SIGTERM` phase and sends `KillSignal=` — SIGTERM, "stop now" — to the
survivors. A `cargo` wrapper dies instantly on SIGHUP, so it turned every
restart's drain into a stop; measured, the SIGHUP and the SIGTERM landed in the
same millisecond. Two smaller wins came with it: no rebuild can start while a
drain is in flight, and a snap-packaged cargo no longer escapes `MemoryMax`.

The cost is that `cargo build -p solve-gen --release` is now a step you run
yourself before `start` or `restart`; a missing binary just fails `ExecStart`
with 203/EXEC and names the path. That also enforces the ordering this change
needs — deploy the binary before the unit file. A new unit against an old
binary sends `stop` the signal that binary still treats as a drain, and
`TimeoutStopSec=infinity` would then wait forever; the reverse mismatch is harmless.

A foreground `tables` run drains the same way on Ctrl-C or SIGHUP, and prints
that contract when it starts. Signal twice to give up on the drain and exit
now, discarding the in-flight flop — the `.jsonl` gate re-solves it next run.
Both decisions are made inside the signal handler, because these runs are
`chrt --idle 0`: a receiver thread gets starved for minutes on a busy box, and
signals arriving in that gap coalesce.

## Etiquette

Check who is on first (`w` / `who`), prefer nights/weekends for full-throttle
runs, and give a heads-up before a long job. The `data/solutions/*.json` files
are regenerable from `solve-gen`, so don't hoard old copies — delete and re-make
when needed.
