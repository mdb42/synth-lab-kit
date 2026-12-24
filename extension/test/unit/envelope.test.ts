import * as assert from "assert";
import { interpret, parseEnvelope, parseFinding, renderText, SchemaError, summary } from "../../src/envelope";

const finding = (o: Record<string, unknown> = {}) => ({
  level: "error", rule: "PD1", message: "a home path", file: "run.log", line: 3, ...o,
});

const env = (o: Record<string, unknown> = {}) => JSON.stringify({
  schema_version: 1, command: "check", version: "0.3.0", ok: false,
  counts: { error: 1, warning: 0, note: 1 }, mode: "step", root: "/x/STEP",
  findings: [finding(), { level: "note", rule: "SL0", message: "ask by hand", file: null, line: null }], ...o,
});

describe("parseEnvelope", () => {
  it("reads the contract's fields and keeps the command's own", () => {
    const e = parseEnvelope(env());
    assert.strictEqual(e.schemaVersion, 1);
    assert.strictEqual(e.command, "check");
    assert.strictEqual(e.ok, false);
    assert.deepStrictEqual(e.counts, { error: 1, warning: 0, note: 1 });
    assert.strictEqual(e.findings.length, 2);
    assert.deepStrictEqual(e.findings[0], { level: "error", rule: "PD1", message: "a home path", file: "run.log", line: 3 });
    assert.strictEqual(e.raw.root, "/x/STEP");
  });

  it("ignores unknown fields, at the top and in findings", () => {
    const e = parseEnvelope(env({ future_field: { a: 1 }, findings: [finding({ fix: "rerun", column: 4 })] }));
    assert.strictEqual(e.findings.length, 1);
    assert.deepStrictEqual(Object.keys(e.findings[0]).sort(), ["file", "level", "line", "message", "rule"]);
    assert.deepStrictEqual(e.raw.future_field, { a: 1 });
  });

  it("refuses a newer schema_version with a message that says what to update", () => {
    assert.throws(() => parseEnvelope(env({ schema_version: 2 })),
      (e: unknown) => e instanceof SchemaError && /schema_version 2/.test(e.message) && /Update the extension/.test(e.message));
  });

  it("refuses an older or missing schema_version", () => {
    assert.throws(() => parseEnvelope(env({ schema_version: 0 })), /Update the kit/);
    assert.throws(() => parseEnvelope(JSON.stringify({ command: "check", findings: [] })), /no schema_version/);
    assert.throws(() => parseEnvelope(env({ schema_version: "1" })), /no schema_version/);
  });

  it("refuses output that is not a JSON object", () => {
    assert.throws(() => parseEnvelope("Traceback (most recent call last):"), SchemaError);
    assert.throws(() => parseEnvelope("[1, 2]"), /not an object/);
  });

  it("derives counts and ok when they are missing", () => {
    const e = parseEnvelope(JSON.stringify({ schema_version: 1, command: "check",
      findings: [finding(), finding({ level: "warning" })] }));
    assert.deepStrictEqual(e.counts, { error: 1, warning: 1, note: 0 });
    assert.strictEqual(e.ok, false);
  });

  it("reads a negative count as missing", () => {
    const e = parseEnvelope(env({ counts: { error: -1, warning: 0, note: 1 } }));
    assert.strictEqual(e.counts.error, 1);
  });

  it("refuses an object without a command or a findings list", () => {
    assert.throws(() => parseEnvelope(JSON.stringify({ schema_version: 1 })), /no command/);
    assert.throws(() => parseEnvelope(JSON.stringify({ schema_version: 1, command: "check" })), /no findings list/);
    assert.throws(() => parseEnvelope(JSON.stringify({ schema_version: 1, command: "check", findings: {} })),
      /no findings list/);
  });
});

describe("parseFinding", () => {
  it("reads an unknown level as a note, and a bad line as none", () => {
    const f = parseFinding(finding({ level: "fatal", line: 0 }));
    assert.strictEqual(f?.level, "note");
    assert.strictEqual(f?.line, null);
    assert.strictEqual(parseFinding(finding({ line: 2.5 }))?.line, null);
  });

  it("skips what is not a finding", () => {
    assert.strictEqual(parseFinding("PD1"), null);
    assert.strictEqual(parseFinding({}), null);
    assert.strictEqual(parseFinding(null), null);
  });

  it("treats an empty file as none", () => {
    assert.strictEqual(parseFinding(finding({ file: "" }))?.file, null);
  });
});

describe("interpret", () => {
  it("exit 0 and 1 are results", () => {
    const o = interpret(1, env(), "", "check");
    assert.strictEqual(o.kind, "result");
    if (o.kind === "result") assert.strictEqual(o.exitCode, 1);
    const clean = env({ ok: true, counts: { error: 0, warning: 0, note: 0 }, findings: [] });
    assert.strictEqual(interpret(0, clean, "", "check").kind, "result");
  });

  it("a result whose exit code, counts or ok disagree with its findings is a failure, never clean", () => {
    const noErrors = env({ ok: true, counts: { error: 0, warning: 0, note: 0 }, findings: [] });
    assert.strictEqual(interpret(1, noErrors, "").kind, "failure");
    assert.strictEqual(interpret(0, env(), "").kind, "failure");
    assert.strictEqual(interpret(1, env({ counts: { error: 0, warning: 0, note: 1 } }), "").kind, "failure");
    assert.strictEqual(interpret(1, env({ ok: true }), "").kind, "failure");
    assert.strictEqual(interpret(1, JSON.stringify({ schema_version: 1 }), "").kind, "failure");
    // A warning the counts leave out is a contradiction too.
    const hidden = env({ ok: true, counts: { error: 0, warning: 0, note: 0 }, findings: [finding({ level: "warning" })] });
    assert.strictEqual(interpret(0, hidden, "").kind, "failure");
  });

  it("a result with malformed findings, or without counts or ok, is a failure, not a clean result", () => {
    const junk = JSON.stringify({ schema_version: 1, command: "check", findings: [null, {}] });
    assert.strictEqual(interpret(0, junk, "", "check").kind, "failure");
    const noCounts = JSON.stringify({ schema_version: 1, command: "check", ok: true, findings: [] });
    assert.strictEqual(interpret(0, noCounts, "", "check").kind, "failure");
    const oddLevel = env({ ok: true, counts: { error: 0, warning: 0, note: 0 }, findings: [finding({ level: "fatal" })] });
    assert.strictEqual(interpret(0, oddLevel, "", "check").kind, "failure");
  });

  it("a result for another command than the one run is a failure", () => {
    const o = interpret(1, env(), "", "stage");
    assert.strictEqual(o.kind, "failure");
    if (o.kind === "failure") assert.match(o.message, /"check", not "stage"/);
  });

  it("exit 2 shows the envelope's error text", () => {
    const usage = JSON.stringify({ schema_version: 1, command: "stage", ok: false, counts: { error: 0, warning: 0, note: 0 },
      error: "slk stage: /tmp/out is not empty; give a new or empty folder", findings: [] });
    const o = interpret(2, usage, "");
    assert.strictEqual(o.kind, "usage");
    if (o.kind === "usage") assert.match(o.message, /is not empty/);
  });

  it("exit 2 without JSON (an argument error) shows standard error", () => {
    const o = interpret(2, "", "usage: slk ...\nslk: error: unrecognized arguments: --bogus\n");
    assert.strictEqual(o.kind, "usage");
    if (o.kind === "usage") assert.match(o.message, /unrecognized arguments/);
  });

  it("exit 2 with a newer schema is a failure, not a usage message", () => {
    const o = interpret(2, env({ schema_version: 9 }), "");
    assert.strictEqual(o.kind, "failure");
  });

  it("a crash or unknown exit code is a failure with standard error's tail", () => {
    const o = interpret(1, "", "Traceback ...\nModuleNotFoundError: No module named slk");
    assert.strictEqual(o.kind, "failure");
    if (o.kind === "failure") assert.match(o.message, /No module named slk/);
    assert.strictEqual(interpret(3, "", "").kind, "failure");
    assert.strictEqual(interpret(null, "", "").kind, "failure");
  });
});

describe("summary and renderText", () => {
  it("summarizes counts", () => {
    assert.strictEqual(summary({ error: 0, warning: 0 }), "no errors");
    assert.strictEqual(summary({ error: 1, warning: 2 }), "1 error, 2 warnings");
    assert.strictEqual(summary({ error: 3, warning: 1 }), "3 errors, 1 warning");
  });

  it("renders slk's text layout", () => {
    const text = renderText(parseEnvelope(env()));
    assert.match(text, /^ERROR {3}PD1 {2}run\.log:3: a home path$/m);
    assert.match(text, /^NOTE {4}SL0 {2}ask by hand$/m);
    assert.match(text, /1 errors, 0 warnings, 1 notes\.$/);
  });
});
