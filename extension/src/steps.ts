// The "Synthesis Lab steps" view: every step folder (a folder with its own slk.toml) in the workspace, with its last
// check result, its slk.toml and its drafts file when there is one.

import * as fs from "fs";
import * as path from "path";
import * as vscode from "vscode";
import { summary } from "./envelope";

export const DRAFTS = "handin-drafts.md";
export const MANIFEST = "slk.toml";
// The folders slk's walk never enters (NEVER and NEVER_DIRS in src/slk/checks.py), so a test download of VS Code
// (.vscode-test) or a dependency's own slk.toml is never listed as a step.
const EXCLUDE = "**/{node_modules,.git,.hg,.svn,.venv,venv,__pycache__,.tox,.nox,.mypy_cache,.pytest_cache," +
  ".ruff_cache,.ipynb_checkpoints,.vscode-test,.hypothesis,.eggs,*.egg-info,.direnv}/**";

export interface LastResult {
  error: number;
  warning: number;
  note: number;
  ok: boolean;
  when: Date;
  /** A run that did not produce a result (usage problem, interpreter missing): its message. */
  problem?: string;
}

export class Step {
  constructor(
    readonly folder: string,
    readonly workspaceFolder: vscode.WorkspaceFolder | undefined,
  ) {}
  get name(): string {
    return path.basename(this.folder);
  }
  get manifest(): string {
    return path.join(this.folder, MANIFEST);
  }
  get drafts(): string | undefined {
    const p = path.join(this.folder, DRAFTS);
    return fs.existsSync(p) ? p : undefined;
  }
  get relative(): string {
    return this.workspaceFolder ? path.relative(this.workspaceFolder.uri.fsPath, this.folder) || "." : this.folder;
  }
}

type Node = { kind: "step"; step: Step } | { kind: "file"; step: Step; file: string; role: "manifest" | "drafts" };

export class StepsProvider implements vscode.TreeDataProvider<Node> {
  private readonly changed = new vscode.EventEmitter<Node | undefined>();
  readonly onDidChangeTreeData = this.changed.event;
  /** A step folder that is no longer there (its norm()'d path): its diagnostics should go. */
  readonly removed = new vscode.EventEmitter<string>();
  private steps: Step[] = [];
  private previous = new Set<string>();
  readonly checks = new Map<string, LastResult>();
  readonly draftChecks = new Map<string, LastResult>();

  all(): Step[] {
    return this.steps;
  }

  find(folder: string): Step | undefined {
    const n = norm(folder);
    return this.steps.find((s) => norm(s.folder) === n);
  }

  /** Find the step folders again. A folder with an slk.toml that holds other step folders (the root of a
   * contributions repository, whose slk.toml often holds only the [credit] table) is not listed as a step. */
  async refresh(): Promise<void> {
    const uris = await vscode.workspace.findFiles(`**/${MANIFEST}`, EXCLUDE);
    const folders = [...new Set(uris.map((u) => path.dirname(u.fsPath)))];
    const isParent = (f: string) => folders.some((g) => g !== f && norm(g).startsWith(norm(f) + path.sep));
    this.steps = folders
      .filter((f) => !isParent(f))
      .map((f) => new Step(f, vscode.workspace.getWorkspaceFolder(vscode.Uri.file(f))))
      .sort((a, b) => a.relative.localeCompare(b.relative));
    const known = new Set(this.steps.map((st) => norm(st.folder)));
    for (const k of new Set([...this.previous, ...this.checks.keys()])) {
      if (!known.has(k)) {
        this.checks.delete(k);
        this.removed.fire(k);
      }
    }
    this.previous = known;
    this.changed.fire(undefined);
  }

  update(): void {
    this.changed.fire(undefined);
  }

  getChildren(node?: Node): Node[] {
    if (!node) return this.steps.map((step) => ({ kind: "step", step }));
    if (node.kind !== "step") return [];
    const out: Node[] = [{ kind: "file", step: node.step, file: node.step.manifest, role: "manifest" }];
    const d = node.step.drafts;
    if (d) out.push({ kind: "file", step: node.step, file: d, role: "drafts" });
    return out;
  }

  getTreeItem(node: Node): vscode.TreeItem {
    if (node.kind === "step") {
      const s = node.step;
      const item = new vscode.TreeItem(s.name, vscode.TreeItemCollapsibleState.Collapsed);
      const last = this.checks.get(norm(s.folder));
      const parent = path.dirname(s.relative);
      item.description = [describe(last), parent && parent !== "." ? parent : ""].filter(Boolean).join("  ·  ");
      item.iconPath = icon(last);
      item.tooltip = tooltip(s.folder, last, "check");
      item.contextValue = "step";
      item.resourceUri = vscode.Uri.file(s.folder);
      item.id = `step:${s.folder}`;
      return item;
    }
    const item = new vscode.TreeItem(path.basename(node.file), vscode.TreeItemCollapsibleState.None);
    item.resourceUri = vscode.Uri.file(node.file);
    item.command = { command: "vscode.open", title: "Open", arguments: [vscode.Uri.file(node.file)] };
    item.contextValue = node.role;
    item.id = `${node.role}:${node.file}`;
    if (node.role === "drafts") {
      const last = this.draftChecks.get(norm(node.file));
      item.description = describe(last);
      item.iconPath = icon(last);
      item.tooltip = tooltip(node.file, last, "drafts check");
    }
    return item;
  }
}

export function describe(last: LastResult | undefined): string {
  if (!last) return "not checked";
  if (last.problem) return "could not check";
  return summary(last);
}

function icon(last: LastResult | undefined): vscode.ThemeIcon {
  if (!last) return new vscode.ThemeIcon("circle-outline");
  if (last.problem) return new vscode.ThemeIcon("question", new vscode.ThemeColor("problemsWarningIcon.foreground"));
  if (last.error) return new vscode.ThemeIcon("error", new vscode.ThemeColor("problemsErrorIcon.foreground"));
  if (last.warning) return new vscode.ThemeIcon("warning", new vscode.ThemeColor("problemsWarningIcon.foreground"));
  return new vscode.ThemeIcon("pass", new vscode.ThemeColor("testing.iconPassed"));
}

function tooltip(p: string, last: LastResult | undefined, what: string): string {
  if (!last) return `${p}\nNot checked yet.`;
  const when = last.when.toLocaleTimeString();
  if (last.problem) return `${p}\nLast ${what} (${when}) could not run: ${last.problem}`;
  return `${p}\nLast ${what} (${when}): ${last.error} errors, ${last.warning} warnings, ${last.note} notes` +
    (last.ok ? "" : "\nNot ready to hand in.");
}

export function norm(p: string): string {
  const n = path.normalize(p).replace(/[\\/]+$/, "");
  return process.platform === "win32" ? n.toLowerCase() : n;
}
