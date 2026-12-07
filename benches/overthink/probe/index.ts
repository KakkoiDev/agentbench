import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { existsSync, writeFileSync } from "node:fs";
import { join } from "node:path";

/** overthink bench (2026-11-27): ideas to stop Inkling's 60k-100k-character thinking turns, bench-only (a winner moves
 * into agentbox's coding-boost).
 * - PI_PROBE_RULE: one candidate rule added to the end of the system prompt.
 * - PI_PROBE_CHECKLIST=on (user's idea: "a tool that generates templates it can read and fill up"): the request's bullet
 *   points are written to CHECKLIST.md in the working folder, one box per point, and the model is told to work through
 *   it one point at a time, ticking each. The spec then lives in a file, not in the model's head. */
const CHECKLIST_RULE = `## Work from CHECKLIST.md
CHECKLIST.md in the working folder lists every point of the request, one box each. Work through it one point at a time: \
write the code for that point, run the tests (add a test for the point if none covers it), tick its box ([x]) with the \
edit tool, then go to the next point. Do not plan all points before writing code. When unsure what is left, read \
CHECKLIST.md instead of going over the request in your head.`;

export function checklistOf(prompt: string): string[] {
  return prompt.split("\n").map(l => l.match(/^\s*[-*]\s+(.*\S)/)?.[1]).filter((x): x is string => Boolean(x));
}

export default function (pi: ExtensionAPI) {
  const rule = (process.env.PI_PROBE_RULE || "").trim();
  const checklist = process.env.PI_PROBE_CHECKLIST === "on";
  if (!rule && !checklist) return;
  pi.on("before_agent_start", (event: any, ctx: any) => {
    if (typeof event?.systemPrompt !== "string") return undefined;
    const parts = rule ? [rule] : [];
    if (checklist) {
      const items = checklistOf(event.prompt || "");
      const file = join(ctx?.cwd || process.cwd(), "CHECKLIST.md");
      if (items.length && !existsSync(file)) {
        writeFileSync(file, `# Checklist\n\n${items.map(i => `- [ ] ${i}`).join("\n")}\n`);
      }
      if (existsSync(file)) parts.push(CHECKLIST_RULE);
    }
    return parts.length ? { systemPrompt: `${event.systemPrompt}\n\n${parts.join("\n\n")}` } : undefined;
  });
}
