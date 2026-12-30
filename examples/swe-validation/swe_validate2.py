"""SWE validation tree builder (original builder, upgraded).

Emits, at write time, the full adapter contract v1 per cell:
  run.json: games, salt, gate_sha256, declared_actions_v1,
            expected_cells_v1, group_id_v1, split_side_v1
  steps.jsonl rows: step (continuous per cell, from 1), tool (role),
            meta {intent, events, episode_id_v1 = "a<attempt index
            within cell, gi order>"}

Inputs (all in $SWE_VALIDATION_DIR, default swe-validation2/):
  _recovered_sample.jsonl  2,000 sampled rows (seed 20261229, revision
                           68195a1450865274106246d0d0296a1d6807b88e):
                           gi, instance_id, model_name, target,
                           exit_status, trajectory, repo (derived
                           owner/repo from instance_id; the parquet
                           schema has no repo column)
  gate0.json               pre-run gate; heldout_games (219 instance
                           ids) is the declared held-out split,
                           gate_sha256 is its Blake3 hash. The gate
                           file is read, never rewritten.

Outputs: cand-built/ and base-built/ (identical trees), no post-hoc
patch step. Attempt boundaries come from the rows themselves
(attempts aggregated per instance x model in gi order), so episode
ids are written from the same grouping that writes the steps.
"""
import json, collections, os, subprocess, shutil
from pathlib import Path

ROOT = Path(os.environ.get("SWE_VALIDATION_DIR", "swe-validation2"))

try:
    import blake3
except ImportError:
    subprocess.run(["python3", "-m", "pip", "install", "-q", "blake3"], check=True)
    import blake3

rows = [json.loads(l) for l in open(ROOT / "_recovered_sample.jsonl")]
rows_sorted = sorted(rows, key=lambda r: r["gi"])
print("rows:", len(rows), flush=True)

cells_agg = collections.defaultdict(list)
for r in rows_sorted:
    cells_agg[(r["instance_id"], r["model_name"])].append(r)
print("aggregated cells (instance x model):", len(cells_agg), flush=True)
print("attempts:", sum(len(v) for v in cells_agg.values()), flush=True)

def slug(inst):
    return inst.replace("/", "__")

expected_cells = sorted(f"{model}/{slug(iid)}" for (iid, model) in cells_agg)
assert len(expected_cells) == 889

gate_path = ROOT / "gate0.json"
gate_bytes = gate_path.read_bytes()
gate_hash = blake3.blake3(gate_bytes).hexdigest()
gate_cfg = json.loads(gate_bytes)
heldout_instances = set(gate_cfg["heldout_games"])
sample_instances = {iid for (iid, _m) in cells_agg}
assert heldout_instances <= sample_instances, "gate0 heldout instance outside sample"
print("gate0 heldout instances:", len(heldout_instances), "hash:", gate_hash, flush=True)

# cross-check (when present): hash embedded in previously built trees
_probes = sorted((ROOT / "cand-clean").rglob("run.json"))
if _probes:
    embedded = json.loads(_probes[0].read_text())["gate_sha256"]
    print("embedded hash in cand-clean matches gate0:", embedded == gate_hash, flush=True)
    assert embedded == gate_hash

def build_tree(root):
    assert root.name in ("cand-built", "base-built"), root
    if root.exists():
        shutil.rmtree(root)
    step_lines = 0
    for (iid, model), attempts in sorted(cells_agg.items()):
        salt = model; game = slug(iid)
        cell = root / "runs" / "eval" / salt / game
        cell.mkdir(parents=True, exist_ok=True)
        repo = attempts[0]["repo"]
        doc = {
            "games": [iid],
            "salt": salt,
            "gate_sha256": gate_hash,
            "declared_actions_v1": ["system", "user", "ai"],
            "expected_cells_v1": expected_cells,
            "group_id_v1": repo,
            "split_side_v1": "heldout" if iid in heldout_instances else "tuning",
        }
        (cell / "run.json").write_text(json.dumps(doc))
        sp = cell / game / "steps.jsonl"
        sp.parent.mkdir(parents=True, exist_ok=True)
        step = 0
        with open(sp, "w") as f:
            for k, att in enumerate(attempts):
                for t in (att["trajectory"] or []):
                    step += 1
                    f.write(json.dumps({
                        "step": step,
                        "tool": t.get("role", ""),
                        "meta": {"intent": "", "events": [],
                                 "episode_id_v1": f"a{k}"},
                    }) + "\n")
                    step_lines += 1
    return step_lines

for name in ["cand-built", "base-built"]:
    n = build_tree(ROOT / name)
    print(f"built {name}: steps={n}", flush=True)
    assert n == 108482

# reconciliation from what was written
cells = 0; steps = 0; episodes = 0
held_games = set(); groups = collections.defaultdict(set)
for sp in sorted((ROOT / "cand-built").rglob("steps.jsonl")):
    cells += 1
    rows_l = [json.loads(l) for l in sp.open() if l.strip()]
    steps += len(rows_l)
    runs = []
    for r in rows_l:
        eid = r["meta"].get("episode_id_v1")
        if not runs or runs[-1] != eid:
            runs.append(eid)
    episodes += len(runs)
for p in (ROOT / "cand-built").rglob("run.json"):
    d = json.loads(p.read_text())
    groups[d["group_id_v1"]].add(d["split_side_v1"])
    if d["split_side_v1"] == "heldout":
        held_games.update(d["games"])
both = [g for g, s in groups.items() if len(s) > 1]
print(f"RECONCILE cells={cells} steps={steps} episode_runs={episodes} "
      f"heldout_games={len(held_games)} groups={len(groups)} groups_both_sides={len(both)}", flush=True)
assert (cells, steps, episodes, len(held_games), len(groups)) == (889, 108482, 2000, 219, 469)
assert not both
print("BUILD DONE", flush=True)
