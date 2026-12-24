// Findings to Problems-panel entries. Pure (no `vscode` import), so the unit tests run under plain Node; the
// extension turns each Placed entry into a vscode.Diagnostic.

import * as path from "path";
import { Finding, Level } from "./envelope";

export interface Placed {
  /** Absolute path of the file the entry belongs to. */
  file: string;
  /** 0-based line; 0 when slk gave none. */
  line: number;
  level: Level;
  rule: string;
  message: string;
}

export interface PlaceOptions {
  /** Folders a relative `file` is resolved against, in order; the first where the file exists wins. */
  bases: string[];
  /** Where findings without a file go, and those whose file does not exist locally: the step's slk.toml, or the
   * checked file itself for a text check outside any step. */
  fallback: string;
  /** Leave notes out. */
  hideNotes?: boolean;
  exists: (p: string) => boolean;
  /** The real path (links resolved), for the containment check; default: the path as it is. */
  realpath?: (p: string) => string;
}

/** Map each finding to a file and line. A finding with a file that exists under one of the bases is placed there
 * (slk's lines are 1-based); one without a file, or with a file that is not here (a file missing from the folder,
 * the lock file added from a parent folder), is placed on the fallback at line 1, its message prefixed with the
 * file it names so nothing is lost. */
export function placeFindings(findings: Finding[], opts: PlaceOptions): Placed[] {
  const out: Placed[] = [];
  for (const f of findings) {
    if (opts.hideNotes && f.level === "note") continue;
    const target = f.file === null ? null : resolve(f.file, opts);
    if (target !== null) {
      out.push({ file: target, line: f.line ? f.line - 1 : 0, level: f.level, rule: f.rule, message: f.message });
    } else {
      const prefix = f.file === null ? "" : f.line ? `${f.file}:${f.line}: ` : `${f.file}: `;
      out.push({ file: opts.fallback, line: 0, level: f.level, rule: f.rule, message: prefix + f.message });
    }
  }
  return out;
}

/** The local file a finding names, only inside one of the bases (or the fallback itself): a path from slk's output
 * that leaves them (absolute elsewhere, or with "..") is never looked up, and its finding goes on the fallback. */
function resolve(file: string, opts: PlaceOptions): string | null {
  const native = file.split("/").join(path.sep);
  const candidates = path.isAbsolute(native) ? [path.normalize(native)] : opts.bases.map((b) => path.resolve(b, native));
  const real = opts.realpath ?? ((x: string) => x);
  for (const p of candidates) {
    const lexical = sameFile(p, opts.fallback) || opts.bases.some((b) => within(p, b));
    if (!lexical || !opts.exists(p)) continue;
    // A link inside the step that points outside it does not count as inside.
    if (sameFile(real(p), real(opts.fallback)) || opts.bases.some((b) => within(real(p), real(b)))) return p;
  }
  return null;
}

function within(p: string, base: string): boolean {
  const rel = path.relative(path.resolve(base), p);
  return rel !== "" && rel !== ".." && !rel.startsWith(".." + path.sep) && !path.isAbsolute(rel);
}

function sameFile(a: string, b: string): boolean {
  const n = (x: string) => (process.platform === "win32" ? path.resolve(x).toLowerCase() : path.resolve(x));
  return n(a) === n(b);
}

/** Group placed entries by file. */
export function byFile(placed: Placed[]): Map<string, Placed[]> {
  const m = new Map<string, Placed[]>();
  for (const p of placed) {
    const list = m.get(p.file);
    if (list) list.push(p);
    else m.set(p.file, [p]);
  }
  return m;
}

/** The step folder a file belongs to: the nearest folder from the file's own upward that is one of the known step
 * folders. Paths are compared case-insensitively on Windows. */
export function stepFor(file: string, steps: string[], platform: string = process.platform): string | undefined {
  const norm = (p: string) => {
    const n = path.normalize(p).replace(/[\\/]+$/, "");
    return platform === "win32" ? n.toLowerCase() : n;
  };
  const known = new Map(steps.map((s) => [norm(s), s]));
  let d = path.dirname(path.normalize(file));
  for (;;) {
    const hit = known.get(norm(d));
    if (hit !== undefined) return hit;
    const up = path.dirname(d);
    if (up === d) return undefined;
    d = up;
  }
}

/** A step folder name for `slk init`, relative to the chosen folder: undefined when fine, else why not. */
export function validateStepName(v: string): string | undefined {
  const t = v.trim();
  if (!t) return "Give a folder name, such as ledger/MY-STEP.";
  if (path.isAbsolute(t) || /^[a-zA-Z]:/.test(t)) return "Give a path relative to the folder shown.";
  if (t.split(/[\\/]/).some((p) => p === "..")) return "The step folder must be inside the folder shown.";
  return undefined;
}
