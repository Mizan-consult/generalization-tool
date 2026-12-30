# minimal-fail — synthetic FAIL example (exit 1)

Invented names only. Two findings, demonstrating verdict
precedence (FAIL dominates INCOMPLETE):

- candidate pauses 6 steps with gate `max_pause_run: 3` →
  `pause_must_exit: pause run of 6 steps` (rule class);
- both `run.json` files omit `gate_sha256` →
  `gate_unpinned: run manifest carries no gate hash; criteria not pinned before run`
  (incomplete class).

Overall verdict is FAIL (exit 1) while the incomplete finding stays
visible. The two sides declare different `agent_file` hashes, so
no `identical_agent_file` finding is produced.

```sh
./generalization --candidate examples/minimal-fail/candidate \
    --baseline examples/minimal-fail/baseline \
    --gate examples/minimal-fail/gate.json \
    --allowlist examples/minimal-fail/allowlist.json \
    --out /tmp/out-minimal-fail
# expected: exit 1, verdict FAIL
```
