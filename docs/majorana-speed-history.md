# Majorana speed history

[Published report](https://kakkoidev.github.io/agentbench/reports/majorana.html)
combines the original Metal port and the later adapter/DSpark campaign. They are
separate workloads. Its generator computes rates and elapsed times from retained
trials, and links the successful and rejected experiments.

```mermaid
flowchart TD
    A[CPU fallback: missing trellis Metal operations] --> B[Implement both trellis operations on Metal]
    B --> C[Move the large output head onto the GPU]
    C --> D[Word loads, shared tile decoding, SIMD reuse]
    D --> E[Separate prompt matrix path from single-token decoding]
    E --> F[Reduce transform and dispatch overhead]
    F --> G[Validate against CPU-reference operations]
    G --> H[Separate follow-up: repair thinking-off and tool lifecycle]
    H --> I[Verify DSpark proposals and measure real code completion]
    I --> J[Repeat independent agent tasks: still needed]
```

Rebuild without running inference:

```sh
.venv/bin/python scripts/majorana_speed_report.py
```

Inputs: `published-results/raw/majorana-1/` (original port),
`published-results/majorana-20261213/` (reviewed and sanitized later campaign).
The earlier `scripts/majorana_report.py` and `site/reports/majorana-1.html` remain
the detailed port reference. The new report does not replace or rewrite them.

Treat the port's short diagnostic probes as engineering evidence, not repeated
coding benchmarks. Do not multiply their speedup by the later API speedup, mix
prompt throughput with generation rate, or count unfinished reasoning as a
completed code task. The corrected tool lifecycle was validated after timing;
a frozen-build repeated benchmark of the final installed configuration remains
future work. Retain failed proposals and raw test outcomes when evaluating it.
