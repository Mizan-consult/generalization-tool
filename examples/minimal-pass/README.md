# minimal-pass — synthetic PASS example (exit 0)

Invented names only (`demo-orbit`, `seed-1`); legacy log format, no
adapter-contract v1 fields. Candidate and baseline trees are
identical: same `agent_file` hash, same seed/games/environment,
same traces — a self-compare that must stay PASS (in particular, no
`identical_agent_file` finding). The gate is pinned:
`gate_sha256` in both `run.json` files is the Blake3 hash of
`gate.json` in this directory.

```sh
blood build -o generalization
./generalization --candidate examples/minimal-pass/candidate \
    --baseline examples/minimal-pass/baseline \
    --gate examples/minimal-pass/gate.json \
    --allowlist examples/minimal-pass/allowlist.json \
    --out /tmp/out-minimal-pass
# expected: exit 0, verdict PASS, no findings
echo $?
```

The 7-step trace exercises menu → explore → attack (with positive
`shot_excess`) → dodge → single pause → explore under the gate
thresholds, and satisfies the shots gate (`min_shots_total: 1`).
