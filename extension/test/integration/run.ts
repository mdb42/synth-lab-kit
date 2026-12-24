// Runs the integration suite in a real VS Code (downloaded once into .vscode-test/) with this extension loaded,
// on a throwaway workspace holding a copy of the kit's fictional example step. It runs the real slk from this
// repository (synthLab.kitPath), so Python 3.11 or later must be on PATH (or named by SLK_PYTHON).

import * as fs from "fs";
import * as os from "os";
import * as path from "path";
import { runTests } from "@vscode/test-electron";

async function main(): Promise<void> {
  const extensionDevelopmentPath = path.resolve(__dirname, "../../..");
  const kit = path.resolve(extensionDevelopmentPath, "..");
  const extensionTestsPath = path.resolve(__dirname, "suite", "index");
  const ws = fs.mkdtempSync(path.join(os.tmpdir(), "slk-ext-ws-"));
  const userData = fs.mkdtempSync(path.join(os.tmpdir(), "slk-ext-user-"));
  try {
    fs.cpSync(path.join(kit, "examples", "example-step"), path.join(ws, "ledger", "EX-COOLING"), { recursive: true });
    // The root of a contributions repository: an slk.toml with only [credit], which the view must not list as a step.
    fs.writeFileSync(path.join(ws, "slk.toml"), '[credit]\nsubject = "analysis"\n');
    fs.mkdirSync(path.join(ws, ".git"));
    fs.mkdirSync(path.join(ws, ".vscode"));
    // The interpreter and the kit path are user settings only (scope "machine"): a workspace cannot set them, which
    // the suite checks with a workspace setting that must be ignored.
    fs.writeFileSync(path.join(ws, ".vscode", "settings.json"), JSON.stringify({
      "synthLab.pythonPath": "./not-a-python",
      "synthLab.runOnSaveDelay": 200,
    }, null, 2));
    fs.mkdirSync(path.join(userData, "User"), { recursive: true });
    fs.writeFileSync(path.join(userData, "User", "settings.json"), JSON.stringify({
      "synthLab.kitPath": kit,
      "synthLab.pythonPath": process.env.SLK_PYTHON || (process.platform === "win32" ? "python" : "python3"),
    }, null, 2));
    await runTests({
      extensionDevelopmentPath,
      extensionTestsPath,
      version: process.env.VSCODE_TEST_VERSION || "stable",
      launchArgs: [ws, `--user-data-dir=${userData}`, "--disable-workspace-trust", "--disable-extensions", "--skip-welcome",
        "--skip-release-notes"],
      extensionTestsEnv: { SLK_TEST_WORKSPACE: ws, SLK_CONFIG: "" },
    });
  } finally {
    fs.rmSync(ws, { recursive: true, force: true });
    fs.rmSync(userData, { recursive: true, force: true });
  }
}

main().catch((e) => {
  console.error("Integration tests failed:", e);
  process.exit(1);
});
