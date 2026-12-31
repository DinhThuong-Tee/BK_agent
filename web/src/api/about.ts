// This copy of the app (GET /v1/app, app/core/about.py): installed or run from the repo, its versions, its address, and the new
// version that waits to be installed. Every page asks when it opens, so the first one after an update says so.
import { useEffect, useState } from "react";
import { go } from "../layout/navigate";
import { showToast } from "../layout/popup";
import { store } from "../layout/storage";
import { api } from "./client";
import type { components } from "./schema";

export type About = components["schemas"]["About"];
const VERSION_KEY = "bk-app-version";  // the one this window or browser saw last
let known: About | null = null;

/** Positive when ``a`` is the newer one: "0.10.0" comes after "0.9.0". */
export function compareVersions(a: string, b: string): number {
  const [left, right] = [a, b].map(version => version.split(".").map(Number));
  for (let index = 0; index < Math.max(left.length, right.length); index++) {
    const difference = (left[index] ?? 0) - (right[index] ?? 0);
    if (difference) return difference;
  }
  return 0;
}

/** A hidden window (the app was updated in the tray) says it when it is shown: a notice there would be over by then. */
export function sayWhenChanged(version: string | null): void {
  if (document.visibilityState === "hidden") {
    document.addEventListener("visibilitychange", () => sayWhenChanged(version), { once: true });
    return;
  }
  const before = store.get(VERSION_KEY, "");
  if (!version || version === before) return;
  store.set(VERSION_KEY, version);
  if (!before) return;
  if (compareVersions(version, before) > 0) {
    showToast(`BK-Agent đã lên bản ${version}.`, "success", { label: "Có gì mới", run: () => go("/settings/app") });
  } else {
    showToast(`BK-Agent đã quay lại bản ${version}. Dữ liệu của bạn vẫn còn đủ.`);
  }
}

/** What the last page knew, then the app's answer; null while there is neither. */
export function useAbout(): About | null {
  const [about, setAbout] = useState<About | null>(known);
  useEffect(() => {
    let left = false;
    api<About>("/v1/app").then(found => {
      if (!found) return;
      known = found;
      sayWhenChanged(found.version);
      if (!left) setAbout(found);
    }).catch(() => undefined);
    return () => { left = true; };
  }, []);
  return about;
}
