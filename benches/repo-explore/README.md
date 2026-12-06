# repo-explore

Finding your way around a big real repository. Asked for on 2026-12-06: "add repo mapping tools ... and repo
exploration benches, with and without the repo graph. Use Reactjs as example and big open source e-commerce repo."

The agent gets a whole repository at a pinned commit and one question. It writes `answer.json`. Nothing is built or
run, so the bench measures only reading and searching. 37 tasks:

| type | what is asked | answer | score |
|---|---|---|---|
| a | find a definition from a description, not from its name | `symbols: ["path::Name", ...]` | 1 if the gold symbol is in the top 5 (the rank is reported) |
| b | every file that calls a function with a distinctive name | `files: [...]` | round(10 × F1) over the top 20 |
| c | a call path as an ordered list of functions | `order: [...]` | round(10 × LCS / max(len)) |
| d | bug localization from a real issue's text | `files: [...]` ranked | round(10 × F1) over the top 5; precision, recall and Acc@5 in hidden.txt |

| repo | pinned commit | snapshot | a | b | c | d |
|---|---|---|---|---|---|---|
| React (github.com/react/react) | 80b1cab39776 (2026-03-31) | 6,841 files, 54 MB | 6 | 4 | 2 | 8 |
| Saleor (github.com/saleor/saleor) | b2782842a8d6 (2025-05-30) | 4,233 files, 63 MB | 6 | 5 | 2 | 4 |

A missing or invalid answer.json scores 0. Paths are normalized: `./`, a leading `react/` or `saleor-<sha>/` folder,
and anything up to `/workspace/` are stripped. run_visible only checks the shape of answer.json and that the listed
files exist.

## The two arms

- **Without the graph:** `agent_bench.py run --bench repo-explore --harness agentbox` (pi's read, bash, edit, write,
  grep, find, ls).
- **With the graph:** `--harness agentbox-graph` adds agentbox's `extensions/repo-graph` (code_explain, code_query,
  code_path, backed by graphify). The tool builds the graph the first time it is used, inside the timed run, so the
  build time counts against that arm. The graph goes to `{tmp}/repo-graph` (ENV `AGENTBOX_GRAPH_DIR`), the run's own
  temp folder, not ~/.cache. The sandbox lets the run read and execute `~/.local/share/agentbox-tools`, where graphify's
  venv and its isolated HOME are.

Every task can be answered with plain grep, find and read. The graph should make the work faster and more complete;
it is not needed to answer.

## Setup

    .venv/bin/python benches/repo-explore/tasks.py setup      # blobless clones in sources/, snapshots in snapshots/
    .venv/bin/python benches/repo-explore/tasks.py validate   # every gold answer scores full marks, an empty one 0

`sources/` and `snapshots/` are gitignored. A snapshot is `git archive <commit>`, so it has no `.git` and no history
that would show the fixes. It has no node_modules or .venv. write_files copies the snapshot into the workspace with
`cp -c -R` (an APFS clone, under a second). The CHANGELOGs in the snapshots were written at the pinned commit, so they
do not mention any later fix. The sandbox (`sandbox.sb`, adapted from aider-polyglot's) blocks reads of this folder:
gold.json, the clones and the snapshots. It also blocks reads of earlier `results/repo-explore-*` runs. The bench gives
its own `diff()` to agent_bench, because the default diff would print the whole repository as added files.

## How the gold answers were made (gold.json)

- **a:** I wrote each description by reading the definition, and checked with grep that the description fits only
  the gold definition. For `react-a6` (isHookName), the description tells the compiler's several copies apart.
- **b:** `grep -rE "(^|[^A-Za-z0-9_.])NAME\("` on the snapshot. For Python, module-qualified calls such as
  `calculations.NAME(` count. Tests, fixtures, migrations, comments and the defining `def` or `function` line are
  dropped. Every file in the list was also checked against `grep -lw`, so imports and comments alone do not count.
  This method does not depend on any graph tool.
- **c:** I read every call site on the path at the pinned commit. The question gives the number of functions and
  describes each step, so there is only one correct order.
- **d:** These came from merged PRs after the pinned commit that close an issue (GitHub `closingIssuesReferences`, or
  "Fixes #N" in the PR body for Saleor). The fix had to change 1 to 4 non-test source files that exist at the pinned
  commit. The fix's own patch on those files had to apply cleanly to the pinned commit (`git apply --check`), so the
  code it changes is still pre-fix in the snapshot. This is weaker than the planned `git diff P <fix>^ -- files` being
  empty. That rule left only 5 React fixes, because files like ReactFiberBeginWork.js change every week. The rule
  dropped issues whose text names a source path, contains a patch, or names a gold file. The gold is the non-test
  source files the fix changed (react-d2 leaves out a DevTools demo-app change). The functions the fix touched
  (from hunk headers) are recorded but not scored. Each task records the issue, the PR and the fix sha in
  `provenance`.

Saleor rarely links GitHub issues to its PRs: 24 of 2,477 merged PRs from 2024-10 to 2026-12 do. So Saleor was pinned
earlier than React, to 2025-05-30, to fit more fixes. After the filters, 4 remained. Others were dropped because the
issue gives the path in a traceback (19258, 19894, 19984), because the fix no longer applies (18115), or because the
request is a feature (17743, 19126). Type (e), code changes graded by tests, is not included: Saleor's tests need
Postgres.

## Provenance

React is MIT licensed and Saleor is BSD-3-Clause. The snapshots are rebuilt locally from the public repositories and
are not committed. The issue texts in gold.json are quoted from public GitHub issues, with links in each task's
provenance.
