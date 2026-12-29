// The agent's work folder (GET /v1/work-folder, app/core/work_folder_routes.py), shared by everything on the page that
// shows it. The folder is always picked in Windows' own dialog: in the app's window through its bridge, from a browser tab
// by asking the app to open it. The page never sends a path.
import { useEffect, useSyncExternalStore } from "react";
import { api, json } from "../api/client";
import type { components } from "../api/schema";

export type WorkFolderState = components["schemas"]["WorkFolder"];
export type ChangeSet = components["schemas"]["ChangeSet"];
type Chosen = components["schemas"]["Chosen"];

let state: WorkFolderState | null = null;
const listeners = new Set<() => void>();
const set = (next: WorkFolderState | null) => { state = next; listeners.forEach(listener => listener()); };

export async function loadWorkFolder(): Promise<void> {
  const found = await api<Partial<WorkFolderState> | null>("/v1/work-folder");
  if (found && "folder" in found) set(found as WorkFolderState);
}

/** null until the app answered. */
export function useWorkFolder(): WorkFolderState | null {
  useEffect(() => { void loadWorkFolder().catch(() => undefined); }, []);
  return useSyncExternalStore(listener => { listeners.add(listener); return () => { listeners.delete(listener); }; }, () => state);
}

/** Resolves true once a folder was chosen, false when the dialog was closed; throws with the reason it was refused. */
export async function pickWorkFolder(): Promise<boolean> {
  const bridge = window.pywebview?.api;
  const chosen = bridge?.pick_folder ? await bridge.pick_folder() : await api<Chosen>("/v1/work-folder/choose", json({}));
  if (chosen.error) throw new Error(chosen.error);
  if (chosen.path) await loadWorkFolder();
  return Boolean(chosen.path);
}

export async function clearWorkFolder(): Promise<void> {
  set(await api<WorkFolderState>("/v1/work-folder/clear", json({})));
}

export async function undoChanges(id: string): Promise<ChangeSet> {
  const undone = await api<ChangeSet>(`/v1/work-folder/changes/${id}/undo`, json({}));
  if (state) set({ ...state, changes: state.changes.map(change => change.id === id ? undone : change) });
  return undone;
}

/** "Giải tích" of "D:\Học tập\Giải tích". */
export const folderName = (path: string) => path.split(/[\\/]/).filter(Boolean).pop() ?? path;

/** For the tests: as when the page opens. */
export const forgetWorkFolder = () => { state = null; };
