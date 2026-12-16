"""Strict output checks for the extraction-only GraphRAG runner."""

import math
import json
import re
import unicodedata

MARKER = "EXTRACTION_RECORDS_"
COMPLETE = "<|COMPLETE|>"


class ExtractionQualityError(ValueError):
    """The model returned incomplete or unparsable extraction records."""


def normalize_records(content: str, finish_reason: str) -> tuple[str, list[str]]:
    """Repair layout only; never invent entities, discard edges or complete truncated output."""
    if finish_reason != "stop" or not content:
        return content, []
    original = content
    text = content.strip()
    repairs = []
    if text.startswith("```") and text.endswith("```"):
        lines = text.splitlines()
        if lines[0].strip() in {"```", "```text", "```plaintext"}:
            text = "\n".join(lines[1:-1]).strip()
            repairs.append("outer_code_fence")
    if not text.endswith(COMPLETE):
        return original, []
    body = text[:-len(COMPLETE)].rstrip()
    if body.endswith("##"):
        body = body[:-2].rstrip()
    else:
        repairs.append("completion_separator")
    records = []
    for raw in body.split("##"):
        raw = raw.strip()
        if not raw.startswith(('("entity"<|>', '("relationship"<|>')):
            return original, []
        # A missing final ')' is recoverable only with complete fields and no
        # separate prose lines. All semantic checks still run after normalization.
        if not raw.endswith(")"):
            expected = 4 if raw.startswith('("entity"') else 5
            if len(raw[1:].split("<|>")) != expected or "\n" in raw:
                return original, []
            raw += ")"
            repairs.append("closing_parenthesis")
        fields = raw[1:-1].split("<|>")
        if len(fields) not in (4, 5):
            return original, []
        for index in ([1] if fields[0] == '"entity"' else [1, 2]):
            before = fields[index]
            name = unicodedata.normalize("NFC", before.strip())
            # Remove only balanced outer quotation marks; no fuzzy identity merge.
            if len(name) > 1 and (name[0], name[-1]) in {('"', '"'), ('“', '”')}:
                name = name[1:-1].strip()
            fields[index] = re.sub(r"\s+", " ", name).upper()
            if fields[index] != before:
                repairs.append("name_layout")
        records.append("(" + "<|>".join(fields) + ")")
    return "\n##\n".join([*records, COMPLETE]), sorted(set(repairs))


def source_summary(messages) -> str:
    """Keep distinct source descriptions verbatim, including conflicting scopes."""
    text = messages if isinstance(messages, str) else "\n".join(
        m.get("content", "") for m in messages if isinstance(m.get("content"), str)
    )
    _, marker, value = text.partition("Description List:")
    if not marker:
        raise ExtractionQualityError("missing_source_description_list")
    descriptions, _ = json.JSONDecoder().raw_decode(value.lstrip())
    if not isinstance(descriptions, list) or not all(isinstance(v, str) for v in descriptions):
        raise ExtractionQualityError("invalid_source_description_list")
    result = "\n".join(dict.fromkeys(v.strip() for v in descriptions if v.strip()))
    if not result:
        raise ExtractionQualityError("empty_source_description_list")
    return result


def install_source_summarizer() -> None:
    from graphrag_llm.completion import register_completion
    from graphrag_llm.completion.lite_llm_completion import LiteLLMCompletion
    from graphrag_llm.types import LLMCompletionResponse

    class SourceSummarizer(LiteLLMCompletion):
        def completion(self, /, **kwargs):
            return LLMCompletionResponse(
                id="local-source-summary", object="chat.completion", created=0, model="local-source-summary",
                choices=[{"index": 0, "finish_reason": "stop", "message": {
                    "role": "assistant", "content": source_summary(kwargs["messages"])
                }}],
            )

        async def completion_async(self, /, **kwargs):
            return self.completion(**kwargs)

    register_completion("source_summary", SourceSummarizer, scope="transient")


def validate_records(content: str, finish_reason: str, allowed_types: list[str]) -> dict:
    """Validate the exact delimiters expected by GraphRAG, without guessing repairs.

    An explicit empty extraction is rejected for manual review, rather than
    silently treating a potentially failed request as a successful chunk.
    """
    if finish_reason != "stop":
        raise ExtractionQualityError("response_not_finished")
    if not content or not content.strip():
        raise ExtractionQualityError("empty_content")
    records = [part.strip() for part in content.strip().split("##")]
    if records[-1] != COMPLETE:
        raise ExtractionQualityError("missing_completion_marker_or_delimiter")
    entities = {}
    relationships = []
    types = {name.upper() for name in allowed_types}
    for record in records[:-1]:
        if not (record.startswith("(") and record.endswith(")")):
            raise ExtractionQualityError("invalid_record_or_extra_prose")
        fields = record[1:-1].split("<|>")
        if any(not part.strip() for part in fields):
            raise ExtractionQualityError("empty_field")
        if fields[0] == '"entity"' and len(fields) == 4:
            title, kind = fields[1].strip().upper(), fields[2].strip().upper()
            if kind not in types:
                raise ExtractionQualityError("unknown_entity_type")
            if title in entities:
                raise ExtractionQualityError("duplicate_entity_title")
            entities[title] = kind
        elif fields[0] == '"relationship"' and len(fields) == 5:
            try:
                weight = float(fields[-1])
            except ValueError as exc:
                raise ExtractionQualityError("invalid_relationship_weight") from exc
            if not math.isfinite(weight) or not 1 <= weight <= 10:
                raise ExtractionQualityError("invalid_relationship_weight")
            relationships.append((fields[1].strip().upper(), fields[2].strip().upper()))
        else:
            raise ExtractionQualityError("invalid_record_fields")
    if not entities:
        raise ExtractionQualityError("no_entities_requires_review")
    for source, target in relationships:
        if source not in entities or target not in entities:
            raise ExtractionQualityError("unknown_relationship_endpoint")
        if source == target:
            raise ExtractionQualityError("self_relationship")
    return {"entities": len(entities), "relationships": len(relationships)}


def validate_relation_labels(content: str, allowed_labels) -> None:
    for record in content.split("##"):
        record = record.strip()
        if record.startswith('("relationship"<|>'):
            description = record[1:-1].split("<|>")[3]
            match = re.match(r"^\[([A-Z_]+)\]\s+\S", description)
            if not match or match[1] not in allowed_labels:
                raise ExtractionQualityError("unknown_relationship_label")


def validate_community_report(content: str, finish_reason: str) -> dict:
    """Reject JSON that is syntactically valid but contains an empty report."""
    if finish_reason != 'stop':
        raise ExtractionQualityError('community_not_finished')
    try:
        value = json.loads(content)
    except (ValueError, TypeError) as exc:
        raise ExtractionQualityError('community_invalid_json') from exc
    if not isinstance(value, dict):
        raise ExtractionQualityError('community_not_object')
    for key in ('title', 'summary', 'rating_explanation'):
        if not isinstance(value.get(key), str) or not value[key].strip():
            raise ExtractionQualityError('community_empty_' + key)
    rating = value.get('rating')
    if isinstance(rating, bool) or not isinstance(rating, (int, float)) or not math.isfinite(rating) or not 0 <= rating <= 10:
        raise ExtractionQualityError('community_invalid_rating')
    findings = value.get('findings')
    if not isinstance(findings, list) or not 1 <= len(findings) <= 10:
        raise ExtractionQualityError('community_invalid_findings')
    for finding in findings:
        if not isinstance(finding, dict) or any(not isinstance(finding.get(key), str) or not finding[key].strip() for key in ('summary', 'explanation')):
            raise ExtractionQualityError('community_empty_finding')
    return {'kind': 'community', 'findings': len(findings)}


def trim_community_findings(content: str) -> str:
    """Last-attempt repair: keep the first 10 findings, or turn the model's own
    title/summary into the single finding when it returned none. Adds no new facts."""
    try:
        value = json.loads(content)
    except (ValueError, TypeError):
        return content
    if not isinstance(value, dict) or not isinstance(value.get('findings'), list):
        return content
    findings = value['findings']
    if len(findings) > 10:
        value['findings'] = findings[:10]
    elif not findings and all(isinstance(value.get(k), str) and value[k].strip() for k in ('title', 'summary')):
        value['findings'] = [{'summary': value['title'], 'explanation': value['summary']}]
    else:
        return content
    return json.dumps(value, ensure_ascii=False)


def install_completion_guard(allowed_types: list[str], events: list[dict], event_log=None,
                             relation_labels=None, community_validation=False) -> None:
    """Install a process-local GraphRAG completion extension; never edit site-packages."""
    import hashlib
    import logging
    import time

    def record_event(event):
        events.append(event)
        if event_log is not None:
            with open(event_log, "a", encoding="utf-8") as stream:
                stream.write(json.dumps(event, ensure_ascii=False) + "\n")

    from graphrag_llm.completion import register_completion
    from graphrag_llm.completion.lite_llm_completion import LiteLLMCompletion

    class GuardedCompletion(LiteLLMCompletion):
        async def completion_async(self, /, **kwargs):
            messages = kwargs.get("messages", [])
            if isinstance(messages, str):
                messages = [{"role": "user", "content": messages}]
            is_extraction = any(
                isinstance(m.get("content"), str) and m["content"].startswith(MARKER)
                for m in messages
            )
            is_community = community_validation and any(
                isinstance(m.get('content'), str) and m['content'].startswith('COMMUNITY_REPORT_HUST_V1')
                for m in messages
            )
            # Stable identifier without logging prompt contents or API keys.
            prompt_id = hashlib.sha256(str(messages).encode("utf-8")).hexdigest()[:16]
            reason = "unknown"
            # Community reports get a third try: with 1719 communities one report still failed both tries on each
            # 2026-11-25 run (empty summary, then empty title). The third goes without reasoning again.
            tries = 3 if is_community else 2
            for attempt in range(tries):
                request_messages = list(messages)
                if attempt:
                    # Different messages also produce a different cache key, so a
                    # cached invalid response cannot defeat the repair attempt.
                    request_messages.append({
                        "role": "user",
                        "content": (
                            f"Lần trước không hợp lệ ({reason}). Hãy trích xuất lại "
                            "từ đoạn nguồn. Chỉ xuất các bản ghi đúng định dạng, "
                            "ngăn bằng ##, kết thúc bằng ## rồi <|COMPLETE|>. "
                            "Mô tả ngắn gọn; không suy luận hoặc giải thích. "
                            "Không bịa thực thể nếu nguồn không có."
                        ) if is_extraction else (
                            f'Báo cáo trước không hợp lệ ({reason}). Chỉ trả JSON gồm title, summary, '
                            'rating (0..10), rating_explanation và findings (1..10 mục, mỗi mục có '
                            'summary và explanation). Mọi chuỗi phải có nội dung thật từ dữ liệu; '
                            'không để rỗng, không bịa. Viết tiếng Việt, giữ phạm vi và nhãn tham khảo.'
                        ) if is_community else (
                            "Phản hồi trước rỗng hoặc chưa hoàn tất. Chỉ trả mô tả "
                            "tổng hợp ngắn bằng tiếng Việt, giữ điều kiện và phạm vi "
                            "áp dụng; không suy luận hoặc giải thích."
                        ),
                    })
                # A community report's retry may reason (settings.yaml turns hidden reasoning off): deepseek-flash
                # without it gave one community an empty summary twice and left the 2026-11-25 build 1 report short.
                retry = {"extra_body": {"thinking": {"type": "enabled"}}} if attempt == 1 and is_community else {}
                try:
                    started = time.monotonic()
                    response = await super().completion_async(
                        **{**kwargs, **retry, "messages": request_messages}
                    )
                except Exception as exc:
                    record_event({"prompt_id": prompt_id, "attempt": attempt + 1,
                                   "status": "request_error", "terminal": True,
                                   "error_type": type(exc).__name__,
                                   "http_status": getattr(exc, "status_code", None)})
                    raise  # Transport retries are already handled by GraphRAG.
                usage = response.usage.model_dump() if getattr(response, "usage", None) else {}
                metadata = {
                    "elapsed_seconds": round(time.monotonic() - started, 3),
                    "finish_reason": response.choices[0].finish_reason,
                    "completion_tokens": usage.get("completion_tokens"),
                    "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                }
                # A format-repair prompt cannot repair a gateway response that
                # spent the entire completion budget on hidden reasoning.
                # Fail closed instead of paying for the same failure twice.
                reasoning_only = (
                    is_extraction
                    and metadata["finish_reason"] == "length"
                    and not (response.content or "").strip()
                    and isinstance(metadata["completion_tokens"], int)
                    and metadata["completion_tokens"] > 0
                    and isinstance(metadata["reasoning_tokens"], int)
                    and metadata["reasoning_tokens"] >= metadata["completion_tokens"]
                )
                if reasoning_only:
                    reason = "reasoning_budget_exhausted"
                    record_event({"prompt_id": prompt_id, "attempt": attempt + 1,
                                  "status": reason, "terminal": True, **metadata})
                    logging.getLogger(__name__).error(
                        "Extraction %s: reasoning_budget_exhausted (%s tokens, no answer). "
                        "Skipping format retry. Verify the gateway model mapping and "
                        "whether thinking=disabled is honored before rerunning.",
                        prompt_id, metadata["completion_tokens"],
                    )
                    raise ExtractionQualityError(reason)
                try:
                    if is_extraction:
                        normalized, repairs = normalize_records(
                            response.content, response.choices[0].finish_reason
                        )
                        counts = validate_records(
                            normalized, response.choices[0].finish_reason, allowed_types
                        )
                        if relation_labels is not None:
                            validate_relation_labels(normalized, relation_labels)
                        # Change the returned object only after every validation passes.
                        response.choices[0].message.content = normalized
                        counts["local_repairs"] = repairs
                    elif is_community:
                        content = trim_community_findings(response.content) if attempt else response.content
                        counts = validate_community_report(content, response.choices[0].finish_reason)
                        if content != response.content:
                            response.choices[0].message.content = content
                            # GraphRAG reads the parsed model, not the text.
                            parsed = getattr(response, "formatted_response", None)
                            if parsed is not None:
                                response.formatted_response = type(parsed).model_validate_json(content)
                            counts["findings_trimmed"] = True
                    else:
                        if response.choices[0].finish_reason != "stop":
                            raise ExtractionQualityError("summary_not_finished")
                        if not response.content.strip():
                            raise ExtractionQualityError("empty_summary")
                        counts = {"kind": "summary"}
                except ExtractionQualityError as exc:
                    reason = str(exc)
                    record_event({"prompt_id": prompt_id, "attempt": attempt + 1,
                                   "status": reason, "terminal": attempt == tries - 1, **metadata})
                    logging.getLogger(__name__).warning(
                        "Extraction %s attempt %d rejected: %s", prompt_id, attempt + 1, reason
                    )
                else:
                    record_event({"prompt_id": prompt_id, "attempt": attempt + 1,
                                   "status": "accepted", **counts, **metadata})
                    return response
            raise ExtractionQualityError(f"extraction_failed_after_repair: {reason}")

    register_completion("litellm", GuardedCompletion, scope="transient")


def audit_output(output_dir) -> dict:
    """Require coverage and valid references; this is not a semantic accuracy score."""
    from pathlib import Path

    import pandas as pd

    root = Path(output_dir)
    names = ("documents", "text_units", "entities", "relationships")
    missing = [name for name in names if not (root / f"{name}.parquet").exists()]
    if missing:
        return {"passed": False, "missing_tables": missing}
    docs, chunks, entities, rels = [pd.read_parquet(root / f"{n}.parquet") for n in names]
    chunk_ids = set(chunks.id)
    entity_ids, rel_ids = set(entities.id), set(rels.id)
    titles = set(entities.title)
    covered = chunks.entity_ids.map(len) > 0
    coverage = chunks[["id", "document_id", "n_tokens"]].copy()
    coverage["entity_count"] = chunks.entity_ids.map(len)
    coverage["relationship_count"] = chunks.relationship_ids.map(len)
    coverage = coverage.merge(docs[["id", "title"]], left_on="document_id", right_on="id",
                              how="left", suffixes=("", "_document"))
    coverage.to_csv(root / "chunk_coverage.csv", index=False, encoding="utf-8-sig")
    stats = {
        "documents": len(docs), "chunks": len(chunks),
        "entities": len(entities), "relationships": len(rels),
        "chunks_without_entities": int((~covered).sum()),
        "documents_without_entities": int((~docs.id.isin(chunks.loc[covered, "document_id"])).sum()),
        "duplicate_entity_titles": int(entities.title.duplicated().sum()),
        "empty_entity_descriptions": int(entities.description.fillna("").str.strip().eq("").sum()) if "description" in entities else 0,
        "empty_relationship_descriptions": int(rels.description.fillna("").str.strip().eq("").sum()) if "description" in rels else 0,
        "invalid_relationship_endpoints": int((~rels.source.isin(titles) | ~rels.target.isin(titles)).sum()),
        "invalid_document_references": int((~chunks.document_id.isin(docs.id)).sum()),
        "invalid_chunk_references": sum(
            sum(any(ref not in chunk_ids for ref in refs) for refs in frame.text_unit_ids)
            for frame in (entities, rels)
        ),
        "invalid_entity_references": sum(any(ref not in entity_ids for ref in refs) for refs in chunks.entity_ids),
        "invalid_relationship_references": sum(any(ref not in rel_ids for ref in refs) for refs in chunks.relationship_ids),
    }
    stats["passed"] = bool(len(docs) and len(chunks) and len(entities)) and not any(
        value for key, value in stats.items()
        if key.endswith("references") or key.startswith(("invalid_", "empty_"))
        or key in {"chunks_without_entities", "documents_without_entities", "duplicate_entity_titles"}
    )
    return stats
