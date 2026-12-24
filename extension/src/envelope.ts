// The slk output contract (docs/usage.md, "Output for programs"): exit 0 no errors, 1 errors found, 2 a usage
// problem; with --json one object on standard output with schema_version, command, version, ok, counts, findings,
// and on exit 2 an `error` text. This module only reads that object; it never decides anything slk decides.
// No `vscode` import here, so the unit tests run under plain Node.

export const SUPPORTED_SCHEMA = 1;

export type Level = "error" | "warning" | "note";

export interface Finding {
  level: Level;
  rule: string;
  message: string;
  file: string | null;
  line: number | null;
}

export interface Envelope {
  schemaVersion: number;
  command: string;
  version: string;
  ok: boolean;
  counts: { error: number; warning: number; note: number };
  findings: Finding[];
  error?: string;
  /** Every field of the object, known or not, for the command's own fields (root, out, files, sentence...). */
  raw: Record<string, unknown>;
}

/** What one run of slk came to, as the extension shows it. */
export type Outcome =
  | { kind: "result"; envelope: Envelope; exitCode: number }
  | { kind: "usage"; message: string; envelope?: Envelope }
  | { kind: "failure"; message: string };

const LEVELS: readonly string[] = ["error", "warning", "note"];

function isObject(x: unknown): x is Record<string, unknown> {
  return typeof x === "object" && x !== null && !Array.isArray(x);
}

function asInt(x: unknown): number | null {
  return typeof x === "number" && Number.isInteger(x) ? x : null;
}

function asCount(x: unknown): number | null {
  const n = asInt(x);
  return n !== null && n >= 0 ? n : null;
}

/** One finding, leniently: an unknown level is read as a note, a missing message as the rule, extra fields are
 * ignored. Returns null for something that is not a finding at all. */
export function parseFinding(x: unknown): Finding | null {
  if (!isObject(x)) return null;
  const rule = typeof x.rule === "string" ? x.rule : "";
  const message = typeof x.message === "string" ? x.message : rule;
  if (!rule && !message) return null;
  const level = typeof x.level === "string" && LEVELS.includes(x.level) ? (x.level as Level) : "note";
  const file = typeof x.file === "string" && x.file !== "" ? x.file : null;
  const n = asInt(x.line);
  return { level, rule, message, file, line: n !== null && n >= 1 ? n : null };
}

export class SchemaError extends Error {}

/** The JSON object slk printed. Throws SchemaError for an unknown schema_version (with a message to show the user)
 * or for something that is not an slk envelope. Unknown fields are kept in `raw` and otherwise ignored. */
export function parseEnvelope(text: string): Envelope {
  let doc: unknown;
  try {
    doc = JSON.parse(text);
  } catch {
    throw new SchemaError("slk did not print JSON (is the kit installed for this interpreter?)");
  }
  if (!isObject(doc)) throw new SchemaError("slk printed JSON that is not an object");
  const sv = asInt(doc.schema_version);
  if (sv === null) throw new SchemaError("slk's output has no schema_version; this kit is too old for the extension");
  if (sv !== SUPPORTED_SCHEMA) {
    throw new SchemaError(
      `slk's output uses schema_version ${sv}, and this extension reads only version ${SUPPORTED_SCHEMA}. ` +
        (sv > SUPPORTED_SCHEMA ? "Update the extension to match the kit." : "Update the kit (slk) to match the extension."),
    );
  }
  if (typeof doc.command !== "string" || !doc.command) throw new SchemaError("slk's output names no command");
  if (!Array.isArray(doc.findings)) throw new SchemaError("slk's output has no findings list");
  const findings = doc.findings.map(parseFinding).filter((f): f is Finding => f !== null);
  const c = isObject(doc.counts) ? doc.counts : {};
  const count = (k: Level) => asCount(c[k]) ?? findings.filter((f) => f.level === k).length;
  return {
    schemaVersion: sv,
    command: doc.command,
    version: typeof doc.version === "string" ? doc.version : "",
    ok: typeof doc.ok === "boolean" ? doc.ok : !findings.some((f) => f.level === "error"),
    counts: { error: count("error"), warning: count("warning"), note: count("note") },
    findings,
    error: typeof doc.error === "string" ? doc.error : undefined,
    raw: doc,
  };
}

/** Turn a finished process (exit code, standard output, standard error) into an outcome. Exit 2 is a usage problem:
 * its message is the envelope's `error`, else standard error (argparse prints there only). A result must be for the
 * command that was run (when `expected` is given) and agree with its exit code (0: no errors, 1: errors); otherwise
 * it is a failure, never a clean result. */
export function interpret(exitCode: number | null, stdout: string, stderr: string, expected?: string): Outcome {
  const err = stderr.trim();
  if (exitCode === 2) {
    try {
      const env = parseEnvelope(stdout);
      return { kind: "usage", message: env.error ?? (err || "slk reported a usage problem"), envelope: env };
    } catch (e) {
      if (e instanceof SchemaError && stdout.trim().startsWith("{")) return { kind: "failure", message: e.message };
      return { kind: "usage", message: err || "slk reported a usage problem" };
    }
  }
  if (exitCode === 0 || exitCode === 1) {
    try {
      const envelope = parseEnvelope(stdout);
      if (expected !== undefined && envelope.command !== expected) {
        return { kind: "failure", message: `slk answered for "${envelope.command}", not "${expected}"` };
      }
      const bad = strictProblem(envelope.raw);
      if (bad) return { kind: "failure", message: `slk's output is malformed (${bad}); not shown as a result` };
      const n = (k: Level) => envelope.findings.filter((f) => f.level === k).length;
      const errors = n("error");
      if ((exitCode === 0) !== (errors === 0) || envelope.ok !== (errors === 0) ||
          (["error", "warning", "note"] as Level[]).some((k) => envelope.counts[k] !== n(k))) {
        return { kind: "failure", message: `slk's exit code (${exitCode}), counts and findings disagree; not shown ` +
          "as a result (is the kit installed for this interpreter at a matching version?)" };
      }
      return { kind: "result", envelope, exitCode };
    } catch (e) {
      const why = e instanceof Error ? e.message : String(e);
      return { kind: "failure", message: err ? `${why}\n${lastLines(err)}` : why };
    }
  }
  const code = exitCode === null ? "was stopped" : `exited with code ${exitCode}`;
  return { kind: "failure", message: `slk ${code}` + (err ? `:\n${lastLines(err)}` : "") };
}

/** What makes a result envelope unusable as a result, or null. parseEnvelope reads leniently (for messages and
 * forward compatibility); a result shown as clean must have every finding well formed, its counts and ok. */
export function strictProblem(raw: Record<string, unknown>): string | null {
  const fs = raw.findings as unknown[];
  for (const x of fs) {
    if (!isObject(x) || typeof x.rule !== "string" || !x.rule || typeof x.message !== "string" ||
        typeof x.level !== "string" || !LEVELS.includes(x.level)) {
      return "a finding without a rule, message or known level";
    }
  }
  const c = raw.counts;
  if (!isObject(c) || (["error", "warning", "note"] as const).some((k) => asCount(c[k]) === null)) return "no counts";
  if (typeof raw.ok !== "boolean") return "no ok";
  return null;
}

function lastLines(s: string, n = 12): string {
  return s.split(/\r?\n/).slice(-n).join("\n");
}

/** "2 errors, 1 warning" for the tree and the status bar; "no errors" when clean. Notes are not counted here. */
export function summary(counts: { error: number; warning: number }): string {
  const parts: string[] = [];
  if (counts.error) parts.push(`${counts.error} error${counts.error === 1 ? "" : "s"}`);
  if (counts.warning) parts.push(`${counts.warning} warning${counts.warning === 1 ? "" : "s"}`);
  return parts.length ? parts.join(", ") : "no errors";
}

/** The text form of a result for the output channel, in slk's own layout (LEVEL RULE file:line: message, then the
 * counts line). Formatting only. */
export function renderText(env: Envelope): string {
  const out = env.findings.map((f) => {
    const where = f.file === null ? "" : f.line ? `${f.file}:${f.line}: ` : `${f.file}: `;
    return `${f.level.toUpperCase().padEnd(7)} ${f.rule.padEnd(4)} ${where}${f.message}`;
  });
  const c = env.counts;
  out.push(`${c.error} errors, ${c.warning} warnings, ${c.note} notes.`);
  return out.join("\n");
}
