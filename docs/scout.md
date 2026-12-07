# The weekly scout: new models and techniques

Asked for on 2026-12-04 ("look for new contender every week to pass the benches and see if any of those stick out") and
made durable on 2026-12-07 ("make sure we don't lose the script that checks for new models and techniques"). It used to
be a prompt in a Claude Code session's cron, which expires with the session; now it lives here, in the repo.

## 1. The script (no model, no GPU)

    cd ~/Code/colibri-poc && .venv/bin/python scripts/scout.py --days 7

Reads Hugging Face's public API and GitHub releases, writes `docs/scout/YYYY-MM-DD.md`, remembers what it has seen in
`results/scout/state.json`. What it lists:

- **models** from the last 7 days: trending text models, the labs we follow (`LABS`), the quantizers that make good
  Apple Silicon / llama.cpp builds (`QUANTIZERS`), with the builds that fit (at most 24 GB of weights)
- **techniques** for the families we bench (`FAMILIES`): drafters (DFlash, DSpark, EAGLE, MTP), quantizations,
  fine-tunes
- **engine releases** of MLX, mlx-lm, mlx-vlm, llama.cpp and Ollama since the last run

Edit the lists at the top of `scripts/scout.py` as the field moves (a new lab, a new family we bench).

## 2. Scheduling it

- **launchd (survives restarts; the owner installs it):**

      cp scripts/launchd/com.agentbench.scout.plist ~/Library/LaunchAgents/
      launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.agentbench.scout.plist

  Mondays 09:17; the log is `results/scout/launchd.log`.
- **By hand or by an agent:** run the command above.

## 3. The agent's part (judgement the script can't do)

The script only lists. A person or an agent reads the cards and the news, using this prompt (the one the weekly session
cron used, kept here so it is never lost):

> Weekly contender scout. Run `scripts/scout.py --days 7` and read `docs/scout/<today>.md`. Also search the web (Hugging
> Face trending, model release news, r/LocalLLaMA, artificialanalysis.ai) for open-weight models released or updated in
> the last 7 days that could run on this Mac (M6 Mac mini, 32 GB unified memory: dense up to ~30B at 4-bit, MoE up to
> ~35B total, or larger with expert streaming / SSD tricks), good at agentic coding, tool use, or an assistant in several
> languages. Compare with what we already bench (`results/quick-check/README.md`, the agentbench results). Post a short
> ranked list (name, size, why it may stick out, the exact build to download, disk size) to the owner, and add it to the
> owner's task list. Also list new techniques for the models we bench (drafters, quantizations, engine features) and
> engine releases worth a speed recheck. Downloads need the owner's OK in chat. Once approved and downloaded: queue the
> quick check (`results/bench_queue.py add script "benches/quick_check.py MODEL"`) and report whether it beats the leader;
> only then smoke and screen ([model-playbook.md](model-playbook.md)).

## 4. What happens to a candidate

scout -> owner OK -> download -> **quick check** (~15 min) -> beats the leader? -> setup fixes, screen, speed and harness
techniques ([model-playbook.md](model-playbook.md)) -> full benches on request.
