# Majorana experiment evidence

Historical campaign labelled 2026-12-13; raw UTC timestamps include December 12. Published December 15. This is an explicitly selected, sanitized archive, not a new benchmark or all private logs.

Sources: retained Majorana experiment directory plus the original Feature Factory archive for the initial failed tool-follow-up. Personal absolute paths were replaced with `${HOME}` and `${EXPERIMENT}`. The manifest retains both original and sanitized SHA-256 hashes. Reproduction scripts are historical records: adapt placeholder paths in a fresh directory; do not execute generated code outside a disposable sandbox.

`server-comparison.json` retains all twelve API trials (including the unfinished baseline), requests, responses and timings. `quality.json` retains their grader verdicts. Original and final tool follow-ups are separate files. Decoder candidates, capacity samples, mixed requests, and recorded runner failures remain separate from the primary coding result.

Run `.venv/bin/python scripts/majorana_speed_report.py` from this repo to regenerate the report and data from these retained trials. No inference or model download is performed. A target checksum exists only in later installed provenance; timing-era and installed binaries differ. The earlier Metal port campaign is separately archived under published-results/raw/majorana-1. Its first step measured 0.64 tok/s and its final valid step 22.13 tok/s; do not conflate those short probes with this repeated API coding experiment.
