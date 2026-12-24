// Synthesis Lab kit for VS Code: a thin view over the slk command line. Every check is slk's own; the extension
// runs it with --json, shows the findings in the Problems panel and an output channel, and keeps a view of the
// workspace's step folders. It makes no network calls, stores no credentials, and never uploads or submits.

import * as fs from "fs";
import * as os from "os";
import * as path from "path";
import * as vscode from "vscode";
import { Envelope, renderText, summary } from "./envelope";
import { byFile, placeFindings, Placed, stepFor, validateStepName } from "./mapping";
import { pythonFor } from "./python";
import { buildInvocation, resolveInterpreter, run, RunResult } from "./runner";
import { DRAFTS, LastResult, MANIFEST, norm, Step, StepsProvider } from "./steps";

let output: vscode.OutputChannel;
let diagnostics: vscode.DiagnosticCollection;
let steps: StepsProvider;
let statusItem: vscode.StatusBarItem;
/** Diagnostics by owner (check:<step>, drafts:<file>, verify:<step>), then by file; the Problems panel shows the
 * union, so a check and a verify of the same step do not wipe each other. */
const owned = new Map<string, Map<string, vscode.Diagnostic[]>>();
const timers = new Map<string, NodeJS.Timeout>();
const running = new Map<string, Promise<unknown>>();

export interface Api {
  steps(): string[];
  lastCheck(folder: string): LastResult | undefined;
}

export async function activate(context: vscode.ExtensionContext): Promise<Api> {
  output = vscode.window.createOutputChannel("Synthesis Lab");
  diagnostics = vscode.languages.createDiagnosticCollection("slk");
  steps = new StepsProvider();
  statusItem = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 50);
  context.subscriptions.push(output, diagnostics, statusItem);
  context.subscriptions.push(vscode.window.registerTreeDataProvider("synthLab.steps", steps));

  const cmd = (id: string, fn: (...args: unknown[]) => unknown) =>
    context.subscriptions.push(vscode.commands.registerCommand(id, fn));
  cmd("synthLab.checkStep", (arg) => withStep(arg, (s) => checkStep(s, false)));
  cmd("synthLab.checkDrafts", (arg) => checkDrafts(arg, false));
  cmd("synthLab.stageStep", (arg, out) => withStep(arg, (s) => stageStep(s, typeof out === "string" ? out : undefined)));
  cmd("synthLab.verifyUpload", (arg, answer) =>
    withStep(arg, (s) => verifyUpload(s, typeof answer === "string" ? answer : undefined)));
  cmd("synthLab.initStep", (arg, name) => initStep(arg, typeof name === "string" ? name : undefined));
  cmd("synthLab.showCredit", (arg) => showCredit(arg));
  cmd("synthLab.refreshSteps", () => steps.refresh().then(updateStatus));
  cmd("synthLab.showOutput", () => output.show());

  context.subscriptions.push(steps.removed, steps.removed.event((folder) => {
    publish(`check:${folder}`, []);
    publish(`verify:${folder}`, []);
    for (const owner of [...owned.keys()]) {
      // Only this step's own drafts file: a step nested below it keeps its results.
      if (owner.startsWith("drafts:") && path.dirname(owner.slice("drafts:".length)) === folder) publish(owner, []);
    }
    for (const f of [...steps.draftChecks.keys()]) {
      if (path.dirname(f) === folder) steps.draftChecks.delete(f);
    }
  }));
  const watcher = vscode.workspace.createFileSystemWatcher(`**/${MANIFEST}`);
  const again = () => steps.refresh().then(updateStatus);
  const draftsWatcher = vscode.workspace.createFileSystemWatcher(`**/${DRAFTS}`);
  context.subscriptions.push(watcher, watcher.onDidCreate(again), watcher.onDidDelete(again));
  context.subscriptions.push(draftsWatcher, draftsWatcher.onDidCreate(() => steps.update()),
    draftsWatcher.onDidDelete((uri) => {
      publish(`drafts:${norm(uri.fsPath)}`, []);
      steps.draftChecks.delete(norm(uri.fsPath));
      steps.update();
    }));
  context.subscriptions.push(vscode.workspace.onDidChangeWorkspaceFolders(again));
  context.subscriptions.push(vscode.window.onDidChangeActiveTextEditor(updateStatus));
  context.subscriptions.push(vscode.workspace.onDidSaveTextDocument(onSave));
  context.subscriptions.push({ dispose: () => timers.forEach((t) => clearTimeout(t)) });

  await steps.refresh();
  updateStatus();
  return {
    steps: () => steps.all().map((s) => s.folder),
    lastCheck: (folder) => steps.checks.get(norm(folder)),
  };
}

export function deactivate(): void {
  timers.forEach((t) => clearTimeout(t));
  timers.clear();
}

// ---------------------------------------------------------------------------------------------------------------
// Running slk

async function runSlk(args: string[], cwd: string, opts: { stdin?: string; quiet?: boolean; title?: string } = {}):
  Promise<RunResult> {
  const resource = vscode.Uri.file(cwd);
  const config = vscode.workspace.getConfiguration("synthLab", resource);
  const base = vscode.workspace.getWorkspaceFolder(resource)?.uri.fsPath ?? cwd;
  const asked = await pythonFor(resource);
  const python = resolveInterpreter(asked, base);
  if (python === undefined) {
    const message = `No interpreter "${asked}" on PATH. Set synthLab.pythonPath (a user setting) to Python 3.11 or ` +
      "later, or select an interpreter in the Python extension.";
    output.appendLine(`\n[${new Date().toLocaleTimeString()}] Could not run: ${message}`);
    return { outcome: { kind: "failure", message }, stdout: "", stderr: "", commandLine: asked };
  }
  const inv = buildInvocation(python, config.get<string>("kitPath", ""), args);
  const go = () => run(inv, { cwd, stdin: opts.stdin });
  const result = opts.quiet
    ? await go()
    : await vscode.window.withProgress(
      { location: vscode.ProgressLocation.Window, title: opts.title ?? `slk ${args[0]}` }, go);
  output.appendLine(`\n[${new Date().toLocaleTimeString()}] ${result.commandLine}   (in ${cwd})`);
  const o = result.outcome;
  if (o.kind === "result") output.appendLine(renderText(o.envelope));
  else output.appendLine((o.kind === "usage" ? "Usage problem: " : "Could not run: ") + o.message);
  return result;
}

/** One run at a time per key; a request while one runs waits for it. */
function serial<T>(key: string, fn: () => Promise<T>): Promise<T> {
  const prev = running.get(key) ?? Promise.resolve();
  const next = prev.catch(() => undefined).then(fn);
  running.set(key, next);
  void next.finally(() => {
    if (running.get(key) === next) running.delete(key);
  });
  return next;
}

function showProblem(o: RunResult["outcome"], quiet: boolean): string | undefined {
  if (o.kind === "result") return undefined;
  const message = o.message;
  if (!quiet) {
    void vscode.window.showErrorMessage(o.kind === "usage" ? `slk: ${message}` : message, "Show output")
      .then((pick) => pick && output.show());
  }
  return message;
}

function publish(owner: string, placed: Placed[]): void {
  const mine = new Map<string, vscode.Diagnostic[]>();
  for (const [file, entries] of byFile(placed)) {
    mine.set(vscode.Uri.file(file).toString(), entries.map(toDiagnostic));
  }
  const touched = new Set<string>([...(owned.get(owner)?.keys() ?? []), ...mine.keys()]);
  owned.set(owner, mine);
  for (const key of touched) {
    const all: vscode.Diagnostic[] = [];
    for (const m of owned.values()) all.push(...(m.get(key) ?? []));
    diagnostics.set(vscode.Uri.parse(key), all.length ? all : undefined);
  }
}

function toDiagnostic(p: Placed): vscode.Diagnostic {
  const severity = p.level === "error" ? vscode.DiagnosticSeverity.Error
    : p.level === "warning" ? vscode.DiagnosticSeverity.Warning : vscode.DiagnosticSeverity.Information;
  const d = new vscode.Diagnostic(new vscode.Range(p.line, 0, p.line, Number.MAX_SAFE_INTEGER), p.message, severity);
  d.source = "slk";
  d.code = p.rule;
  return d;
}

function place(env: Envelope, bases: string[], fallback: string, resource: vscode.Uri): Placed[] {
  const hideNotes = !vscode.workspace.getConfiguration("synthLab", resource).get<boolean>("showNotes", true);
  return placeFindings(env.findings, { bases, fallback, hideNotes, exists: isFile, realpath: realOrSelf });
}

function last(env: Envelope): LastResult {
  return { ...env.counts, ok: env.ok, when: new Date() };
}

function problem(message: string): LastResult {
  return { error: 0, warning: 0, note: 0, ok: false, when: new Date(), problem: message };
}

// ---------------------------------------------------------------------------------------------------------------
// Choosing a step

async function withStep<T>(arg: unknown, fn: (s: Step) => Promise<T>): Promise<T | undefined> {
  const s = await resolveStep(arg);
  return s ? fn(s) : undefined;
}

async function resolveStep(arg: unknown): Promise<Step | undefined> {
  if (arg && typeof arg === "object" && "step" in arg && (arg as { step: unknown }).step instanceof Step) {
    return (arg as { step: Step }).step;
  }
  if (arg instanceof vscode.Uri) {
    const s = steps.find(arg.fsPath) ?? stepOf(arg.fsPath);
    if (s) return s;
    if (fs.existsSync(path.join(arg.fsPath, MANIFEST))) {
      return new Step(arg.fsPath, vscode.workspace.getWorkspaceFolder(arg));
    }
  }
  const active = vscode.window.activeTextEditor?.document.uri;
  if (active?.scheme === "file") {
    const s = stepOf(active.fsPath);
    if (s) return s;
  }
  const all = steps.all();
  if (all.length === 1) return all[0];
  if (all.length === 0) {
    void vscode.window.showInformationMessage("No step folders (folders with an slk.toml) in this workspace.",
      "Start a new step folder").then((pick) => pick && vscode.commands.executeCommand("synthLab.initStep"));
    return undefined;
  }
  const pick = await vscode.window.showQuickPick(all.map((s) => ({ label: s.name, description: s.relative, s })),
    { placeHolder: "Which step?" });
  return pick?.s;
}

function stepOf(file: string): Step | undefined {
  const folder = stepFor(file, steps.all().map((s) => s.folder));
  return folder ? steps.find(folder) : undefined;
}

// ---------------------------------------------------------------------------------------------------------------
// Commands

async function checkStep(s: Step, quiet: boolean): Promise<LastResult> {
  return serial(`check:${norm(s.folder)}`, async () => {
    const r = await runSlk(["check", s.folder], s.folder, { quiet, title: `slk check ${s.name}` });
    const o = r.outcome;
    let result: LastResult;
    if (o.kind === "result") {
      publish(`check:${norm(s.folder)}`, place(o.envelope, [s.folder], s.manifest, vscode.Uri.file(s.folder)));
      result = last(o.envelope);
      if (!quiet) report(`${s.name}: ${summary(o.envelope.counts)}`, o.envelope, "not ready to hand in");
    } else {
      publish(`check:${norm(s.folder)}`, []);  // an earlier result no longer stands
      result = problem(showProblem(o, quiet) ?? "");
    }
    steps.checks.set(norm(s.folder), result);
    steps.update();
    updateStatus();
    return result;
  });
}

function report(text: string, env: Envelope, notReady: string): void {
  const show = (pick: string | undefined) => {
    if (pick === "Show problems") void vscode.commands.executeCommand("workbench.actions.view.problems");
    if (pick === "Show output") output.show();
  };
  if (env.counts.error) {
    void vscode.window.showWarningMessage(`${text}: ${notReady}.`, "Show problems", "Show output").then(show);
  } else if (env.raw.complete === false) {  // verify: no mismatch, but not every file was compared
    void vscode.window.showWarningMessage(`${text}: no mismatch found, but not every file was compared; the upload ` +
      "is not confirmed.", "Show problems", "Show output").then(show);
  } else {
    void vscode.window.showInformationMessage(`${text}.`, "Show output").then(show);
  }
}

async function draftsFile(arg: unknown): Promise<string | undefined> {
  if (arg instanceof vscode.Uri && arg.scheme === "file" && !isDir(arg.fsPath)) return arg.fsPath;
  if (arg && typeof arg === "object" && "file" in arg && typeof (arg as { file: unknown }).file === "string") {
    return (arg as { file: string }).file;
  }
  if (arg && typeof arg === "object" && "step" in arg && (arg as { step: unknown }).step instanceof Step) {
    const d = (arg as { step: Step }).step.drafts;
    if (d) return d;
  }
  const doc = vscode.window.activeTextEditor?.document;
  if (doc?.uri.scheme === "file" && path.basename(doc.uri.fsPath) === DRAFTS) return doc.uri.fsPath;
  const s = doc?.uri.scheme === "file" ? stepOf(doc.uri.fsPath) : undefined;
  if (s?.drafts) return s.drafts;
  const picked = await vscode.window.showOpenDialog({
    canSelectMany: false, openLabel: "Check these drafts", filters: { Markdown: ["md"], "All files": ["*"] },
    title: "Hand-in drafts (## aiUse and ## note sections)",
  });
  return picked?.[0]?.fsPath;
}

async function checkDrafts(arg: unknown, quiet: boolean): Promise<LastResult | undefined> {
  const file = await draftsFile(arg);
  if (!file) return undefined;
  const dir = path.dirname(file);
  return serial(`drafts:${norm(file)}`, async () => {
    const r = await runSlk(["check", "--drafts", file], dir, { quiet, title: "slk check --drafts" });
    const o = r.outcome;
    let result: LastResult;
    if (o.kind === "result") {
      publish(`drafts:${norm(file)}`, place(o.envelope, [dir], file, vscode.Uri.file(file)));
      result = last(o.envelope);
      if (!quiet) report(`${path.basename(file)}: ${summary(o.envelope.counts)}`, o.envelope, "fix before submitting");
    } else {
      publish(`drafts:${norm(file)}`, []);
      result = problem(showProblem(o, quiet) ?? "");
    }
    steps.draftChecks.set(norm(file), result);
    steps.update();
    return result;
  });
}

async function stageStep(s: Step, outArg?: string): Promise<Envelope | undefined> {
  let out = outArg;
  if (out === undefined) {
    const pick = await vscode.window.showQuickPick([
      { label: "$(folder-opened) Choose an empty folder…", id: "choose" },
      { label: "$(file-directory) A fresh temporary folder", description: "slk's default", id: "temp" },
    ], { placeHolder: `Stage ${s.name}: where should the upload folder be built?` });
    if (!pick) return undefined;
    if (pick.id === "choose") {
      const dir = await vscode.window.showOpenDialog({
        canSelectFiles: false, canSelectFolders: true, canSelectMany: false, openLabel: "Stage into this folder",
        title: "An empty folder (or a new one) for the upload", defaultUri: vscode.Uri.file(os.tmpdir()),
      });
      if (!dir?.[0]) return undefined;
      out = dir[0].fsPath;
    }
  }
  const args = ["stage", s.folder, ...(out ? ["--out", out] : [])];
  return serial(`check:${norm(s.folder)}`, async () => {
    const r = await runSlk(args, s.folder, { title: `slk stage ${s.name}` });
    const o = r.outcome;
    if (o.kind !== "result") {
      publish(`check:${norm(s.folder)}`, []);
      steps.checks.set(norm(s.folder), problem(showProblem(o, false) ?? ""));
      steps.update();
      updateStatus();
      return undefined;
    }
    const env = o.envelope;
    const staged = typeof env.raw.out === "string" ? env.raw.out : out ?? "";
    // The staged copy holds the step's files under the same names: findings point at the step's own files, which
    // are the ones to fix; files only in the staged folder (the lock file from a parent) stay on the copy.
    publish(`check:${norm(s.folder)}`, place(env, [s.folder, staged].filter(Boolean), s.manifest,
      vscode.Uri.file(s.folder)));
    steps.checks.set(norm(s.folder), last(env));
    steps.update();
    updateStatus();
    const n = Array.isArray(env.raw.files) ? env.raw.files.length : 0;
    const msg = `Staged ${n} files of ${s.name} in ${staged}` + (env.counts.error
      ? `, with ${env.counts.error} errors: not ready to hand in.` : `: ${summary(env.counts)}. Upload this folder ` +
        "with the upload command from your Synthesis Lab connector, then verify the answer.");
    const show = env.counts.error ? vscode.window.showWarningMessage : vscode.window.showInformationMessage;
    void show(msg, "Reveal folder", "Copy path", "Show output").then((pick) => {
      if (pick === "Reveal folder") void vscode.commands.executeCommand("revealFileInOS", vscode.Uri.file(staged));
      if (pick === "Copy path") void vscode.env.clipboard.writeText(staged);
      if (pick === "Show output") output.show();
    });
    return env;
  });
}

async function verifyUpload(s: Step, answerArg?: string): Promise<Envelope | undefined> {
  let answer = answerArg;
  let stdin: string | undefined;
  if (answer === undefined) {
    const pick = await vscode.window.showQuickPick([
      { label: "$(file) Pick the upload's JSON answer or a SHA256SUMS file…", id: "file" },
      { label: "$(clippy) Paste the answer from the clipboard", id: "clip" },
    ], { placeHolder: `Verify an upload of ${s.name} against its files` });
    if (!pick) return undefined;
    if (pick.id === "file") {
      const f = await vscode.window.showOpenDialog({
        canSelectMany: false, openLabel: "Verify", title: "The upload's JSON answer, or a SHA256SUMS list",
        defaultUri: vscode.Uri.file(s.folder), filters: { "Answer or list": ["json", "txt", "*"] },
      });
      if (!f?.[0]) return undefined;
      answer = f[0].fsPath;
    } else {
      stdin = await vscode.env.clipboard.readText();
      if (!stdin.trim()) {
        void vscode.window.showWarningMessage("The clipboard is empty: copy the upload's JSON answer first.");
        return undefined;
      }
      answer = "-";
    }
  } else if (answer === "-") {
    stdin = await vscode.env.clipboard.readText();
  }
  return serial(`verify:${norm(s.folder)}`, async () => {
    const r = await runSlk(["verify", answer!, s.folder], s.folder, { stdin, title: `slk verify ${s.name}` });
    const o = r.outcome;
    if (o.kind !== "result") {
      publish(`verify:${norm(s.folder)}`, []);
      showProblem(o, false);
      return undefined;
    }
    publish(`verify:${norm(s.folder)}`, place(o.envelope, [s.folder], s.manifest, vscode.Uri.file(s.folder)));
    report(`Verify ${s.name}: ${summary(o.envelope.counts)}`, o.envelope, "the upload does NOT match the files");
    return o.envelope;
  });
}

async function initStep(arg: unknown, nameArg?: string): Promise<Envelope | undefined> {
  let parent: string | undefined;
  let wsRoot: string | undefined;  // the workspace folder the new step must stay in
  if (arg instanceof vscode.Uri && isDir(arg.fsPath)) {
    parent = arg.fsPath;
    wsRoot = vscode.workspace.getWorkspaceFolder(arg)?.uri.fsPath;
    if (!wsRoot) {
      void vscode.window.showErrorMessage(`${parent} is not inside an open workspace folder.`);
      return undefined;
    }
  }
  if (!parent) {
    const folders = vscode.workspace.workspaceFolders ?? [];
    if (folders.length === 0) {
      void vscode.window.showWarningMessage("Open a folder first: the step folder is made inside it.");
      return undefined;
    }
    const wf = folders.length === 1 ? folders[0] : await vscode.window.showWorkspaceFolderPick();
    if (!wf) return undefined;
    parent = wf.uri.fsPath;
    wsRoot = parent;
  }
  const name = nameArg ?? await vscode.window.showInputBox({
    title: "Start a new step folder",
    prompt: `Folder for the step, relative to ${parent} (slk init writes slk.toml, README.md and handin-drafts.md)`,
    placeHolder: "ledger/MY-STEP",
    validateInput: validateStepName,
  });
  if (!name) return undefined;
  if (validateStepName(name)) return undefined;
  if (!insideReally(wsRoot ?? parent, parent, name.trim())) {
    void vscode.window.showErrorMessage(`${name.trim()} would leave the workspace folder through a link; choose another folder.`);
    return undefined;
  }
  // "--" ends the options, so a name that starts with "-" is a folder name, not an option.
  const r = await runSlk(["init", "--", name.trim()], parent, { title: "slk init" });
  const o = r.outcome;
  if (o.kind !== "result") {
    showProblem(o, false);
    return undefined;
  }
  await steps.refresh();
  const root = typeof o.envelope.raw.root === "string" ? o.envelope.raw.root : path.join(parent, name.trim());
  const manifest = vscode.Uri.file(path.join(root, MANIFEST));
  if (!nameArg) {
    await vscode.window.showTextDocument(manifest, { preview: false });
    void vscode.window.showInformationMessage(`Started ${path.basename(root)}: give the README its title, set ` +
      "[lock] and [provenance] in slk.toml as the step needs, and check the step while working.");
  }
  return o.envelope;
}

async function showCredit(arg: unknown): Promise<string | undefined> {
  let where: string | undefined;
  const s = await resolveStepQuietly(arg);
  if (s) where = s.folder;
  else if (arg instanceof vscode.Uri) where = arg.fsPath;
  else if (vscode.window.activeTextEditor?.document.uri.scheme === "file") {
    where = vscode.window.activeTextEditor.document.uri.fsPath;
  } else where = vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
  if (!where) return undefined;
  const cwd = isDir(where) ? where : path.dirname(where);
  const r = await runSlk(["credit", where], cwd, { title: "slk credit" });
  const o = r.outcome;
  if (o.kind !== "result") {
    showProblem(o, false);
    return undefined;
  }
  const sentence = typeof o.envelope.raw.sentence === "string" ? o.envelope.raw.sentence : "";
  output.appendLine(sentence);
  void vscode.window.showInformationMessage(sentence, "Copy").then((pick) => {
    if (pick === "Copy") void vscode.env.clipboard.writeText(sentence);
  });
  return sentence;
}

async function resolveStepQuietly(arg: unknown): Promise<Step | undefined> {
  if (arg && typeof arg === "object" && "step" in arg && (arg as { step: unknown }).step instanceof Step) {
    return (arg as { step: Step }).step;
  }
  if (arg instanceof vscode.Uri) return steps.find(arg.fsPath) ?? stepOf(arg.fsPath);
  return undefined;
}

// ---------------------------------------------------------------------------------------------------------------
// Run on save, status bar

function onSave(doc: vscode.TextDocument): void {
  if (doc.uri.scheme !== "file") return;
  const config = vscode.workspace.getConfiguration("synthLab", doc.uri);
  if (!config.get<boolean>("runOnSave", false)) return;
  const s = stepOf(doc.uri.fsPath);
  if (!s) return;
  const delay = Math.max(100, config.get<number>("runOnSaveDelay", 800));
  const isDrafts = path.basename(doc.uri.fsPath) === DRAFTS;
  const key = isDrafts ? `drafts:${norm(doc.uri.fsPath)}` : `check:${norm(s.folder)}`;
  clearTimeout(timers.get(key));
  timers.set(key, setTimeout(() => {
    timers.delete(key);
    void (isDrafts ? checkDrafts(doc.uri, true) : checkStep(s, true));
  }, delay));
}

function updateStatus(): void {
  const doc = vscode.window.activeTextEditor?.document;
  const s = doc?.uri.scheme === "file" ? stepOf(doc.uri.fsPath) : undefined;
  if (!s) {
    statusItem.hide();
    return;
  }
  const r = steps.checks.get(norm(s.folder));
  const icon = !r ? "$(beaker)" : r.problem ? "$(question)" : r.error ? "$(error)" : r.warning ? "$(warning)" : "$(pass)";
  statusItem.text = `${icon} ${s.name}` + (r ? `: ${r.problem ? "could not check" : summary(r)}` : "");
  statusItem.tooltip = `Synthesis Lab step ${s.relative}` + (r ? "" : " (not checked yet)") + "\nClick to check it.";
  statusItem.command = { command: "synthLab.checkStep", title: "Check step", arguments: [vscode.Uri.file(s.folder)] };
  statusItem.backgroundColor = r?.error ? new vscode.ThemeColor("statusBarItem.errorBackground") : undefined;
  statusItem.show();
}

/** parent/name, with every link in its existing part resolved, is still inside parent (real path). */
/** Whether parent/name, once links are resolved, is still inside the workspace folder root (resolved too). */
function insideReally(root: string, parent: string, name: string): boolean {
  let real: string;
  try {
    real = fs.realpathSync(root);
  } catch {
    return false;
  }
  let p = path.resolve(parent, name);
  while (!fs.existsSync(p)) {
    const up = path.dirname(p);
    if (up === p) return false;
    p = up;
  }
  let target: string;
  try {
    target = fs.realpathSync(p);
  } catch {
    return false;
  }
  const rel = path.relative(real, target);
  return rel !== ".." && !rel.startsWith(".." + path.sep) && !path.isAbsolute(rel);
}

function realOrSelf(p: string): string {
  try {
    return fs.realpathSync(p);
  } catch {
    return p;
  }
}

function isFile(p: string): boolean {
  try {
    return fs.statSync(p).isFile();
  } catch {
    return false;
  }
}

function isDir(p: string): boolean {
  try {
    return fs.statSync(p).isDirectory();
  } catch {
    return false;
  }
}
