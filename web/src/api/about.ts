// This copy of the app (GET /v1/app, app/core/about.py): installed or run from the repo, its versions, its address.
import { useEffect, useState } from "react";
import { api } from "./client";
import type { components } from "./schema";

export type About = components["schemas"]["About"];

/** null until the app has answered, and when it does not. */
export function useAbout(): About | null {
  const [about, setAbout] = useState<About | null>(null);
  useEffect(() => {
    let left = false;
    api<About>("/v1/app").then(found => { if (!left) setAbout(found); }).catch(() => undefined);
    return () => { left = true; };
  }, []);
  return about;
}
