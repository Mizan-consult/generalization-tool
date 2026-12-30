import json, collections, hashlib, os
from pathlib import Path

V2 = Path(os.environ.get("SWE_VALIDATION_DIR", "swe-validation2"))
SEED = "20261229"; N = 2000
REV = "68195a1450865274106246d0d0296a1d6807b88e"
OUT = V2 / "_recovered_sample.jsonl"

import pyarrow.parquet as pq, fsspec

counts = [6670]*8 + [6669]*4
offsets = []
acc = 0
for n in counts:
    offsets.append(acc); acc += n
assert acc == 80036

# 1) rebuild index (light columns only)
idx = []
for i in range(12):
    url = f"https://huggingface.co/datasets/nebius/SWE-agent-trajectories/resolve/{REV}/data/train-{i:05d}-of-00012.parquet"
    with fsspec.open(url, "rb") as f:
        pf = pq.ParquetFile(f)
        cols = pf.schema_arrow.names
        if i == 0:
            print("SCHEMA:", cols, flush=True)
        usecols = [c for c in ["instance_id", "model_name", "target", "repo"] if c in cols]
        pos = 0
        for batch in pf.iter_batches(batch_size=1024, columns=usecols):
            for row in batch.to_pylist():
                row["gi"] = offsets[i] + pos + batches_seen(batch, pos) if False else offsets[i] + pos
                idx.append(row); pos += 1
    print(f"index file {i}: total {len(idx)}", flush=True)

def batches_seen(b, p):
    return 0

print("index rows:", len(idx), flush=True)
assert len(idx) == 80036
if "repo" not in idx[0]:
    print("NO repo column in parquet; deriving repo from instance_id", flush=True)
    def derive_repo(iid):
        if "__" not in iid: return iid
        owner, rest = iid.split("__", 1)
        if "-" in rest:
            head, tail = rest.rsplit("-", 1)
            if tail.isdigit(): rest = head
        return f"{owner}/{rest}"
    for r in idx:
        r["repo"] = derive_repo(r["instance_id"])

# 2) re-derive sample (verbatim quotas from swe_sample.py)
def rankkey(r):
    return hashlib.sha256(f"{SEED}|{r['gi']}|{r['instance_id']}".encode()).hexdigest()

strata = collections.defaultdict(list)
for r in idx:
    strata[(r["model_name"], str(r["target"]))].append(r)
sizes = {k: len(v) for k, v in strata.items()}
order_by_size = sorted(sizes, key=lambda k: -sizes[k])
quota = {k: 333 for k in strata}
for k in order_by_size[:2]:
    quota[k] += 1
for k in quota:
    quota[k] = min(quota[k], sizes[k])
short = N - sum(quota.values())
i = 0
eligible = [k for k in order_by_size if quota[k] < sizes[k]]
while short > 0:
    k = eligible[i % len(eligible)]
    if quota[k] < sizes[k]:
        quota[k] += 1; short -= 1
    i += 1
sample = []
for k, rows in strata.items():
    sample.extend(sorted(rows, key=rankkey)[:quota[k]])
sample.sort(key=lambda r: r["gi"])
print("SAMPLE n=", len(sample), flush=True)
print(" models:", dict(collections.Counter(r["model_name"] for r in sample)), flush=True)
print(" targets:", dict(collections.Counter(str(r["target"]) for r in sample)), flush=True)

allrepos = sorted(set(r["repo"] for r in idx))
def repohash(repo):
    return hashlib.sha256(f"{SEED}|repo|{repo}".encode()).hexdigest()
heldout_repos = set(sorted(allrepos, key=repohash)[: int(len(allrepos) * 0.20)])
print("heldout repos:", len(heldout_repos), "of", len(allrepos), flush=True)
print("sample rows in heldout repos:", sum(1 for r in sample if r["repo"] in heldout_repos), flush=True)
_held = sorted({r["instance_id"] for r in sample if r["repo"] in heldout_repos})
(V2 / "_heldout_instances.json").write_text(json.dumps(_held))
print("heldout instances in sample:", len(_held), "-> _heldout_instances.json", flush=True)

# cross-check against existing clean trees
tree_instances = set()
for p in (V2 / "cand-clean").rglob("run.json"):
    tree_instances.update(json.loads(p.read_text()).get("games", []))
sample_instances = set(r["instance_id"] for r in sample)
print("instances equal:", tree_instances == sample_instances, len(tree_instances), len(sample_instances), flush=True)

def group_of(iid):
    if "__" not in iid: return iid
    owner, rest = iid.split("__", 1)
    if "-" in rest:
        head, tail = rest.rsplit("-", 1)
        if tail.isdigit(): rest = head
    return f"{owner}/{rest}"

repo_by_inst = {}
for r in sample:
    repo_by_inst[r["instance_id"]] = r["repo"]
mismatch = [(iid, repo_by_inst[iid], group_of(iid)) for iid in sample_instances if group_of(iid) != repo_by_inst[iid]]
print("group derivation mismatches vs dataset repo:", len(mismatch), mismatch[:5], flush=True)
multi_repo = sum(1 for iid in sample_instances if len({r["repo"] for r in sample if r["instance_id"] == iid}) > 1)
print("instances with >1 repo value:", multi_repo, flush=True)

# 3) fetch trajectories for sampled gis (parquet scan, trajectory column)
want = {r["gi"]: r for r in sample}
found = {}
for i in range(12):
    url = f"https://huggingface.co/datasets/nebius/SWE-agent-trajectories/resolve/{REV}/data/train-{i:05d}-of-00012.parquet"
    with fsspec.open(url, "rb") as f:
        pf = pq.ParquetFile(f)
        pos = 0
        for batch in pf.iter_batches(batch_size=512, columns=["instance_id", "model_name", "target", "exit_status", "trajectory"]):
            rows = batch.to_pylist()
            for j, row in enumerate(rows):
                gi = offsets[i] + pos + j
                if gi in want:
                    found[gi] = row
            pos += len(rows)
    print(f"traj file {i}: found {len(found)}", flush=True)
print("trajectories found:", len(found), "expected:", len(want), flush=True)
assert len(found) == len(want)

with open(OUT, "w") as out:
    for r in sorted(sample, key=lambda r: r["gi"]):
        row = found[r["gi"]]
        rec = {"gi": r["gi"], "instance_id": row["instance_id"], "model_name": row["model_name"],
               "target": row["target"], "exit_status": row.get("exit_status"),
               "trajectory": row.get("trajectory"), "repo": r["repo"]}
        out.write(json.dumps(rec) + "\n")
print("wrote", OUT, flush=True)

# 4) verify per-cell role sequences + attempt lengths vs cand-clean trees
rows_sorted = sorted(sample, key=lambda r: r["gi"])
cells_agg = collections.defaultdict(list)
for r in rows_sorted:
    cells_agg[(r["instance_id"], r["model_name"])].append(r)
print("aggregated cells:", len(cells_agg), flush=True)
mismatch_cells = 0; mismatch_bounds = 0; checked = 0
for (iid, model), attempts in sorted(cells_agg.items()):
    game = iid.replace("/", "__")
    sp = V2 / "cand-clean" / "runs" / "eval" / model / game / game / "steps.jsonl"
    if not sp.exists():
        continue
    tree_rows = [json.loads(l) for l in sp.open() if l.strip()]
    expect_roles = []
    expect_bounds = []
    for att in attempts:
        traj = found[att["gi"]].get("trajectory") or []
        expect_roles.extend(t.get("role", "") for t in traj)
        expect_bounds.append(len(traj))
    tree_roles = [r.get("tool", "") for r in tree_rows]
    checked += 1
    if tree_roles != expect_roles:
        mismatch_cells += 1
        if mismatch_cells <= 3:
            print("ROLE MISMATCH", model, game, len(tree_roles), len(expect_roles), flush=True)
    # system-split bounds from tree
    bounds = []
    cur = 0
    for r in tree_rows:
        if r.get("tool") == "system" and cur > 0:
            bounds.append(cur); cur = 1
        else:
            cur += 1
    if cur > 0: bounds.append(cur)
    if bounds != expect_bounds:
        mismatch_bounds += 1
        if mismatch_bounds <= 3:
            print("BOUND MISMATCH", model, game, bounds[:5], expect_bounds[:5], flush=True)
print(f"checked cells {checked}: role mismatches={mismatch_cells} boundary mismatches={mismatch_bounds}", flush=True)
print("RECOVER DONE", flush=True)
