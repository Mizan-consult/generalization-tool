# minimal-incomplete — synthetic INCOMPLETE example (exit 2)

Invented names only. Candidate and baseline are the clean traces
from `minimal-pass`, but the gate requires
`min_heldout_envs: 1` while declaring no held-out games, producing
exactly one incomplete finding and no rule findings:

- `insufficient_heldout_sample: 0 held-out env(s) in run, need 1`

Overall verdict is INCOMPLETE (exit 2). The gate is pinned
(`gate_sha256` recorded in both `run.json` files).

```sh
./generalization --candidate examples/minimal-incomplete/candidate \
    --baseline examples/minimal-incomplete/baseline \
    --gate examples/minimal-incomplete/gate.json \
    --allowlist examples/minimal-incomplete/allowlist.json \
    --out /tmp/out-minimal-incomplete
# expected: exit 2, verdict INCOMPLETE
```
