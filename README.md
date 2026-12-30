# generalization

Audit tool for agent evaluation runs. It reads harness logs
(`steps.jsonl` + `run.json`) and decides one thing: did this run
generalize, or did it overfit?

## What this is / is not

**Claim limit, stated plainly:** this is a generalization auditor
with a legacy game-log adapter and a SWE-trajectory adapter. It is
**not proven for any agent in general**: the core rules were
validated against these two adapters' log formats and the evidence
in this repo (a legacy game smoke and one pinned SWE sample). A new
adapter must re-validate counts, boundaries, and provenance before
its verdicts mean anything.

It is not a training/eval harness, not a statistical significance
framework (no confidence intervals), and not a judge of agent
quality beyond the declared rules, split audit, and baseline
comparison below.

## Verdict semantics

Tri-state, dominance FAIL > INCOMPLETE > PASS:

| Verdict | Exit | Meaning |
|---|---|---|
| `PASS` | 0 | No rule findings, no incomplete findings, shots gate met, no WORSE cells |
| `FAIL` | 1 | Any rule/agent finding, any WORSE comparison, or shots gate missed |
| `INCOMPLETE` | 2 | Only coverage/provenance findings (missing/unreadable docs, structural trace damage, declaration or assignment mismatches, gate pinning/sample problems, invalid baseline) |

Both finding classes stay visible in the report sections regardless
of the overall verdict: when rule (FAIL-class) and incomplete
findings are both present, the verdict is FAIL (exit 1) and the
incomplete findings remain listed — see
`examples/minimal-fail/`. Report is written to `<out>/report.json`
(full findings) and `<out>/report.md` (static scan grouped by rule
and file with counts, at most 3 examples per group, total line
reconciling to the ungrouped count), and printed to stdout.

## Checks

- Trace rules per trace (pause must exit, death must reach
  menu/restart, exploit must beat the idle baseline, step
  gaps/duplicates scoped per episode, undeclared actions, shot
  evidence), plus a hand-authored abstract model of allowed
  screen/intent moves. Baseline traces are checked symmetrically:
  baseline violations are named `invalid_baseline`, INCOMPLETE
  class, never candidate FAIL. Baseline structural damage keeps the
  incomplete classification.
- Split audit on **both** sides: tuning/held-out leakage by declared
  group (`split_leakage` / `baseline_split_leakage`), candidate vs
  baseline assignment disagreement (`split_assignment_mismatch`),
  declared tuning games/seeds, minimum held-out envs, and gate
  pinning (`gate_unpinned` / `gate_changed_after_run`).
- Agent identity: when both sides declare the same `agent_file`
  hash, the recorded seed/games are comparable and there is no
  recorded environment conflict (recorded environments equal, or
  env absent on both sides), but the run traces differ,
  `identical_agent_file` is named as an
  incomplete finding (attribution caution). Identical trees in
  self-compare, and pairs recorded under different conditions,
  never trigger it.
- Static scan of a repo tree for game names and magic numbers, with
  dated exceptions in the allowlist file. Skipped entirely when
  `--repo` is not given.
- Candidate vs baseline stats (deaths, rewards — the harness
  `meta.tick_credit` sum — shots, played steps) per env/salt plus
  totals.

## Protocol v1 fields (adapter contract)

Declared by the producing adapter in `run.json` / step rows; the
core consumes them, legacy trees without them keep legacy behavior:

| Field | Where | Meaning |
|---|---|---|
| `declared_actions_v1` | `run.json` | Action vocabulary for the run. Absent = protocol default tool set. First declared list wins; disagreeing docs are a named conflict, never silently unioned. |
| `expected_cells_v1` | `run.json` | Expected `"salt/game"` cells. Present cells not declared are `unexpected cell:`; declared cells are loaded exactly and matched against the baseline (unmatched = named missing-cell incomplete lines, never WORSE). Absent = legacy cartesian salts × games loading. |
| `meta.episode_id_v1` | step `meta` | Episode (attempt) boundary id per step. Step-sequence checks reset at boundaries; a reappearing id is structural `episode_id_reuse`. Absent = one legacy episode. |
| `group_id_v1` | `run.json` | Declared split group (e.g. repository) for the cell's game(s). The core never parses a group out of a game/instance name. |
| `split_side_v1` | `run.json` | `"tuning"` or `"heldout"` for that group. Same group on both sides = split leakage. Absent = legacy gate-list split audit. |
| `gate_sha256` | `run.json` | Blake3 hash of the gate file, recorded by the producer **before** the run. Absent = `gate_unpinned`; different from the `--gate` file given = `gate_changed_after_run`. |

Also consumed when present: `agent_file` (agent code hash,
top-level in legacy `run.json`).

## Build and run

Requires Blood 0.0.25 (developed and tested against it; Blood is
pre-1.0 and breaking changes are possible). Download the
`blood-0.0.25-<platform>` archive (linux-x86_64, linux-arm64,
macos-arm64, or windows-x86_64) from the
[Blood v0.0.25 release](https://github.com/anomalyco/blood/releases/tag/v0.0.25),
verify it against `SHA256SUMS.txt` in the same release, extract
it, and put the `blood` binary on PATH. Upstream source:
<https://github.com/anomalyco/blood>. Native build/test
additionally need Clang 16+ and `lld` on PATH (or set `BLOOD_CC`);
without them `blood build` stops at the C compile stage and the
native test lane refuses tests instead of running them — read the
`executed=`/`passed=`/`refused=` counts, not only exit codes. The
VM lane needs neither.

```sh
blood check .
blood test --engine vm   # pure-logic tests, no filesystem
blood test               # native lane (needs Clang/lld)
blood build -o generalization
./generalization --candidate <run-dir> --baseline <run-dir> \
    --repo <tree-to-scan> \
    --gate config/gate.json --allowlist config/allowlist.json \
    --out out
```

- `--candidate` / `--baseline`: run trees (self-compare = same tree
  both sides). `--repo` optional; without it the static scan is
  skipped. `--gate` defaults to `config/gate.json`, `--allowlist`
  to `config/allowlist.json` (relative to the working directory).
  The shipped `config/` files are generic examples naming no
  experiment; pass your own for a real run.
- `GEN_TODAY=YYYY-MM-DD` sets "today" for allowlist expiry. If
  unset it defaults to 1970-01-01, so exceptions never expire —
  set it in CI.

Input layout (what the harness writes):

```
<run>/runs/eval/<salt>/<game>/run.json
<run>/runs/eval/<salt>/<game>/<game>/steps.jsonl
```

## Legacy game mode

With no v1 fields, loading is cartesian over the manifest's
salts × games, the action vocabulary is the protocol default tool
set, and the split audit uses the gate's game/seed lists. A cell
directory whose `run.json` is missing or undecodable is named
(`missing_run_doc:` / `unreadable_run_doc:`) as an incomplete
finding; its steps are still loaded and checked. Synthetic
legacy-format examples with pinned gates live in
`examples/minimal-pass/` (exit 0), `examples/minimal-fail/`
(exit 1), and `examples/minimal-incomplete/` (exit 2).

## Reproducing the SWE validation

Dataset `nebius/SWE-agent-trajectories`, revision
`68195a1450865274106246d0d0296a1d6807b88e`, seed `20261229`,
n=2000 stratified sample, neutralized thresholds, target hidden
from the tool trees. Full steps in
[`examples/swe-validation/README.md`](examples/swe-validation/README.md).
Expected clean self-compare: exit 0 PASS, 889 cells / 108,482
steps / 2,000 attempts / 219 held-out envs / 469 groups, zero
group overlap. (The recovered sample data file itself is not
packaged; regenerate it with the recover script.)

## Known limits / lacking

- **Claim limit** (see above): validated on the legacy game-log
  adapter and the pinned SWE sample only; not proven any-agent.
- **No version/label field** in legacy `run.json` (keys are:
  `agent`, `agent_file`, `commit`, `cpus`, `env`, `env_not_recorded`,
  `failed`, `finished`, `games`, `games_json`, `host`, `load_end`,
  `load_start`, `minutes`, `seeds`, `started`, `uncommitted`). The
  `identical_agent_file` rule therefore uses the narrowest honest
  proxy: identical `agent_file` hash on both sides, **and**
  comparable recorded seed/games with no recorded environment
  conflict, **and** differing traces. No field was invented silently.
- Assignment mismatch requires **both** sides to declare split
  assignments; a declared-vs-legacy pair produces no mismatch lines
  (legacy compatibility).
- Baseline traces get trace-rule checks (named `invalid_baseline`),
  but the hand-authored modelcheck is candidate-only.
- A cell whose `run.json` is missing or unreadable is named
  incomplete, but its steps are still loaded, checked, and counted
  in stats; the cell is not excluded.
- Markdown scan grouping does not change JSON findings (JSON always
  carries the full ungrouped list).
- `modelcheck` transitions are hand-authored, not extracted from
  any planner; drift is possible.
- The adapter maps a subset of harness `meta` keys; absent values
  normalize to zero/empty in records (not "unknown"). `score`/
  `state`/`value` are null in legacy logs, so no reward-total field
  check exists.
- VM tests cover pure logic only; filesystem paths (`main`,
  loaders, report writing) run only on the native lane. Disk
  fixtures in `tests/golden/` are for external/native runners and
  are not read by the VM tests.
- SWE group derivation assumes instance ids shaped
  `owner__repo-prnum` (the parquet schema has no `repo` column);
  it reproduces all declared counts (469 groups, 219 held-out
  instances, zero overlap).

## Layout

| File | Role |
|---|---|
| `src/main.blood` | CLI, wiring, verdict policy, exit code |
| `src/adapters/game_log.blood` | harness log format -> records |
| `src/trace_rules.blood` | per-trace invariant rules |
| `src/modelcheck.blood` | hand-authored screen/intent model |
| `src/split_audit.blood` | tuning/held-out leakage + gate pinning |
| `src/static_scan.blood` | game-name / magic-number scan |
| `src/stats.blood` | per-env summaries, baseline comparison |
| `src/manifest.blood` | run documents -> manifest |
| `src/perturb.blood` | metamorphic transforms (library) |
| `src/report.blood` | JSON/Markdown report writers |
| `src/ingest.blood` | JSONL line reader |
| `config/` | generic example gate/allowlist (no experiment data) |
| `examples/minimal-{pass,fail,incomplete}/` | synthetic legacy-mode runs with pinned gates (exits 0/1/2) |
| `examples/swe-validation/` | SWE builder + recover scripts |
| `tests/golden_tests.blood` | VM tests (pure logic) |
| `tests/golden/` | fixture traces for external/native runners |

## License

Apache License 2.0 — see `LICENSE` (Copyright 2026 Mo'men Mohsen)
and `NOTICE`.
