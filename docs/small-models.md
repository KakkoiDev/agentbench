# Making small models work: method over size

Started 2026-12-10. The philosophy behind agentbox's work on small local models (LFM2.5-8B-A1B first), what we tried,
and what the evidence says. Updated after every round.

## The idea

An 8B model already has the raw ability for most everyday coding: it reads code, knows the language, writes correct
small functions. What it lacks is **method**. A person who is no genius still solves hard problems by going step by step,
stating one hypothesis at a time and confirming it before moving on. A small model that runs a step in seconds can do
the same, many times faster than a person, if something gives it the method.

So the harness gives the method, and training can later make it a habit:

1. **Ability is there; reliability is not.** LFM solves every 1-minute task (5/5) and falls apart on 3-minute ones
   (0-1/5). Across 9 runs it solved some 2-minute tasks 3 or 4 times and others never. A task it solves sometimes is a
   method problem, not an ability problem.
2. **Confident, not short.** Thinking caps made both LFM and Inkling worse. The waste is not thinking; it is
   needless doubt: re-checking what is settled and guessing what a tool could show for certain. On ladder rung 3, LFM's
   thinking was 23% tracing examples by hand, 13% quoting the spec back, 11% code written in its head, and doubts like
   "maybe the test expects..." instead of opening the test (`benches/doubt_meter.py`). Inkling did the same tasks with
   1/18 of the words.
3. **Trust the tools.** A small model is bad at predicting what code does (open models score 44-47% at predicting
   program output, CRUXEval) and good at calling tools. Every check is a tool call: run it, read it, print it.
4. **Fail confidently.** A wrong hypothesis that a test refutes in five seconds is progress. A right one that the model
   is too unsure to act on is a timeout.
5. **Smallest things first.** Each rung of the ladder must be 5/5 in every run before the next. A method that is not
   reliable on 1-minute jobs will not save 5-minute ones.

## The method (the card)

The harness (agentbox `step-cards`, `AGENTBOX_CARDS=1`) keeps the state, so the model does not have to hold it in its
head:

- **plan**: a tool. The first call sets the goal (one sentence) and the todo list (every requirement, including ones no
  visible test checks); later calls tick items done. It answers with the notebook.
- **The card rides in every call**: each file and test tool takes `hypothesis` (what the model believes, that this call
  can prove wrong), `expect` (what the call will show if it is right) and `learned` (what the last result showed:
  confirmed / refuted / new, one line).
- **The notebook**: goal, todo state, facts learned, the last card, and what to do next, shown to the model every turn.
  It is marked true, so the model does not re-check it.
- **Clean context**: old tool output is shortened; the notebook holds what was learned from it.
- **Escape hatch**: two refuted hypotheses in a row and the notebook says to step back: re-read the requirement and the
  test, list confirmed facts, form a new hypothesis from those.

## What the research says

A literature check (2026-12-10; sources in the round notes below) mostly supports the method:

- Supported: hypothesis, experiment, log (Zeller's scientific debugging); reading and running the tests first
  (Agentless); a harness-held todo list repeated at the end of the context (Manus); masking old observations
  (SWE-agent: last 5 observations 18.0% against 15.0% for full history; simple masking matched LLM summaries at half
  the cost); acting through tools rather than reasoning alone (ReAct, CodeAct).
- Small models: self-correction without outside feedback does not help them (Reflexion: no gain on a small model;
  "self-correction is an emergent quality of larger models"); execution feedback does (Self-Debugging, up to +12%).
- Format: strict output formats degrade reasoning; teach with an example, keep the format loose. We saw this directly.
- To add: a final look-back (one real check per todo item before finishing: 29.6% of SWE-bench patches that pass the
  tests behave differently from the reference fix); a clean restart with only goal, todo and facts after repeated
  failure (in SWE-agent an edit's chance of eventually succeeding falls from 90% to 57% after one failed edit);
  selection by tests (S*: a 7B model above a 32B one on LiveCodeBench).
- Unproven: whether writing a prediction (`expect`) before acting helps small models (PreAct tested GPT-3.5/4 only). We
  keep it as a surprise detector and will A/B test it.

## Rounds

### Round 1 (2026-12-10): ladder rung 1, LFM2.5-8B-A1B on Ollama

Baseline without cards: 5/5, 5/5.

| Version | Rung 1 | What went wrong, what changed |
|---|---|---|
| Card as text lines, hidden thinking off (empty thinking block prefilled) | 1/5 | wrote the card as a JSON object and made no call |
| Same, hidden thinking on | 0/5 | the text card format itself set off LFM's JSON habit; the card moved into the tool calls |
| Card in tool arguments, example calls in the prompt | 0/5 | copied the prompt's example calls written as text; example removed |
| No example | 0/5 | wrote its plan as JSON text instead of calling plan; the harness now turns that JSON into the call |
| Plan JSON becomes the call | 3/5 | 20 calls refused for missing card fields; made optional |
| Optional card fields | 1/5, 3/5 | done sent as a number or string (plan refused 9); the card overhead runs into the 60 s limit |

Findings so far:
- Hidden thinking per turn fell from 8-25k characters to about 300-800 with the method in the prompt.
- Ollama ignores the thinking switch for LFM; prefilling an empty thinking block works through the API but LFM then
  stops making real tool calls.
- LFM's strongest habit is JSON: anything structured that is not a tool call comes out as JSON text. Structure has to
  live in tool calls, and the harness has to turn its JSON into the call it meant.

| Plan written as JSON becomes the call; card fields loose | 5/5, 3/5 | timeouts: LFM called plan 4-5 times a task as a thinking pad and cd'd to the run folder |
| Goal set once (a repeated plan is told to act); a cd above the task folder goes to it | 3/5, 4/5 | timeouts; LFM writes its whole state as one JSON object each turn, with no call |
| That JSON state with a tool_call field becomes the call | 3/5, 2/5 | timeouts: restating the state every turn doubles its output |
| Plan only for multi-requirement tasks (tried, then undone) | 2/5, 2/5 | no better |

Owner's decision (2026-12-11): **one technique, and no time pressure.** Correctness first: run rung 1 with 5 minutes a
task instead of 1 and see whether the method brings better results at all; optimise speed later. The technique is the
full card method above (plan first, card in every call, notebook, JSON state turned into the call).

What the 1-minute rounds taught:
- LFM's natural "card" is one JSON object holding its whole state (learned, hypothesis, expect, todo, done, plan). The
  method should take that form, not fight it; the harness turns it into the call and the notebook.
- The method costs turns: 7-16 tool calls where the bare model used 3. On 1-minute tasks that cost is the whole
  difference; whether it pays on longer tasks is what the next rounds measure.

### Round 2: 5 minutes a task

| Version | Rung 1 | What went wrong → next change |
|---|---|---|
| Card in every call (cards14) | 4/5, 5/5 | a repeated plan with `done: 0` got the whole notebook back; broken JSON taken as the answer → fixed |
| Card in every call (cards15) | 5/5, (run 2 never started) | the bench's sandbox profile outgrew macOS's 64 KB limit (4,465 test folders in /tmp) → bench and tests fixed |
| One `step` tool, the other tools hidden (step1) | 5/5, 4/5 | only 8 of 46 calls used step; 71 calls to made-up tool names (read, ls, find) once the real ones were hidden |
| `step`, tools visible, harness checks every call (step2) | 4/5, 5/5 | still 25 made-up names: pi registers its own ls/read even when off, and the prompt listed them; write-greet deleted the docstring holding the requirement |
| Only active tools; flat JSON step; edits show removed lines; a todo of actions sent back (step3) | 5/5, 4/5 | fix-vowels passed the tests, kept editing, broke the file; the REMOVED warning flagged corrected code lines and LFM reverted them |
| REMOVED only for docstrings/comments; "tests pass: finish"; a regression shows the passing version (step4) | 4/5, 4/5 | `{"step": {...}}` JSON not converted; args written as `key: value` text; write-greet misread the docstring |
| `key: value` args read; nested step JSON; **docstrings pinned as SPEC**, checked when tests pass (step5) | **5/5, 5/5** | rung 1 passed; 6-31 calls a task, no timeouts |

The `step` idea (owner, 2026-12-11: "cant we just give a card filling tool and let the harness fill the card?"): the
model writes only the thinking half of the card (hypothesis, expect); the harness writes the factual half: what the
result showed, and for a test run whether it matched the expectation (MATCH / SURPRISE), as a fact in the notebook.

Lesson from step1: **never hide a small model's tools.** It does not fall back to the one tool it can see; it guesses the
names it knows from training. The harness now fills the card whatever tool the model calls.

What made rung 1 reliable, in the harness, not the model:
- **Accept the model's own shapes.** LFM writes a step as a call, as flat JSON, as `{"step": ...}`, with args as JSON
  text or `key: value` lines. Each shape the harness refuses is a wasted turn; each it reads is a step done.
- **The harness writes the facts.** Test results are summarised and checked against the stated expectation (MATCH /
  SURPRISE); the notebook keeps them. The model never has to restate what it learned.
- **The harness pins the spec.** Docstrings the model reads go into the notebook as SPEC lines, and passing tests are
  not "done" until the code is checked against them. A small model's todo list is a list of actions, not requirements;
  the spec has to come from the files.
- **Say when it is finished.** Once the tests pass, the notebook says so and asks for the summary; if a later edit
  breaks them, the passing version is shown so it is restored, not rewritten from memory.
- **Never hide tools; never flag a corrected line as lost.** Both made LFM undo good work.

### Round 3: rung 2 (2-minute tasks, 10 minutes each)

| Version | Rung 2 | What went wrong → next change |
|---|---|---|
| step5 (passed rung 1) | 3/5, 3/5 | slug-two-files: 12 rewrites broke the docstring's quoting; 14 replace_lines without start; no test run in 60 calls |
| missing start found; edits that break a compiling file refused; tests run after each edit (step6) | 2/5, 3/5 | sending a todo of actions back looped: 51 refusals, 158 plan calls |
| plan accepts any todo, goals of any type (step7) | 2/5, 4/5 | cart-two-bugs: told to check the SPEC, LFM did it in its head ("Our changes satisfy both") |
| probe each SPEC function with a real call before finishing; MATCH / DIFFERENT on printed values (step8) | 3/5, 3/5 | cart-two-bugs 2/2 now; slug: probes ignored, or made with the visible test's own input |
| probes need an expectation; awkward inputs suggested from the spec's examples; the task text pinned as spec (step9) | 3/5, 2/5 | cart-two-bugs: tests passed at call 22, then 63 run_tests and 48 plan calls until the time ran out |

Per task over the five rounds (10 runs): stack-feature 10/10, top-word 10/10, cart-two-bugs 5/10, parse-duration 1/10,
slug-two-files 1/10. Plain LFM at 2 minutes a task: 9/9, 8/9, 4/9, 0/9, 3/9.

What rung 2 taught:
- **Mechanical help works; instructions loop.** The fixes that stuck do something for the model (find a missing start,
  refuse a write that breaks the file, run the tests after an edit, compare a printed value with the expectation).
  The ones that failed tell it to do something (write requirements, check the spec, finish): each became a loop.
- **Long contexts hurt.** The failing runs are 30-150 calls long, with 8-14k-character thinking turns; the passing ones
  are 10-30. The research's clean restart (a fresh context with only the notebook) is not tried yet.


