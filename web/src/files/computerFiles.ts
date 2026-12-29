// The files of this computer (GET /v1/files, app/core/computer_files_routes.py), shared by everything on the page that
// shows them: the switch that lets the agent look at them, what it moved or deleted, and the edited copies it made. The
// page never sends a path of the computer.
import { useEffect, useSyncExternalStore } from "react";
import { api, json } from "../api/client";
import type { components } from "../api/schema";

export type ComputerFiles = components["schemas"]["ComputerFiles"];
export type ChangeSet = components["schemas"]["ChangeSet"];
export type FileCopy = components["schemas"]["FileCopy"];
export type CopyDetails = components["schemas"]["FileCopyDetails"];
export type CopyView = components["schemas"]["FileCopyView"];
export type Side = "new" | "old";

let state: ComputerFiles | null = null;
const listeners = new Set<() => void>();
const set = (next: ComputerFiles | null) => { state = next; listeners.forEach(listener => listener()); };

export async function loadFiles(): Promise<void> {
  const found = await api<Partial<ComputerFiles> | null>("/v1/files");
  if (found && "on" in found) set(found as ComputerFiles);
}

/** null until the app answered. */
export function useFiles(): ComputerFiles | null {
  useEffect(() => { void loadFiles().catch(() => undefined); }, []);
  return useSyncExternalStore(listener => { listeners.add(listener); return () => { listeners.delete(listener); }; }, () => state);
}

export async function allowFiles(on: boolean): Promise<void> {
  set(await api<ComputerFiles>(`/v1/files/${on ? "on" : "off"}`, json({})));
}

export async function undoChanges(id: string): Promise<ChangeSet> {
  const undone = await api<ChangeSet>(`/v1/files/changes/${id}/undo`, json({}));
  if (state) set({ ...state, changes: state.changes.map(change => change.id === id ? undone : change) });
  return undone;
}

export async function discardCopy(id: string): Promise<void> {
  set(await api<ComputerFiles>(`/v1/files/copies/${id}/discard`, json({})));
}

export const copyDetails = (id: string) => api<CopyDetails>(`/v1/files/copies/${id}`);
export const copyView = (id: string, side: Side) => api<CopyView>(`/v1/files/copies/${id}/view?side=${side}`);
export const pagePicture = (id: string, side: Side, page: number) => `/v1/files/copies/${id}/pages/${page}?side=${side}&width=1400`;
export const copyDownload = (id: string) => `/v1/files/copies/${id}/download`;

/** "Giải tích" of "D:\Học tập\Giải tích". */
export const lastName = (path: string) => path.split(/[\\/]/).filter(Boolean).pop() ?? path;

/** For the tests: as when the page opens. */
export const forgetFiles = () => { state = null; };
