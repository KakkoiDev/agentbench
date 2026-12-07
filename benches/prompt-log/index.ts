import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { appendFileSync } from "node:fs";

/** prompt-log (2026-12-02, the admin: "when we bench for terse thinking/output let's save those prompts and words from
 * now on"; the overthink bench's winning rule was lost because pi does not record the system prompt). Loaded last by
 * agent_bench.py: on each request it appends the final system prompt (after every other extension's rules) and the
 * request to $PI_PROMPT_LOG, beside the task's results. */
export default function (pi: ExtensionAPI) {
  const file = process.env.PI_PROMPT_LOG;
  if (!file) return;
  pi.on("before_agent_start", (event: any) => {
    try {
      appendFileSync(file, `=== ${new Date().toISOString()} system prompt\n${event?.systemPrompt ?? ""}\n\n=== request\n${event?.prompt ?? ""}\n\n`);
    } catch {}
    return undefined;
  });
}
