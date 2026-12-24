// The runner against a real process: a small Node script standing in for Python, so these tests need neither
// Python nor the kit. The integration test runs the real slk.

import * as assert from "assert";
import * as fs from "fs";
import * as os from "os";
import * as path from "path";
import { run } from "../../src/runner";

let dir: string;
let fake: string;

before(() => {
  dir = fs.mkdtempSync(path.join(os.tmpdir(), "slk-ext-"));
  fake = path.join(dir, "fake-slk.js");
  fs.writeFileSync(fake, `
const args = process.argv.slice(2);
const mode = args[0];
let input = "";
process.stdin.on("data", (d) => (input += d));
process.stdin.on("end", () => {
  if (mode === "ok") {
    console.log(JSON.stringify({ schema_version: 1, command: "verify", ok: true, counts: { error: 0, warning: 0, note: 1 },
      findings: [{ level: "note", rule: "VF0", message: "read " + input.length + " chars", file: null, line: null }] }));
    process.exit(0);
  }
  if (mode === "usage") {
    console.log(JSON.stringify({ schema_version: 1, command: "init", ok: false, counts: { error: 0, warning: 0, note: 0 },
      error: "slk init: STEP/slk.toml exists; nothing written", findings: [] }));
    process.exit(2);
  }
  if (mode === "crash") { console.error("Traceback\\nValueError: boom"); process.exit(1); }
  if (mode === "hang") setTimeout(() => {}, 60000);
});
`);
});

// A process killed on Windows can hold its working folder for a moment after it ends: retry the removal.
after(() => fs.rmSync(dir, { recursive: true, force: true, maxRetries: 20, retryDelay: 100 }));

const inv = (mode: string) => ({ command: process.execPath, args: [fake, mode], env: process.env });

describe("run", () => {
  it("passes standard input and reads the result", async () => {
    const r = await run(inv("ok"), { cwd: dir, stdin: '{"manifest": {}}' });
    assert.strictEqual(r.outcome.kind, "result");
    if (r.outcome.kind === "result") assert.match(r.outcome.envelope.findings[0].message, /read 16 chars/);
  });

  it("reports a usage problem's text", async () => {
    const r = await run(inv("usage"), { cwd: dir });
    assert.strictEqual(r.outcome.kind, "usage");
    if (r.outcome.kind === "usage") assert.match(r.outcome.message, /nothing written/);
  });

  it("reports a crash with standard error", async () => {
    const r = await run(inv("crash"), { cwd: dir });
    assert.strictEqual(r.outcome.kind, "failure");
    if (r.outcome.kind === "failure") assert.match(r.outcome.message, /ValueError: boom/);
  });

  it("reports an interpreter that does not exist", async () => {
    const r = await run({ command: path.join(dir, "no-such-python"), args: [], env: process.env }, { cwd: dir });
    assert.strictEqual(r.outcome.kind, "failure");
    if (r.outcome.kind === "failure") assert.match(r.outcome.message, /Could not start/);
  });

  it("stops a run that takes too long", async () => {
    const r = await run(inv("hang"), { cwd: os.tmpdir(), timeoutMs: 300, stdin: "" });  // not dir: see after()
    assert.strictEqual(r.outcome.kind, "failure");
    if (r.outcome.kind === "failure") assert.match(r.outcome.message, /did not finish/);
  });
});
