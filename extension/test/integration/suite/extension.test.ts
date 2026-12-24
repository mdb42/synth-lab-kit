// Inside VS Code, against the real slk. The workspace is made by ../run.ts: ledger/EX-COOLING (the fictional example
// step) and a root slk.toml with only [credit].

import * as assert from "assert";
import * as fs from "fs";
import * as os from "os";
import * as path from "path";
import * as vscode from "vscode";
import type { Api } from "../../../src/extension";
import type { Envelope } from "../../../src/envelope";

const ws = process.env.SLK_TEST_WORKSPACE as string;
const step = path.join(ws, "ledger", "EX-COOLING");
const stepUri = vscode.Uri.file(step);
let api: Api;

function diags(file: string): vscode.Diagnostic[] {
  return vscode.languages.getDiagnostics(vscode.Uri.file(file)).filter((d) => d.source === "slk");
}

function rules(file: string, severity?: vscode.DiagnosticSeverity): string[] {
  return diags(file).filter((d) => severity === undefined || d.severity === severity).map((d) => String(d.code)).sort();
}

async function until(test: () => boolean, ms = 20000): Promise<void> {
  const end = Date.now() + ms;
  while (!test()) {
    if (Date.now() > end) throw new Error("timed out");
    await new Promise((r) => setTimeout(r, 100));
  }
}

describe("Synthesis Lab kit extension", () => {
  before(async () => {
    const ext = vscode.extensions.getExtension<Api>("synth-lab-kit.synth-lab-kit");
    assert.ok(ext, "the extension is installed in the test instance");
    api = await ext.activate();
    assert.ok(ext.isActive);
  });

  it("lists the step folder, not the repository root", () => {
    assert.deepStrictEqual(api.steps().map((s) => path.relative(ws, s)), [path.join("ledger", "EX-COOLING")]);
  });

  it("checks a step: no errors, notes on slk.toml", async () => {
    const r = await vscode.commands.executeCommand<{ error: number; ok: boolean }>("synthLab.checkStep", stepUri);
    assert.strictEqual(r.error, 0, JSON.stringify(r));
    assert.ok(r.ok);
    assert.ok(rules(path.join(step, "slk.toml")).includes("SL0"));
    assert.deepStrictEqual(api.lastCheck(step)?.error, 0);
  });

  it("shows a stale output as an error on the output file, and clears it when fixed", async () => {
    const script = path.join(step, "cooling.py");
    const before = fs.readFileSync(script);
    fs.appendFileSync(script, "# an edit after the run\n");
    try {
      const r = await vscode.commands.executeCommand<{ error: number }>("synthLab.checkStep", stepUri);
      assert.ok(r.error >= 1);
      const errs = rules(path.join(step, "result.json"), vscode.DiagnosticSeverity.Error);
      assert.ok(errs.some((c) => c.startsWith("PV")), `PV error on result.json, got ${errs}`);
    } finally {
      fs.writeFileSync(script, before);
    }
    await vscode.commands.executeCommand("synthLab.checkStep", stepUri);
    assert.deepStrictEqual(rules(path.join(step, "result.json"), vscode.DiagnosticSeverity.Error), []);
  });

  it("checks the drafts", async () => {
    const drafts = path.join(step, "handin-drafts.md");
    const r = await vscode.commands.executeCommand<{ error: number }>("synthLab.checkDrafts", vscode.Uri.file(drafts));
    assert.strictEqual(r.error, 0);
  });

  it("verifies an upload list", async () => {
    const env = await vscode.commands.executeCommand<Envelope>("synthLab.verifyUpload", stepUri,
      path.join(step, "SHA256SUMS"));
    assert.ok(env && env.ok, JSON.stringify(env?.findings));
    assert.strictEqual(env.command, "verify");
  });

  it("stages into an empty folder, and reports a non-empty one as a usage problem", async () => {
    const out = fs.mkdtempSync(path.join(os.tmpdir(), "slk-ext-out-"));
    try {
      const env = await vscode.commands.executeCommand<Envelope>("synthLab.stageStep", stepUri, out);
      assert.ok(env && env.ok);
      assert.ok(fs.existsSync(path.join(out, "cooling.py")));
      assert.ok(!fs.existsSync(path.join(out, "slk.toml")));
      const again = await vscode.commands.executeCommand<Envelope | undefined>("synthLab.stageStep", stepUri, out);
      assert.strictEqual(again, undefined);
    } finally {
      fs.rmSync(out, { recursive: true, force: true });
    }
  });

  it("starts a new step folder, and refuses to overwrite it", async () => {
    const env = await vscode.commands.executeCommand<Envelope>("synthLab.initStep", vscode.Uri.file(ws),
      "ledger/NEW-STEP");
    assert.ok(env && env.ok);
    assert.ok(fs.existsSync(path.join(ws, "ledger", "NEW-STEP", "slk.toml")));
    await until(() => api.steps().length === 2);
    const again = await vscode.commands.executeCommand("synthLab.initStep", vscode.Uri.file(ws), "ledger/NEW-STEP");
    assert.strictEqual(again, undefined);
  });

  it("shows the credit sentence", async () => {
    const s = await vscode.commands.executeCommand<string>("synthLab.showCredit", stepUri);
    assert.match(s, /^I, A\. Example \(@a-example\), read and approved these texts/);
  });

  it("checks again on save when runOnSave is on", async () => {
    await vscode.workspace.getConfiguration("synthLab").update("runOnSave", true, vscode.ConfigurationTarget.Workspace);
    try {
      const t0 = api.lastCheck(step)?.when.getTime() ?? 0;
      const doc = await vscode.workspace.openTextDocument(path.join(step, "README.md"));
      const editor = await vscode.window.showTextDocument(doc);
      await editor.edit((e) => e.insert(new vscode.Position(doc.lineCount, 0), "\n"));
      await doc.save();
      await until(() => (api.lastCheck(step)?.when.getTime() ?? 0) > t0);
      await editor.edit((e) => e.delete(new vscode.Range(doc.lineCount - 2, Number.MAX_SAFE_INTEGER, doc.lineCount - 1, 0)));
      await doc.save();
    } finally {
      await vscode.workspace.getConfiguration("synthLab").update("runOnSave", undefined, vscode.ConfigurationTarget.Workspace);
    }
  });
});
