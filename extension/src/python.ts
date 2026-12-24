// Which Python runs slk: synthLab.pythonPath (a user setting); else the interpreter selected in the Python extension
// (if it is installed); else `python` on Windows and `python3` elsewhere (macOS and most Linux have no `python`).

import * as vscode from "vscode";

interface PythonExtensionApi {
  environments?: {
    getActiveEnvironmentPath(resource?: vscode.Uri): { path: string } | undefined;
    resolveEnvironment?(env: { path: string }): Promise<{ executable?: { uri?: vscode.Uri } } | undefined>;
  };
}

export async function pythonFor(resource?: vscode.Uri): Promise<string> {
  const configured = vscode.workspace.getConfiguration("synthLab", resource).get<string>("pythonPath", "").trim();
  if (configured) return configured;
  const ext = vscode.extensions.getExtension<PythonExtensionApi>("ms-python.python");
  if (ext) {
    try {
      const api = ext.isActive ? ext.exports : await ext.activate();
      const active = api?.environments?.getActiveEnvironmentPath(resource);
      if (active?.path) {
        const resolved = await api.environments?.resolveEnvironment?.(active);
        const exe = resolved?.executable?.uri?.fsPath;
        return exe || active.path;
      }
    } catch {
      // The Python extension is optional: fall through to `python`.
    }
  }
  return process.platform === "win32" ? "python" : "python3";
}
