// Running slk: `<python> -P -m slk <args> --json`, with PYTHONPATH extended by the kit path when one is set.
// `-P` (Python 3.11+, which the kit needs anyway) keeps the working folder off sys.path, so a folder in the workspace
// named `slk` can never stand in for the kit. No `vscode` import here.

import { spawn } from "child_process";
import * as fs from "fs";
import * as os from "os";
import * as path from "path";
import { interpret, Outcome } from "./envelope";

export interface Invocation {
  command: string;
  args: string[];
  env: NodeJS.ProcessEnv;
  /** The slk command (check, stage...), which the answer must name. */
  slkCommand?: string;
}

/** Python variables that would change what `-m slk` imports or runs; never passed on from the editor's environment.
 * The kit path, when set, is the only PYTHONPATH. */
const DROPPED = ["PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONSAFEPATH", "PYTHONUSERBASE", "PYTHONNOUSERSITE",
  "PYTHONPLATLIBDIR", "PYTHONINSPECT", "PYTHONEXECUTABLE"];

/** A bare interpreter name (python, py, python3) found on PATH only, never in the working folder (Windows looks in
 * the current folder first, which here is the step folder). A path, absolute or relative, is resolved against
 * `base` (the workspace folder). Always an absolute path, or undefined when a bare name is not on PATH: the caller
 * must not run a bare name, which the system would look up again, the working folder first. */
export function resolveInterpreter(
  python: string,
  base: string,
  env: NodeJS.ProcessEnv = process.env,
  exists: (p: string) => boolean = isFile,
  platform: string = process.platform,
): string | undefined {
  const lib = platform === "win32" ? path.win32 : path.posix;
  let p = python.trim() || "python";
  if (p === "~" || /^~[\\/]/.test(p)) p = lib.join(home(env), p.slice(1));
  if (lib.isAbsolute(p)) return p;
  if (/[\\/]/.test(p)) return lib.resolve(base, p);
  const get = (name: string) => env[Object.keys(env).find((k) => k.toUpperCase() === name) ?? name];
  const dirs = (get("PATH") ?? "").split(platform === "win32" ? ";" : ":")
    .map((d) => d.trim().replace(/^"(.*)"$/, "$1"))  // Windows allows quoted entries
    .filter((d) => d && lib.isAbsolute(d));
  // A versioned name (python3.12) still needs .exe on Windows; only an explicit .exe or .com is taken as it is.
  const exts = platform === "win32" && !/\.(exe|com)$/i.test(p)
    ? (get("PATHEXT") || ".COM;.EXE").split(";").filter((e) => /^\.(exe|com)$/i.test(e))
    : [""];
  for (const d of dirs) {
    for (const e of exts) {
      const c = lib.join(d, p + e);
      if (exists(c)) return c;
    }
  }
  return undefined;
}

function isFile(p: string): boolean {
  try {
    if (!fs.statSync(p).isFile()) return false;
    if (process.platform !== "win32") fs.accessSync(p, fs.constants.X_OK);  // an interpreter must be executable
    return true;
  } catch {
    return false;
  }
}

function home(env: NodeJS.ProcessEnv): string {
  return env.HOME || env.USERPROFILE || os.homedir();
}

/** A leading ~ as the home folder, and the path made absolute. */
export function expandHome(p: string, home: string = os.homedir()): string {
  const e = p === "~" ? home : /^~[\\/]/.test(p) ? path.join(home, p.slice(2)) : p;
  return path.resolve(e);
}

/** The folder to add to PYTHONPATH for a kit path: its `src` when that holds the package, else the path itself. */
export function kitSource(kitPath: string, exists: (p: string) => boolean = fs.existsSync): string {
  const src = path.join(kitPath, "src");
  return exists(path.join(src, "slk", "__init__.py")) ? src : kitPath;
}

export function buildInvocation(
  python: string,
  kitPath: string,
  slkArgs: string[],
  baseEnv: NodeJS.ProcessEnv = process.env,
  exists: (p: string) => boolean = fs.existsSync,
): Invocation {
  const env: NodeJS.ProcessEnv = {};
  for (const [k, v] of Object.entries(baseEnv)) {
    if (!DROPPED.includes(k.toUpperCase())) env[k] = v;
  }
  env.PYTHONIOENCODING = "utf-8";
  env.PYTHONUTF8 = "1";
  if (kitPath.trim()) env.PYTHONPATH = kitSource(expandHome(kitPath.trim()), exists);
  // --json goes right after the command, before any "--" that ends the options (after it, "--json" is a name).
  const [cmd, ...rest] = slkArgs;
  const end = rest.indexOf("--");
  const options = end < 0 ? rest : rest.slice(0, end);
  const args = ["-P", "-m", "slk", ...(cmd === undefined ? [] : [cmd]),
    ...(options.includes("--json") ? [] : ["--json"]), ...rest];
  return { command: python || "python", args, env, slkCommand: cmd };
}

export interface RunOptions {
  cwd: string;
  stdin?: string;
  timeoutMs?: number;
}

export interface RunResult {
  outcome: Outcome;
  stdout: string;
  stderr: string;
  commandLine: string;
}

/** Run one slk command and interpret its output. Never throws: a missing interpreter or a timeout is a failure. */
export function run(inv: Invocation, opts: RunOptions): Promise<RunResult> {
  const commandLine = [inv.command, ...inv.args].map(quote).join(" ");
  return new Promise((resolveRun) => {
    let stdout = "";
    let stderr = "";
    let settled = false;
    const done = (outcome: Outcome) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      resolveRun({ outcome, stdout, stderr, commandLine });
    };
    let child: ReturnType<typeof spawn>;
    try {
      child = spawn(inv.command, inv.args, { cwd: opts.cwd, env: inv.env, windowsHide: true, shell: false });
    } catch (e) {
      resolveRun({ outcome: { kind: "failure", message: notStarted(inv.command, e) }, stdout, stderr, commandLine });
      return;
    }
    const timeoutMs = opts.timeoutMs ?? 120_000;
    const timer = setTimeout(() => {
      child.kill();
      done({ kind: "failure", message: `slk did not finish within ${Math.round(timeoutMs / 1000)} s` });
    }, timeoutMs);
    child.stdout?.setEncoding("utf8").on("data", (d: string) => (stdout += d));
    child.stderr?.setEncoding("utf8").on("data", (d: string) => (stderr += d));
    child.on("error", (e) => done({ kind: "failure", message: notStarted(inv.command, e) }));
    child.on("close", (code) => {
      let outcome = interpret(code, stdout, stderr, inv.slkCommand);
      if (code === 2 && /Unknown option: -P/.test(stderr)) {
        outcome = { kind: "failure", message: `The interpreter "${inv.command}" is older than Python 3.11, which slk ` +
          "needs. Set synthLab.pythonPath to Python 3.11 or later." };
      }
      if (outcome.kind === "failure" && /No module named slk/.test(stderr)) {
        outcome.message =
          "The interpreter has no slk module. Install the kit for it (python -m pip install <kit folder>) or set " +
          "synthLab.kitPath to a clone of synth-lab-kit.";
      }
      done(outcome);
    });
    child.stdin?.on("error", () => undefined);
    if (opts.stdin !== undefined) child.stdin?.end(opts.stdin, "utf8");
    else child.stdin?.end();
  });
}

function notStarted(command: string, e: unknown): string {
  const why = e instanceof Error ? e.message : String(e);
  return `Could not start the Python interpreter "${command}" (${why}). Set synthLab.pythonPath, or select an ` +
    "interpreter in the Python extension.";
}

function quote(a: string): string {
  return /[\s"]/.test(a) ? `"${a.replace(/"/g, '\\"')}"` : a;
}
