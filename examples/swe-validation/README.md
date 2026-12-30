# SWE validation scripts (builder + recover)

Regeneration pipeline for the SWE-trajectory validation trees.
Dataset `nebius/SWE-agent-trajectories`, revision
`68195a1450865274106246d0d0296a1d6807b88e`, split `train`, seed
`20261229`, n=2000 stratified by `model_name × target` (quotas
70b-False 339, 70b-True 339, 8b-False 338, 8b-True 338,
405b-False 338, 405b-True 308; within-stratum rank
`sha256("20261229|{gi}|{instance_id}")`). Held-out repositories are
the bottom 20% by `sha256("20261229|repo|{repo}")` (255 of 1276).
The parquet schema has no `repo` column; repo (split group) is
derived adapter-side from `instance_id` shaped
`owner__repo-prnum` → `owner/repo`. Target is never written into
tool trees.

Scripts take `SWE_VALIDATION_DIR` (default `swe-validation2/`
relative to the working directory); all artifacts stay inside it.
Requires network access to huggingface.co and Python packages
`pyarrow`, `fsspec`, `blake3` (plus `requests` only for the oldest
fetch path, not used here).

## Steps

1. **Recover the sample** (rebuilds the 80,036-row index from the
   pinned revision, re-derives the exact sample, fetches the 2,000
   trajectories, writes `_recovered_sample.jsonl` and
   `_heldout_instances.json`; if `cand-clean/` trees exist it also
   verifies per-cell role/episode boundaries against them):

   ```sh
   python3 examples/swe-validation/swe_recover.py
   ```

   Expected prints: `SAMPLE n= 2000`, models
   `{8b: 676, 70b: 678, 405b: 646}`, targets `{True: 985, False: 1015}`,
   `heldout repos: 255 of 1276`, `trajectories found: 2000`,
   per-cell `role mismatches=0 boundary mismatches=0` (889 cells).

2. **Create the neutral gate** `gate0.json` in the validation dir
   (held-out list from step 1's `_heldout_instances.json`;
   thresholds neutralized so the core is tested, not tuned):

   ```json
   {
     "tuning_games": [], "heldout_games": ["<219 instance ids>"],
     "attestation": "SWE validation gate (declared pre-run, seed 20261229).",
     "min_shots_total": 0, "max_pause_run": 1000000,
     "death_window": 1000000, "max_dodge_run": 1000000,
     "train_seeds": [], "heldout_seeds": [], "min_heldout_envs": 0
   }
   ```

3. **Build trees** (emits all adapter-contract v1 fields at write
   time — `declared_actions_v1`, `expected_cells_v1`,
   `meta.episode_id_v1`, `group_id_v1`, `split_side_v1`,
   `gate_sha256` — no post-hoc patch step):

   ```sh
   python3 examples/swe-validation/swe_validate2.py
   ```

   Expected: `RECONCILE cells=889 steps=108482 episode_runs=2000
   heldout_games=219 groups=469 groups_both_sides=0`, trees in
   `cand-built/` and `base-built/`.

4. **Run the tool** (clean self-compare):

   ```sh
   blood build -o generalization
   ./generalization --candidate swe-validation2/cand-built \
       --baseline swe-validation2/base-built \
       --gate swe-validation2/gate0.json --out swe-validation2/out-built-self
   ```

   Expected: exit 0, `PASS`, zero findings.

The recovered sample data file (`_recovered_sample.jsonl`) is
deliberately **not packaged** — regenerate it with step 1.
