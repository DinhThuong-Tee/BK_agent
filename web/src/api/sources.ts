// The source panel's document (GET /v1/sources/document, app/skill_runtime/student_qa/retrieval/sources.py).
import { api } from "./client";
import type { components } from "./schema";

export type SourceDocument = components["schemas"]["SourceDocument"];

export function sourceDocument(source: string, passage: string): Promise<SourceDocument> {
  return api<SourceDocument>(`/v1/sources/document?source=${encodeURIComponent(source)}&passage=${encodeURIComponent(passage)}`);
}
