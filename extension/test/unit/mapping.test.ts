import * as assert from "assert";
import * as path from "path";
import { Finding } from "../../src/envelope";
import { byFile, placeFindings, stepFor, validateStepName } from "../../src/mapping";
import { buildInvocation, expandHome, kitSource, resolveInterpreter } from "../../src/runner";

const STEP = path.resolve("/work/ledger/STEP");
const STAGED = path.resolve("/tmp/slk-stage/STEP");
const MANIFEST = path.join(STEP, "slk.toml");
const existing = new Set([
  MANIFEST, path.join(STEP, "run.log"), path.join(STEP, "out", "result.json"), path.join(STAGED, "requirements-lock.txt"),
]);
const exists = (p: string) => existing.has(path.normalize(p));

const f = (o: Partial<Finding>): Finding => ({ level: "error", rule: "PD1", message: "m", file: null, line: null, ...o });

describe("placeFindings", () => {
  const opts = { bases: [STEP], fallback: MANIFEST, exists };

  it("places a file and 1-based line on the file at the 0-based line", () => {
    const [p] = placeFindings([f({ file: "run.log", line: 3 })], opts);
    assert.deepStrictEqual(p, { file: path.join(STEP, "run.log"), line: 2, level: "error", rule: "PD1", message: "m" });
  });

  it("reads forward slashes in nested paths", () => {
    const [p] = placeFindings([f({ file: "out/result.json", line: 1 })], opts);
    assert.strictEqual(p.file, path.join(STEP, "out", "result.json"));
    assert.strictEqual(p.line, 0);
  });

  it("puts a finding without a file on the slk.toml at line 0", () => {
    const [p] = placeFindings([f({ level: "note", rule: "SL0", message: "ask by hand" })], opts);
    assert.strictEqual(p.file, MANIFEST);
    assert.strictEqual(p.line, 0);
    assert.strictEqual(p.message, "ask by hand");
  });

  it("puts a finding on a file that is not here on the slk.toml, naming the file", () => {
    const [p] = placeFindings([f({ rule: "VF2", file: "gone.py", line: 7, message: "not in the local folder" })], opts);
    assert.strictEqual(p.file, MANIFEST);
    assert.strictEqual(p.message, "gone.py:7: not in the local folder");
    const [q] = placeFindings([f({ rule: "VF2", file: "gone.py", message: "x" })], opts);
    assert.strictEqual(q.message, "gone.py: x");
  });

  it("tries the bases in order (a stage: the step's own file first, then the staged copy)", () => {
    const placed = placeFindings([f({ file: "run.log" }), f({ file: "requirements-lock.txt", rule: "LK1" })],
      { ...opts, bases: [STEP, STAGED] });
    assert.deepStrictEqual(placed.map((p) => p.file), [path.join(STEP, "run.log"), path.join(STAGED, "requirements-lock.txt")]);
  });

  it("uses an absolute file inside a base as it is (a drafts check names the file as given)", () => {
    const abs = path.join(STEP, "run.log");
    const [p] = placeFindings([f({ file: abs.split(path.sep).join("/"), line: 2 })], opts);
    assert.strictEqual(p.file, abs);
  });

  it("never looks up a path outside the bases: absolute elsewhere, or with ..", () => {
    const outside = path.resolve("/work/ledger/secret.txt");
    const seen: string[] = [];
    const spy = (p: string) => {
      seen.push(p);
      return true;
    };
    const placed = placeFindings([f({ file: outside }), f({ file: "../secret.txt" }), f({ file: "../../x/y" })],
      { ...opts, exists: spy });
    assert.deepStrictEqual(placed.map((p) => p.file), [MANIFEST, MANIFEST, MANIFEST]);
    assert.deepStrictEqual(seen, [], "an outside path was looked up");
    assert.match(placed[1].message, /^\.\.\/secret\.txt: /);
  });

  it("places a file whose name starts with two dots", () => {
    const [p] = placeFindings([f({ file: "..notes.md" })], { ...opts, exists: () => true });
    assert.strictEqual(p.file, path.join(STEP, "..notes.md"));
  });

  it("does not place a finding on a file reached through a link that leaves the step", () => {
    const linked = path.join(STEP, "linked", "output.json");
    const real = (p: string) => (path.normalize(p) === linked ? path.resolve("/elsewhere/output.json") : p);
    const placed = placeFindings([f({ file: "linked/output.json" }), f({ file: "run.log" })],
      { ...opts, exists: () => true, realpath: real });
    assert.deepStrictEqual(placed.map((p) => p.file), [MANIFEST, path.join(STEP, "run.log")]);
  });

  it("keeps the level, and hides notes on request", () => {
    const fs = [f({ level: "warning", rule: "VF16" }), f({ level: "note", rule: "SL0" }), f({})];
    assert.deepStrictEqual(placeFindings(fs, opts).map((p) => p.level), ["warning", "note", "error"]);
    assert.deepStrictEqual(placeFindings(fs, { ...opts, hideNotes: true }).map((p) => p.rule), ["VF16", "PD1"]);
  });

  it("groups by file", () => {
    const placed = placeFindings([f({ file: "run.log" }), f({}), f({ file: "run.log", line: 2 })], opts);
    const g = byFile(placed);
    assert.strictEqual(g.get(path.join(STEP, "run.log"))?.length, 2);
    assert.strictEqual(g.get(MANIFEST)?.length, 1);
  });
});

describe("stepFor", () => {
  const steps = [STEP, path.resolve("/work/ledger/OTHER")];

  it("finds the nearest step folder above a file", () => {
    assert.strictEqual(stepFor(path.join(STEP, "out", "result.json"), steps), STEP);
    assert.strictEqual(stepFor(MANIFEST, steps), STEP);
    assert.strictEqual(stepFor(path.resolve("/work/README.md"), steps), undefined);
  });

  it("does not take a sibling with a common prefix", () => {
    assert.strictEqual(stepFor(path.resolve("/work/ledger/STEP-2/a.py"), steps), undefined);
  });

  it("ignores case on Windows only", () => {
    const lower = path.join(STEP.toLowerCase(), "run.py");
    assert.strictEqual(stepFor(lower, steps, "win32"), STEP);
    if (lower !== path.join(STEP, "run.py")) assert.strictEqual(stepFor(lower, steps, "linux"), undefined);
  });
});

describe("validateStepName", () => {
  it("accepts a relative folder and refuses the rest", () => {
    assert.strictEqual(validateStepName("ledger/MY-STEP"), undefined);
    assert.ok(validateStepName("  "));
    assert.ok(validateStepName("../outside"));
    assert.ok(validateStepName("a/../../b"));
    assert.ok(validateStepName(path.resolve("/abs")));
    assert.ok(validateStepName("C:\\x"));
  });
});

describe("buildInvocation", () => {
  it("runs python -P -m slk CMD --json ...", () => {
    const inv = buildInvocation("py3", "", ["check", "STEP"], {});
    assert.strictEqual(inv.command, "py3");
    assert.deepStrictEqual(inv.args, ["-P", "-m", "slk", "check", "--json", "STEP"]);
    assert.strictEqual(inv.slkCommand, "check");
    assert.strictEqual(inv.env.PYTHONIOENCODING, "utf-8");
    assert.strictEqual(inv.env.PYTHONPATH, undefined);
  });

  it("puts --json before a \"--\", so a name starting with - stays a name", () => {
    const inv = buildInvocation("python", "", ["init", "--", "--help"], {});
    assert.deepStrictEqual(inv.args, ["-P", "-m", "slk", "init", "--json", "--", "--help"]);
    const named = buildInvocation("python", "", ["init", "--", "--json"], {});
    assert.deepStrictEqual(named.args, ["-P", "-m", "slk", "init", "--json", "--", "--json"]);
  });

  it("does not add --json twice, and defaults to python", () => {
    assert.deepStrictEqual(buildInvocation("", "", ["credit", "--json"], {}).args.filter((a) => a === "--json").length, 1);
    assert.strictEqual(buildInvocation("", "", ["credit"], {}).command, "python");
  });

  it("makes the kit's src folder the only PYTHONPATH", () => {
    const kit = path.resolve("/kits/synth-lab-kit");
    const has = (p: string) => p === path.join(kit, "src", "slk", "__init__.py");
    const inv = buildInvocation("python", kit, ["check"], { PYTHONPATH: ".", HOME: "/h" }, has);
    assert.strictEqual(inv.env.PYTHONPATH, path.join(kit, "src"));
    assert.strictEqual(inv.env.HOME, "/h");
    assert.strictEqual(kitSource(path.join(kit, "src"), () => false), path.join(kit, "src"));
  });

  it("never passes on the editor's PYTHONPATH, PYTHONHOME or PYTHONSTARTUP, in any spelling", () => {
    const inv = buildInvocation("python", "", ["check"],
      { PythonPath: ".", PYTHONHOME: "/x", PYTHONSTARTUP: "/s.py", PATH: "/bin" }, () => false);
    assert.deepStrictEqual(Object.keys(inv.env).filter((k) => /^python(path|home|startup)$/i.test(k)), []);
    assert.strictEqual(inv.env.PATH, "/bin");
  });
});

describe("expandHome", () => {
  it("reads a leading ~ as the home folder and makes the path absolute", () => {
    const home = path.resolve("/home/someone");
    assert.strictEqual(expandHome("~/synth-lab-kit", home), path.join(home, "synth-lab-kit"));
    assert.strictEqual(expandHome("~", home), home);
    assert.strictEqual(expandHome("kits/x", home), path.resolve("kits/x"));
  });
});

describe("resolveInterpreter", () => {
  it("finds a bare name on PATH only, never in the working folder", () => {
    const has = (p: string) => p === path.posix.join("/usr/bin", "python3") || p === "/step/python3";
    assert.strictEqual(resolveInterpreter("python3", "/step", { PATH: ".:/usr/bin" }, has, "linux"), "/usr/bin/python3");
    // Not on PATH: no name to run at all (the system would look in the working folder again).
    assert.strictEqual(resolveInterpreter("python3", "/step", { PATH: "" }, has, "linux"), undefined);
    assert.strictEqual(resolveInterpreter("python3", "/step", { PATH: "." }, has, "linux"), undefined);
  });

  it("adds .exe on Windows, and skips relative PATH entries", () => {
    const has = (p: string) => p.toLowerCase() === "c:\\py\\python.exe";
    assert.strictEqual(resolveInterpreter("python", "C:\\w", { Path: ".;C:\\py" }, has, "win32")?.toLowerCase(),
      "c:\\py\\python.exe");
  });

  it("reads quoted Windows PATH entries and adds .exe to a versioned name", () => {
    const has = (p: string) => p.toLowerCase() === "c:\\program files\\py\\python3.12.exe";
    assert.strictEqual(resolveInterpreter("python3.12", "C:\\w", { PATH: '"C:\\Program Files\\py"' }, has, "win32")
      ?.toLowerCase(), "c:\\program files\\py\\python3.12.exe");
  });

  it("expands a leading ~ in the interpreter setting", () => {
    assert.strictEqual(resolveInterpreter("~/venv/bin/python", "/ws", { HOME: "/home/someone" }, () => false, "linux"),
      "/home/someone/venv/bin/python");
  });

  it("resolves a relative path against the workspace folder and keeps an absolute one", () => {
    assert.strictEqual(resolveInterpreter(".venv/bin/python", "/ws", {}, () => false, "linux"), "/ws/.venv/bin/python");
    assert.strictEqual(resolveInterpreter("/opt/py/bin/python", "/ws", {}, () => false, "linux"), "/opt/py/bin/python");
    assert.strictEqual(resolveInterpreter("", "/ws", { PATH: "" }, () => false, "linux"), undefined);
  });
});
