# UI research, December 2026: OpenUI, Open WebUI and terminal UIs

Asked for on 2026-12-07:

> "look at those projects to see how we could improve our visual-core, pi workstation kit and others with
> https://github.com/thesysdev/openui https://github.com/open-webui/open-webui" and "look for UI/TUI improvements that
> would be possible".

Read-only research. Nothing was installed and no model was run. Both repositories were shallow-cloned into a scratch folder and read.

| Source | Revision read |
|---|---|
| thesysdev/openui | `92307648` (2026-12-06), spec 1.0 / language 1.1, `@openuidev/lang-core` 1.2.1 |
| open-webui/open-webui | `926f826e` (2026-11-25), v0.13.5 |
| visual-core | `~/Code/visual-core-libs-2026-12` @ `dd3ec83` |
| Pi WorkStation | `~/Code/pi-local-harness-libs-2026-12` @ `1c8e92a` (kit with UI SDK 0.1.0-beta.24) |
| agentbox | `~/Code/agentbox-stack-reuse` (`lib/new.mjs`, `docs/stack-and-reuse.md`) |
| Minimaton | `~/Code/minimaton/main` @ `64647a4` |
| TUI libraries | GitHub API metadata (licence, stars, last push) on 2026-12-07, plus Textual's source tree |

Labels used below: **Read** means I read the source file named. **Unverified** means I am going on the project's own
docs or general knowledge and did not check the code. This is not legal advice: the licence sections say what the
files say.

Earlier work: `pi-local-harness/docs/reports/outside-tools-study-2026-10-30.md` §4 already looked at OpenUI as a
possible dependency ("Ignore as a dependency. Adapt one idea", idea OUI-1). This report agrees and goes further.
OpenUI now has a written, framework-free spec with conformance fixtures, so we can implement the *language* ourselves
without taking its React runtime.

---

## 1. What each project is, licence, and what we can reuse

### 1.1 OpenUI (thesysdev/openui)

**What it is.** "Generative UI": the model answers with a small UI program instead of (or as well as) prose, and the
client draws it while it streams in. Everything rests on **OpenUI Lang** (`spec/overview.md`, `spec/language.md`,
`spec/prompt.md`, Read):

```openui-lang
root = Card([header, chart])
header = Header("Monthly Revenue", "Last 6 months")
chart = BarChart(labels, [series])
labels = ["Jan", "Feb", "Mar", "Apr", "May", "Jun"]
series = Series("Revenue", [12000, 15000, 14000, 18000, 21000, 25000])
```

- **One statement per line**, `name = Component(positional args)`. Names can be used before they are defined
  (hoisting), so the model writes the layout first and the data last. A name that has not arrived yet means "not yet"
  and does not count as an error (overview §2.2).
- **Streaming.** The client re-parses the whole text on every chunk. The parser closes open brackets and strings, so
  every prefix is a valid page (overview §2.3, language §4).
- **Forgiving.** A mistake removes only the smallest broken statement. Errors come out as
  `{source, code, statementId, message, hint}`, with hints like "Available components: BarChart, LineChart, Table"
  that are meant to go back to the model (overview §2.12, language §8).
- **Incremental editing.** To change a page, the model resends only the changed statements, and the host merges them
  by name (overview §2.6).
- **Actions** `@ToAssistant(text, context)`, `@OpenUrl`, `@Set`, `@Reset`, `@Run`. **Forms** have validation rules.
  There are also **`$state`** variables, **expressions**, built-ins (`@Filter`, `@Sort`, `@Each`, `@Sum`...), and
  **Query/Mutation** that call tools the host provides (overview §2.4–2.11).
- **How the model picks components.** It does not choose freely. The host's component library (Zod or JSON Schema,
  a **LibrarySpec**) is turned into a deterministic system prompt that lists every component signature, e.g.
  `Button(label: string, action?: ActionExpression, variant?: "primary" | "secondary")`, optionally grouped by
  `componentGroups`. The model can use only those names. The prompt teaches only the features the client supports
  (prompt.md §2, §4, §5). Their reference prompt (`benchmarks/system-prompt.txt`) is 13 KB, about 3.3k tokens.
- **Message protocol.** A stored reply is plain text with host marker lines `]]>openui:content`, `]]>openui:context`
  (form values and click data as JSON) and `]]>openui:end` (a reply without `end` was cut off). The model never sees
  these lines (overview §4, prompt.md §7).
- **Inline mode.** Prose plus fenced `openui` blocks in one chat reply (prompt.md §4.2 `inlineMode`).
- **Conformance fixtures.** 144 files under `spec/fixtures/1.0/`: `input.oui` (or `chunks.json` for streaming) plus
  `expected.json`, covering grammar, entry, streaming, editing, state, actions, evaluation and errors. The fixtures
  are written so that "a client in any language" can check itself against them (Read).
- **Runtimes.** `lang-core` is framework-agnostic TypeScript. Renderers exist for React (the main one), Vue, Svelte,
  Angular and Swift. `browser-bundle` is a script-tag build that **bundles React and ReactDOM**
  (`packages/browser-bundle/README.md`, Read).
- **Hosted parts:** OpenUI Cloud/Gateway (models), Autofix (a hosted repair API, `docs/content/docs/autofix.mdx`) and
  observability-cloud. They also ship an example of a Pi coding agent with a genUI front end that runs on OpenUI Cloud
  (`examples/harnesses/pi/README.md`, Read).
- **Their benchmark** (`docs/content/blog/generative-ui-benchmark.mdx`; first-party, as the post says): OpenUI Lang
  matched JSON formats on validity and used about half the output tokens (README table, measured with GPT-5's
  tiktoken). The weakest model in it, "Qwen3.8 2.4T", produced the most empty responses. **Nothing was measured on
  small local models.**

**Licence: MIT** (`LICENSE`, "Copyright (c) 2011-2024 Thesys Inc."; `lang-core/package.json` `"license": "MIT"`).

**Reusable:** the spec text and the conformance fixtures, which we can copy as a test suite with the MIT notice, the
format, and code too, as long as the notice is kept. Things to watch (Read):
- `lang-core` runs a **postinstall script that sends pseudonymous install telemetry to PostHog**
  (`packages/lang-core/postinstall.cjs`, `src/telemetry/install.ts:102-105`). `OPENUI_TELEMETRY_DISABLED=1` or
  `DO_NOT_TRACK=1` turns it off. Runtime telemetry is opt-in and never sent from browsers
  (`src/telemetry/runtime.ts`). If we ever vendor it, copy the built `dist/` file and do not `npm install` it.
- The React chat's `@OpenUrl` handler still calls `window.open(url, "_blank")` on the model's URL without the package's
  own `safeUrl` guard (`packages/react-ui/src/components/OpenUIChat/utils/actionMessage.ts:26-28`; `safeUrl.ts` exists
  but is not used there). Exploiting this with a `javascript:` URL was not tested. A renderer of our own must allow
  only `https?:` URLs, as Pi's Markdown already does (`js/message-markdown.mjs`, per the October study).
- `thesysdev/openwebui-plugin` (an OpenUI tool for Open WebUI) has **no licence** (GitHub API `license: null`), so we
  cannot reuse it.

### 1.2 Open WebUI (open-webui/open-webui)

**What it is.** A self-hosted "home for AI": a SvelteKit + Tailwind front end (Vite build) on a Python FastAPI
backend, for Ollama or OpenAI-compatible models and ACP agents. v0.13.5 (2026-11-25) is very broad. Features seen in
the source (Read unless marked):

- **Inline visualizations**: the built-in tool `render_visualization(title, html, libraries)`
  (`backend/open_webui/tools/visualizations.py`). The model writes an HTML/SVG/JS fragment, which the server checks
  (at most 256 KiB, and Chart.js must be declared). The browser shows it **progressively in a sandboxed iframe** with
  a strict CSP (`connect-src 'none'`, no frames or forms; `src/lib/utils/visualizations/frame.ts`). `safeCut.ts` holds
  back half-received tags and entities while streaming. Scripts run once, after the call completes. Theme CSS
  variables (`--owui-*`) are passed in, and `openwebui.sendMessage()` can send a follow-up only after the user
  confirms. The tool's prompt text (in `visualizations.py`) is a good model of "how to tell a model to make compact
  inline UI".
- **Artifacts** (`components/chat/Artifacts.svelte`, an iframe preview of HTML/CSS/JS code blocks with a sandbox
  setting) and **MCP Apps** (`Messages/MCPApp.svelte`: `ui/resource` in a sandboxed iframe, `tools/call` relayed).
- **`ask_user` tool**: 1–3 questions, each with 2–3 options. The first option is labelled Recommended, an "other"
  free-text answer is optional, and there is a timeout (`backend/open_webui/tools/builtin.py:634`,
  `components/chat/AskUserCard.svelte`). There is also `ElicitationDialog.svelte` for MCP elicitation.
- **Structured tool-call display** with running/completed labels and **allow/deny for tool calls**, including
  keyboard shortcuts (`Messages/structuredOutput.ts`, `shortcuts.ts`).
- **Keyboard shortcut registry** (`src/lib/shortcuts.ts`): categories, configurable keys and a shortcuts overlay.
  It covers stop generating, regenerate, copy last code block, copy last response, prompt history up, focus input,
  allow/deny tool call, new temporary chat and toggle dictation.
- **Composer commands** (`MessageInput/Commands/`): `/` prompts and slash commands, `@` models, `#` knowledge.
  **Prompt templates with typed variables**: `{{name | select:options=[...]}}`, plus date, color and range, which
  open a form (`utils/index.ts:1799` `extractInputVariables`, `InputVariablesModal.svelte`). System variables like
  `{{CURRENT_DATE}}` and `{{USER_NAME}}` (`utils/index.ts:1279`).
- **Message branching**: a history tree with `parentId` and `childrenIds`, sibling navigation, and several models
  answering side by side (`Messages/ResponseMessage.svelte:545`, `MultiResponseMessages.svelte`).
- **Context usage meter**: tokens estimated as characters/4 (`utils/contextUsage.ts`) and a Status panel.
- **Citations beside the chat**, voice call overlay, dictation, notes, channels, automations, memory tools, RAG over
  knowledge bases and files, code execution (Pyodide or a terminal), a terminal dock, folder workspaces that read
  `AGENTS.md`/`CLAUDE.md`, an automatic model router (CHANGELOG 0.13.5), a PWA (`/manifest.json` served by
  `backend/open_webui/main.py:3098`), i18n in 25+ languages, and multi-user RBAC.

**Licence: not plain open source; check carefully** (Read: `LICENSE`, `LICENSE_NOTICE`, `LICENSE_HISTORY`).
- Code committed **before** `a76068d6`: MIT. From `a76068d6` up to and including `60d84a3a`: BSD-3-Clause. **After
  `60d84a3a`**: the "Open WebUI License". That is BSD-3 text plus **clause 4**: licensees may not alter, remove,
  obscure or replace any "Open WebUI" branding (name, logo, visual or textual identifiers) "in any deployment or
  distribution", except (i) when no more than **50 end users** have access in any rolling 30 days, (ii) with written
  permission, or (iii) with an enterprise licence. Contributors must sign a CLA. `static/static/BRANDING.md` repeats
  this for the asset folder.
- **What this means for us:** copying current code into Minimaton, the kits or agentbox would bring the branding
  condition with it. The kits are public and other people use them, so it is unclear what "the branding" of a
  copied snippet would be, and nobody can promise the 50-user limit for others. Telling pre-licence-change code from
  later code needs the git history file by file. On top of that, the code is Svelte/TypeScript behind a Vite build,
  which the house rules exclude anyway.
- **Verdict: ideas only, no code.** Every Open WebUI recommendation below is a re-implementation from a description,
  in our own style, with the source cited as inspiration.

### 1.3 Terminal UI options for the tui starter

The tui starter (`kit/starter-tui`) uses **Textual 8.2.8 + textual-serve 1.1.3** (`uv.lock`). Its `app/tui.py` is
91 lines: Header, Input, ListView and Footer, with three keys (Ctrl+D, Ctrl+L, Ctrl+Q). It is tested with Textual's
pilot. agentbox `new tui` builds the same thing (`docs/stack-and-reuse.md` §5).

| Option | Licence | Activity (GitHub, 2026-12-07) | Fit |
|---|---|---|---|
| **Textual** (Python) | MIT | 37.9k stars; latest release v8.2.8, 2026-06-30 | Keep. Python like the web starter, CSS-like styling, pilot tests, runs in a browser via textual-serve. Has a streaming Markdown API (`MarkdownStream` in `src/textual/widgets/_markdown.py`, found by code search; API details unverified), a command palette, themes and SVG screenshots (the last three unverified, from Textual's docs as I know them). |
| textual-serve | MIT | last push 2025-11-01 | Works, but is slow-moving. Keep it pinned. |
| Toad (batrachianai/toad, by Textual's author) | **AGPL-3.0** | 3.5k stars, last push 2026-05 | A chat/agent terminal front end (ACP). **Ideas only**: AGPL code must not go into the kits. |
| Elia | Apache-2.0 | last push 2024-10 (stale) | A keyboard-centric chat TUI for local models, built on Textual. A reference for layout and keys only. |
| prompt_toolkit | BSD-3 | active | A line editor and REPL, not an app framework. Useful only for a "chat in the terminal" REPL. |
| Pi's own TUI (earendil-works/pi `tui` package) | MIT | 125.9k stars, active | agentbox runs inside pi, so agentbox's terminal UI *is* pi's. Improve it with pi extensions, not a new TUI. |
| Bubble Tea (Go) | MIT | 46k stars | The natural choice *if* Minimaton (Go) got a terminal client compiled into its binary. Otherwise it is a second stack. |
| Ratatui (Rust), OpenTUI (TS/Zig; anomalyco/opentui, MIT), Ink (React) | MIT | active | Other stacks, and Ink is React. Not for the house stack. |

---

## 2. Ranked improvements

Ranked by value to the owner (local models, small context) divided by effort. Effort: **S** under a day of agent
work, **M** one to three days, **L** more than three days. Every item keeps the house rules: no React or SPA
framework, no build step, server-rendered pages plus htmx, plain ES modules, pure logic in `logic/`, and blocks and
recipes a small model can copy.

| # | What | Improves | Effort | Source |
|---|---|---|---|---|
| 1 | Sandboxed inline-visual tool for chat | Minimaton chat, Pi workbench, agentbox | M | Open WebUI `tools/visualizations.py`, `utils/visualizations/frame.ts`, `safeCut.ts` (ideas) |
| 2 | "Block Lang": an OpenUI-Lang subset rendered with App Blocks + UI SDK, streamed | UI SDK starters, Pi kit, Minimaton, visual-core | L (M for the subset) | OpenUI `spec/*.md`, `spec/fixtures/1.0` (MIT) |
| 3 | Signature index of App Blocks as a compact, generated prompt | Pi kit (`kit/blocks/build.py`, `harness/blocks.mjs`), agentbox `kit_search` | M | OpenUI `spec/prompt.md` §2, §4, §5 |
| 4 | `ask_user` choice card as a tool | Minimaton, agentbox (pi extension), UI SDK block | S–M | Open WebUI `builtin.py:634`, `AskUserCard.svelte` (ideas) |
| 5 | Agent-drivable UI end to end: UI SDK bridge exposed as tools to the chat agent, plus generated UI's actions back to the model | Pi workbench Preview, agentbox build/e2e, Minimaton | M | `kit/vendor/ui-sdk-0.1.0-beta.24/web/docs/agents.md`; OpenUI prompt.md §6.3, §7 |
| 6 | Error-hint feedback and local one-line repair | Block Lang renderer, agentbox build, house checks | S (after #2) | OpenUI overview §2.12, §2.6; `docs/content/docs/autofix.mdx` (idea; the hosted API is not wanted) |
| 7 | Keyboard shortcut registry + help overlay in the chat | Minimaton chat; kit `ShortcutHelp` block | S | Open WebUI `src/lib/shortcuts.ts` (ideas) |
| 8 | Context-usage meter | Minimaton (mini), agentbox | S | Open WebUI `utils/contextUsage.ts` |
| 9 | Prompt library with typed variables → form | Minimaton composer, Pi workbench | S–M | Open WebUI `utils/index.ts:1799`, `InputVariablesModal.svelte`, `Commands/` |
| 10 | Textual starter: command palette, streaming Markdown "chat" block, SVG screenshot verification | tui starter, visual-core verify recipe | S–M | Textual docs/source; Toad, Elia (ideas) |
| 11 | Agent bridge for TUIs (snapshot/act, like `uiAgent`) | tui starter, agentbox | M | UI SDK bridge design; Textual pilot |
| 12 | Theme export for sandboxed frames and Textual from visual-core tokens | visual-core (`theme_tools.py`) | S | Open WebUI's `--owui-*` variables; visual-core `theme-openui` |
| 13 | Message protocol for stored UI replies (`context` and `end` sections) | Minimaton JSONL, Pi chat | S | OpenUI overview §4, prompt.md §7 |
| 14 | Tool-call rows with running/done labels and allow/deny | Minimaton activity lines, agentbox | S–M | Open WebUI `structuredOutput.ts`, `shortcuts.ts` |
| 15 | Regenerate-as-sibling for mini's replies (light branching) | Minimaton | M | Open WebUI `ResponseMessage.svelte:545`, `MultiResponseMessages.svelte` |
| 16 | A Minimaton terminal client (Textual) | Minimaton, tui starter as its base | M | Minimaton `/api/chat` protocol; Elia, Toad (ideas) |
| 17 | Kit hygiene: block index library versions out of date | Pi kit | S | `kit/blocks/index.json` vs `kit/vendor/` |

### 2.1 Details

**1. Sandboxed inline-visual tool (Minimaton, Pi workbench, agentbox; M).**
*What:* a tool `show_visual(title, html, libraries=[]|["chartjs"])`. The server checks size and declared libraries,
as `visualizations.py` does. The client renders into `<iframe sandbox="allow-scripts">` with a strict CSP
(`connect-src 'none'`, no frames or forms), shows HTML/SVG progressively with a safe-cut of half-received tags, and
runs scripts once, at the end. The parent passes theme variables. A `sendMessage` from the frame asks the user first.
*Why:* this is the cheapest step to "answers with UI" for a model of any size. Charts, diagrams and calculators in
chat are often what the owner wants from mini, and Chart.js is already vendored (`kit/vendor/chartjs-4.6.3`). It
needs no component knowledge, so it works with any model that can write HTML.
*House rules:* one plain ES module (`visual-frame.mjs`) plus postMessage. The safe-cut function is pure, with tests.
Minimaton's markdown is server-rendered in Go (`markdown.go`); a fenced `visual` block could be turned into the frame
on the client.
*Caution:* ideas only (licence, §1.2); write our own prompt text and code. Pi's DESIGN.md is 1-bit with two colours,
so in the workbench such frames belong in the project's Preview or in a clearly framed region, not as workbench
chrome (the October study's Rule 9).

**2. "Block Lang": generative UI from our own blocks (UI SDK starters, Pi kit, Minimaton, visual-core; L, M for a
subset).**
*What:* implement a **subset of OpenUI Lang** in plain JS. That means a pure parser (`logic/blocklang.mjs`:
statements, positional args, strings, numbers, arrays and objects, references with hoisting, auto-closing of
brackets and strings for streaming, per-statement error recovery) and a renderer that maps component names to App
Block markup (Basecoat classes) and UI SDK `<ui-*>` elements. A first library of about 12 components:
`Stack, Card, Header, Text, Badge (StatusBadges), Metric, Table/Col, BarChart/LineChart/Series (Chart.js via
basecoat.chart), Form, Input, Select/SelectItem, Button`. Actions: only `@ToAssistant(text, context)` and `@OpenUrl`
(https only). Leave out `$state`, expressions, Query/Mutation and built-ins at first. Chat replies use inline mode:
prose plus a fenced `ui` block. Pi's `js/chat-fences.mjs` already splits fences, so it can host this.
*Why:* (a) for the owner, mini can answer "compare these benches" with a real table and chart instead of Markdown;
(b) for small models, the model only names components and fills positional args, so it never writes CSS or JS, and
a broken line costs one component, not the page. The line format is about half the tokens of JSON (OpenUI's
benchmark, GPT-5 tokenizer, first-party); (c) for agents, every generated control is a UI SDK element, so
`uiAgent.snapshot()` sees it (#5).
*House rules:* no React, no build, pure-function parser. The renderer emits ordinary Basecoat markup, so a generated
UI can be copied into an app as plain HTML (a "Copy as block" action), which keeps the "plain, editable code"
promise the October study worried about.
*Tests:* copy the relevant OpenUI conformance cases (`spec/fixtures/1.0/{grammar,entry,streaming,errors}`) with the
MIT notice, and run the subset's cases with `node --test`.
*Unverified and important:* how well **our local models** write this format. OpenUI measured only large hosted models,
and Qwen did worst there. Before building the full renderer, add a small **agentbench genui bench**: N prompts × the
12-component prompt, scored by our parser (statements valid, root reachable, no unknown components). Per the bench
practice memory, run only a smoke unless the owner asks for more.

**3. Signature index of App Blocks (Pi kit, agentbox; M).**
*What:* generate a LibrarySpec-like **signature line per block** from the 151 block cards. For example
`StatusBadges(status: "draft"|"paid"|..., label?)  Short state labels`, grouped like the kit's groups, deterministic
(the same cards give a byte-identical prompt). Put the whole index (a few k tokens) in the prompt, and keep loading
full cards one at a time (`harness/blocks.mjs` `MAX_CARDS = 2`, `BUDGET = 14000`). This is the October study's OUI-1,
now with a spec to follow (prompt.md §2.3 "key order is positional order", §4.1 determinism, §4.4 order).
*Why:* today a small model sees at most two cards picked by keywords, so it cannot know a better block exists. A
cheap menu fixes discovery without more context. The same index is also the component list for #2.
*House rules:* generated by `kit/blocks/build.py` (Python, standard library), stored as JSON plus text.

**4. `ask_user` choice card (Minimaton, agentbox, UI SDK block; S–M).**
*What:* a tool the agent calls when the next step depends on a choice: 1–3 questions, each with 2–3 options and
descriptions, the first marked Recommended, optional "Other", and a timeout. The browser shows a card and returns
JSON answers. Pi already has a ChoiceCard (`js/choice-text.mjs`). Minimaton has @mention autocomplete but no choice
cards. agentbox's pi could get it as an extension, with a terminal form.
*Why:* small models ask vague open questions. A bounded schema (Open WebUI checks 1–3 questions and 2–3 options,
`builtin.py:658-672`) makes the question answerable in one tap, on a phone too. Ideas only.

**5. Agent-drivable UI end to end (Pi Preview, agentbox, Minimaton; M).**
*What:* (a) expose the page's `uiAgent.snapshot/query/act` as **tools to the chat agent**: when Pi or agentbox builds
an app, the agent can read and drive the running Preview through a relay (UI SDK documents "run the model on your
server: send the calls to the page" and `registerTools` for WebMCP; `web/docs/agents.md` "Connect the Tools",
"Register the WebMCP Tools"). `data-agent-confirm` maps to the workbench's confirm alert (safe default). (b) The
other direction is generated UI talking back: a Block Lang button's `@ToAssistant(text, context)` and the form's
values become the next user turn, stored as the message's `context` (OpenUI prompt.md §6.3, §7).
*Why:* agents check their own UI work through the same API that tests use (the starters' third scenario already does
this in e2e), instead of guessing from screenshots. Small models get a label-based API ("press Greet") instead of
CSS selectors.
*House rules:* already true. UI SDK is vendored, plain ES modules, Apache-2.0.

**6. Error hints and a local one-line repair (S after #2).**
The Block Lang parser returns `{statementId, code, hint}`, where the hint lists the available components or the
expected signature. The host sends only that back to the same local model, asking for the broken statement, and
merges the answer by name (OpenUI's incremental editing). OpenUI's hosted Autofix does this with a "small sanitizer
model" and reports 99% of first-pass failures fixed (their blog; unverified). The same pattern fits agentbox's
house-check refusals: one line, one rule, one hint.

**7. Keyboard shortcut registry + overlay in Minimaton (S).**
Minimaton's `ui.js` handles keys only for mention navigation (lines 832–849). Adopt the *list* of chat shortcuts
from Open WebUI's registry: stop generating, copy last reply, copy last code block, focus input, previous prompt
(↑ in an empty composer), new chat, search, allow/deny, and "?" for an overlay. Keep them in one table with
categories (a pure module) and render the help with the kit's `ShortcutHelp` block (`kit/blocks/elements/ShortcutHelp.*`).
Pi has its own ⌃⌥ family (`js/shortcuts.mjs`), so Minimaton should copy its rule that shortcuts are accelerators,
never the only way.

**8. Context-usage meter (Minimaton, agentbox; S).**
Show how full mini's context is (characters/4 is good enough, as Open WebUI does), with a warning near the limit.
This matters most with local models at 32k–128k (Inkling is served at 128k per memory). Pi already shows what it
sends ("Pi sees:", `js/context-line.mjs`). Minimaton has nothing like it.

**9. Prompt library with typed variables (Minimaton, Pi; S–M).**
`/name` in the composer inserts a saved prompt. `{{topic}}` becomes a text field, and `{{tone | select:options=["short","detailed"]}}`
or a date becomes a small form (Basecoat dialog + UI SDK fields), then the filled text is sent. Add `{{CURRENT_DATE}}`.
This is useful for the owner's repeated bench and ops requests. The variable parser is pure and testable. Ideas only.

**10. Textual starter upgrades (tui starter, visual-core; S–M).**
- Register the app's commands in Textual's **command palette**, with localized names, as `bind_keys()` already does
  for the footer. This makes commands discoverable without memorized keys.
- Add a **"chat" TUI block**: a scrollable log of messages, streaming Markdown for the reply (Textual's
  `MarkdownStream`), an Input with history, and Esc to stop. A small model building a terminal assistant then copies
  it instead of inventing one. Elia (Apache-2.0) and Toad (AGPL, ideas only) are references for the layout.
- **SVG screenshots** for verification: visual-core's `recipes/verify.md` asks for a seen result. A Textual app can
  save an SVG of its screen from a pilot test (unverified API name: `App.save_screenshot`). Add it to the starter's
  e2e test so a TUI has evidence the same way a web app has a browser screenshot.
- Theme from visual-core tokens (#12).

**11. An agent bridge for TUIs (tui starter, agentbox; M).**
Mirror `uiAgent`: a pure function that walks the Textual DOM and lists the focusable widgets with id, label, value
and allowed actions (`set_value`, `press`, `select`), plus an `act(steps)` that runs them through the pilot. Tests
already drive the app through the pilot. This gives agents one mental model ("snapshot, then act by label") for web
and terminal apps. The idea is our own; there is no upstream for it that I found.

**12. Theme export (visual-core; S).**
`tools/visual.py theme-openui` already maps Basecoat tokens onto OpenUI's React ThemeProvider
(`recipes/theme-tools.md`). Since we will not run OpenUI's React runtime (§3), that output has little use. Add
`theme-frame` (a short CSS variable sheet for sandboxed visuals and Block Lang: background, surface, text, muted,
border, accent, chart-1..5, light and dark) and `theme-textual` (a Textual theme). Keep `theme-openui` only if
someone uses OpenUI's React chat.

**13. Stored UI reply format (Minimaton, Pi; S).**
When a reply carries Block Lang, store it with a `context` section (form values, click data) and an `end` marker, so
a reloaded chat restores the form state and shows that a reply was cut off. Minimaton's JSONL has room for this
as fields, so we do not need the marker lines themselves.

**14. Tool-call rows with labels and approval (Minimaton, agentbox; S–M).**
Minimaton already shows live activity lines under a request. Add Open WebUI's pattern: each tool call is a collapsed
row with a "running" label and a "done" label, its arguments and its output on expand, and inline Allow/Deny when a
tool needs approval, with a keyboard shortcut.

**15. Regenerate as a sibling (Minimaton; M).**
Minimaton is a shared, append-only room, so full branching would confuse other people and agents. A light version
fits: "Ask again" on a mini reply stores the new answer as a sibling (`parentId`), shows `‹ 1/2 ›`, and lets the
room see the chosen one. This is useful for comparing models, as in the routing experiments.

**16. Minimaton terminal client (M).**
A Textual app based on the tui starter that speaks Minimaton's `/api/chat` protocol (the same one `dropbox-agent.py`
uses): a rooms list, a transcript, a composer with @mention completion, activity lines, and Stop/Retry for requests.
It is useful over SSH and Tailscale. It goes after #7–#8, because the web PWA already covers the phone.

**17. Kit hygiene (Pi kit; S).**
`kit/blocks/index.json` on `libs-2026-12` still lists Basecoat `1.0.2` and Chart.js `4.5.1` under `libraries`,
while the files it points to are `kit/vendor/basecoat-1.3.0` and `kit/vendor/chartjs-4.6.3`. Regenerate it, or make
`build.py` read the versions from `kit/libraries.json`. Read, not run.

---

## 3. Generative UI and agent-drivable UI: the proposed shape

**Three levels, from cheapest to richest. Build them in this order:**

1. **Inline visual (free HTML in a sandbox)** (#1). It works with any model and covers charts and explainers. Safety
   comes from the iframe and CSP, not from the model.
2. **Block Lang (constrained components)** (#2, #3, #6). The model picks from our App Blocks by signature, and the
   page is drawn with Basecoat + UI SDK as it streams. Safety comes from the allowlist: the model has no HTML and no
   JS. A generated page doubles as copyable app code.
3. **Agent-drivable** (#5, #11). Everything rendered is UI SDK (or the TUI bridge), so the agent that made it, or
   another one, can `snapshot` and `act` by label, and the user's clicks flow back as `@ToAssistant` turns with JSON
   context.

**Block Lang sketch (a subset of OpenUI Lang 1.0, so OpenUI's fixtures and docs apply):**

~~~text
```ui
root = Card([title, kpis, chart, again])
title = Header("Bench results", "December runs")
kpis = Stack([pass, time], "row")
pass = Metric("Hidden tests", "41/50")
time = Metric("Wall time", "38 min")
chart = BarChart(["Inkling 3-bit", "Inkling 4-bit"], [Series("Score", [82, 81])])
again = Button("Run the smoke again", @ToAssistant("Run the smoke bench again", {bench: "app-ladder"}))
```
~~~

- The parser is pure (`logic/`). The renderer re-parses on every chunk and patches the DOM by statement name, so
  unchanged statements keep their nodes, focus and UI SDK state. htmx is not involved, because rendering happens on
  the client. In the htmx starters the same component table could also render on the server (Jinja macros named like
  the components) for stored replies. This is optional.
- The component table maps each name to a block card and its markup, so the card is the single source of truth
  (#3). A component that is not in the table is a parse error with a hint, never raw HTML.
- Actions: `@ToAssistant` posts a new user turn (text + JSON context + form values). `@OpenUrl` allows https only.
  Anything with `data-agent-confirm` asks first.
- Where it would land first: **Minimaton (mini's replies)**, because the owner uses it every day and its renderer is
  free to look like Basecoat. Then the **UI SDK starters**, as a `genui` block that small models can drop into an
  app (a "dashboard from data" page). The **Pi workbench chat** only inside a framed region, because of the 1-bit
  design rule.

**What OpenUI and Open WebUI do for agent-driven UI, for comparison:**
- OpenUI: UI events go back to the *model* (`@ToAssistant`), and the client runs `Query`/`Mutation` against host
  tools, with reactive `$state` so the page works without a model round trip. It has no API for an agent to read or
  drive a rendered page.
- Open WebUI: the visual iframe can only `sendMessage` after user confirmation. MCP Apps relay `tools/call` from the
  iframe. There is no page snapshot either.
- **UI SDK's bridge is the piece neither has** (label-based `snapshot`/`query`/`act`, permissions, secrets, WebMCP).
  Our combination of Block Lang rendering into UI SDK is therefore both model-generated *and* agent-drivable, which
  neither upstream offers.

---

## 4. TUI improvements

For the **tui starter** (Textual, `kit/starter-tui`, also `agentbox new tui`):
1. Command palette with localized commands (#10). S.
2. A "chat" block with streaming Markdown, input history and stop (#10). S–M.
3. SVG screenshot in the e2e test as verification evidence (#10), plus a line in visual-core's `verify.md` for
   terminal apps. S.
4. Theme from visual-core tokens (`theme-textual`, #12). S.
5. An agent bridge, snapshot/act by label (#11). M.
6. Keep textual-serve for the browser view, but pin it: the repo has had no push since 2025-11.

For **agentbox**: its terminal UI is pi's (earendil-works/pi, MIT, very active). Add features as pi extensions, not a
new TUI: an `ask_user` form (#4), a context meter in the status line (#8), and tool-call rows with allow/deny (#14).

For **Minimaton**: a Textual terminal client (#16) only after the web chat gets #7, #8 and #4. Bubble Tea would make
it part of the Go binary, but it adds a second UI stack. Textual reuses the starter, its i18n and test-core.

What good chat TUIs do (from Elia and Toad's READMEs and general knowledge; unverified in code): keyboard-first with
visible key hints (Footer/KeyPanel), a scrollable transcript separate from a multi-line composer, streaming Markdown
with code blocks you can copy, a model picker, conversation list and search, Esc to stop generation, and themes. The
starter has the footer and keys pattern already.

---

## 5. What NOT to adopt, and why

- **Open WebUI as an app, or any of its code.** The licence has a branding clause and a CLA (§1.2). It is a
  Svelte + Tailwind + Vite build (house rule: no SPA framework, no build). It is very large (multi-user RBAC,
  Postgres, channels, enterprise), against the lean-Mac rule. Minimaton and Pi already cover rooms, voice, PWA and
  terminals in our own style. Take ideas only.
- **OpenUI's React runtime, `react-ui` chat, `browser-bundle`.** These are React (the bundle ships React and
  ReactDOM). agentbox's `no-framework` house check (`lib/house-checks.mjs`) would correctly refuse them. Also, the
  `@OpenUrl` handler opens model URLs without the package's own `safeUrl` guard (§1.1).
- **`npm install @openuidev/lang-core`.** Its postinstall sends install telemetry to PostHog unless an env flag is
  set, and it needs a package manager in projects that have none. If we ever want its parser, vendor the built file
  and run the fixtures. A ~300-line parser of our own for the subset is likely simpler and easier for a small model
  to read (unverified estimate).
- **OpenUI Cloud, Gateway, hosted Autofix, observability-cloud, `npx @openuidev/cli create`.** These are hosted
  services with an API key and data leaving the Mac. They go against local-only.
- **The full OpenUI Lang (`$state`, expressions, `@Each`/`@Filter`, Query/Mutation) for small models, at first.**
  That is a programming language with reactivity, and it is where small models are most likely to fail (unverified:
  bench it, #2). Start with static components and `@ToAssistant`, and add features only when the bench shows they
  hold.
- **Model-generated UI as workbench chrome in Pi.** DESIGN.md's 1-bit, two-colour rules and the designer-owned
  system (the October study's Rule 9) stay. Generated UI lives in Preview or in a framed region.
- **`thesysdev/openwebui-plugin`** (no licence) and **Toad's code** (AGPL-3.0): ideas only.
- **Ink, OpenTUI, Ratatui** for the tui starter: React or other stacks. **Bubble Tea**: only if a Minimaton terminal
  client must be inside the Go binary.
- **Open WebUI's automatic model router in the UI.** Routing is already an owner project (mini's two-model routing,
  ROUTING.md). It belongs in mini, not in a chat UI setting.
- **Full message branching in Minimaton rooms.** It conflicts with shared, append-only rooms and agent hand-offs;
  use the light "sibling" form (#15) only.

---

## Appendix: unverified or not checked

- Small local models writing OpenUI Lang: no data. OpenUI's benchmark covers large hosted models only.
- Textual API names beyond `MarkdownStream` (command palette provider API, `save_screenshot`) are from Textual's docs
  as I know them, not checked in 8.2.8's source.
- Whether a `javascript:` URL through OpenUI's `runChatAction` actually executes was not tested.
- OpenUI's "Autofix fixes 99%" and token figures are their own numbers.
- Whether `lang-core`'s `dist/index.mjs` loads in a browser without `ci-info` was not checked.
- Open WebUI feature behaviour is from the source and its CHANGELOG; nothing was run.
