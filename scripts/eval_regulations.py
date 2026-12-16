"""Regulation retrieval eval; model answers are opt-in with --with-model.

Run: python scripts/eval_regulations.py --cases evals/regulations/sample.jsonl
The corpus is read from the configured input directory; no index is written.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import unicodedata
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from openai import OpenAI

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.contracts.regulations import RegulationSearchInput
from app.schemas import RetrievalMode
from app.skill_runtime.student_qa.service import StudentAdvisoryService
from app.core.settings import AppSettings


RETRIEVAL_CODE_HASH_VERSION = "regulations-tools-v2"
RETRIEVAL_CODE_FILES = (
    "app/skill_runtime/student_qa/regulations/__init__.py",
    "app/skill_runtime/student_qa/regulations/retrieval.py",
    "app/skill_runtime/student_qa/regulations/routing.py",
    "app/skill_runtime/student_qa/regulations/search.py",
    "app/skill_runtime/student_qa/regulations/hybrid_retrieval.py",
    "app/skill_runtime/student_qa/regulations/embedding_model.py",
    "app/skill_runtime/student_qa/regulations/embedding_index.py",
)


def _retrieval_code_fingerprint(root: Path) -> str:
    digest = hashlib.sha256()
    digest.update(RETRIEVAL_CODE_HASH_VERSION.encode("utf-8") + b"\0")
    for name in RETRIEVAL_CODE_FILES:
        digest.update(name.encode("utf-8") + b"\0")
        digest.update((root / name).read_bytes())
    return digest.hexdigest()


_EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
_NUMBER = re.compile(r"(?<!\w)\d+(?:[.,]\d+)*(?!\w)")
_LEGAL_REFERENCE = re.compile(
    r"\b(?:Điều|Khoản|Mục|Quyết định|Thông tư|Nghị định)\s+(?:số\s+)?[\w./-]+",
    re.IGNORECASE,
)
_REFUSAL = ("chưa tìm thấy", "không tìm thấy", "không có thông tin", "không đủ thông tin",
            "chưa có thông tin", "không có trong tài liệu", "chưa có trong tài liệu",
            "không thể xác định", "không thể xác nhận", "không rõ trong tài liệu",
            "chưa nêu", "không đủ để suy ra", "ngữ cảnh không nêu",
            "không nêu", "chưa đủ thông tin", "không chứa thông tin",
            "chưa thể đưa ra con số", "không thể nêu con số",
            "chưa thể trả lời", "không thể trả lời")
_STOPWORDS = {"các", "của", "cho", "theo", "trong", "trên", "được", "phải", "với",
              "những", "một", "khi", "thì", "là", "và", "hoặc", "này", "đó", "tại"}


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFD", text.casefold().replace("**", ""))
    text = "".join(char for char in text if unicodedata.category(char) != "Mn").replace("đ", "d")
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)
    return " ".join(text.split())


_RULE_WORD = re.compile(r"[a-z][a-z0-9]*(?:-[a-z][a-z0-9]*)*\+?")
_RULE_STOPWORDS = {_normalize(word) for word in _STOPWORDS}
_DATE_TIME = re.compile(r"(?<!\w)(?:\d{1,2}:\d{2}|\d{1,2}/\d{1,2}/\d{2,4})(?!\w)")
_LIST_NUMBER = re.compile(r"(?m)^\s*(?:[-*]\s*)?\d+[.)]\s+")
_ORDINAL_NUMBER = re.compile(r"\b(?:đợt|học kỳ|bước|mục)\s+\d+\b", re.IGNORECASE)


def _rule_words(text: str) -> set[str]:
    return {word for word in _RULE_WORD.findall(_normalize(text))
            if (len(word) >= 3 or word.endswith("+")) and word not in _RULE_STOPWORDS}


def _rule_numbers(text: str) -> set[str]:
    text = _normalize(_ORDINAL_NUMBER.sub("", _LIST_NUMBER.sub("", text)))
    text = _DATE_TIME.sub("", text)
    return set(_NUMBER.findall(text))


def _rule_check(answer: str, case: dict) -> dict:
    """Conservative lexical screen; a human still judges meaning and correctness."""
    points = case.get("required_points") or [part.strip() for part in
        re.split(r";|\n", case.get("expected_answer", "")) if part.strip()]
    answer_words = _rule_words(answer)
    answer_numbers = _rule_numbers(answer)
    missing_points = []
    for point in points:
        words = _rule_words(point)
        point_numbers = _rule_numbers(point)
        matched = ((len(words & answer_words) + len(point_numbers & answer_numbers))
                   / (len(words) + len(point_numbers))) if words or point_numbers else 0
        emails = _EMAIL.findall(point)
        if "vi du dang" in _normalize(point):
            emails = [email[email.index("@"):] for email in emails]
        if matched < 0.55 or any(email.casefold() not in answer.casefold() for email in emails):
            missing_points.append(point)
    expected_numbers = sorted(_rule_numbers("; ".join(points)))
    missing_numbers = [number for number in expected_numbers if number not in answer_numbers]
    return {"required_points": points, "missing_points": missing_points,
            "expected_numbers": expected_numbers, "missing_numbers": missing_numbers,
            "needs_human_review": bool(missing_points or missing_numbers)}


def _refuses(answer: str) -> bool:
    normalized = _normalize(answer)
    return any(_normalize(phrase) in normalized for phrase in _REFUSAL)


def _asks_for_cohort_and_program(answer: str) -> bool:
    cohort, program = _asked_clarification_fields(answer)
    return cohort and program


def _asked_clarification_fields(answer: str) -> tuple[bool, bool]:
    cohort = program = False
    direct_requests = (
        "vui long cho biet", "xin cho biet", "hay cho biet", "cho minh biet",
        "cho toi biet", "cho em biet", "em cho biet", "ban cho biet",
        "em can cho biet", "ban can cho biet", "minh can biet",
        "em cho minh biet", "ban cho minh biet",
        "em can cung cap", "ban can cung cap", "em hay cung cap",
        "ban hay cung cap", "ban co the cung cap", "em co the cung cap",
        "khoa nao", "chuong trinh nao", "ctdt nao",
    )

    def fields(text: str) -> tuple[bool, bool]:
        normalized = _normalize(text)
        return (bool(re.search(r"\b(?:khoa|k\d{2})\b", normalized)),
                bool(re.search(r"\b(?:chuong trinh|ctdt|nganh)\b", normalized)))

    def listed_fields(block: str) -> str:
        items = []
        for line in block.splitlines():
            item = re.sub(r"^\s*(?:[-*]|\d+[.)])\s*", "", line)
            normalized = _normalize(item)
            if item == line or not re.match(
                r"^(?:khoa|chuong trinh|ctdt|nganh|em hoc\s+khoa)\b", normalized
            ):
                break
            items.append(item)
        return " ".join(items)

    blocks = re.split(r"\n\s*\n", answer)
    for index, block in enumerate(blocks):
        # Quoted examples are not requests addressed to the user.
        unquoted = re.sub(r'[“"][^”"]+[”"]|‘[^’]+’|\'[^\']+\'', '', block)
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", unquoted):
            if "?" in sentence:
                asked_cohort, asked_program = fields(sentence)
                cohort |= asked_cohort
                program |= asked_program
        for line_number, line in enumerate(unquoted.splitlines()):
            normalized = _normalize(line)
            for phrase in direct_requests:
                match = re.search(rf"\b{re.escape(phrase)}\b", normalized)
                if not match or re.search(r"\b(?:khong|chua)\s+(?:can\s+|phai\s+)?$",
                                          normalized[:match.start()]):
                    continue
                request = re.split(r"[.!?](?:\s|$)", normalized[match.start():], maxsplit=1)[0]
                if ":" in request:
                    request += " " + listed_fields("\n".join(unquoted.splitlines()[line_number + 1:]))
                    if index + 1 < len(blocks):
                        request += " " + listed_fields(blocks[index + 1])
                asked_cohort, asked_program = fields(request)
                cohort |= asked_cohort
                program |= asked_program
    return cohort, program


def _reports_insufficient_information(answer: str) -> bool:
    normalized = _normalize(answer)
    return any(phrase in normalized for phrase in (
        "chua du thong tin", "khong du thong tin", "khong the ket luan",
        "chua the ket luan", "chua co co so", "khong co co so", "chua the xac dinh",
    ))


def _outside_evidence(answer: str, context: str) -> list[dict]:
    """Flag unmatched numbers, legal references and word pairs for human review."""
    normalized_context = _normalize(context)
    context_numbers = set(_NUMBER.findall(context))
    stopwords = {_normalize(word) for word in _STOPWORDS}
    flagged = []
    for raw in re.split(r"(?<=[.!?])\s+|\n+", answer):
        sentence = re.sub(r"^\s*[-*]?\s*\d+[.)]\s*", "", raw).strip()
        if not sentence:
            continue
        missing_numbers = sorted(set(_NUMBER.findall(sentence)) - context_numbers)
        missing_legal = [match.group() for match in _LEGAL_REFERENCE.finditer(sentence)
                         if _NUMBER.search(match.group())
                         and _normalize(match.group()) not in normalized_context]
        words = re.findall(r"[^\W_]+", sentence, re.UNICODE)
        missing_phrases = []
        for first, second in zip(words, words[1:]):
            normalized_pair = _normalize(first + " " + second)
            normalized_words = normalized_pair.split()
            if (len(normalized_words) == 2 and all(len(word) >= 3 and word not in stopwords
                                                   for word in normalized_words)
                    and normalized_pair not in normalized_context):
                phrase = first + " " + second
                if phrase not in missing_phrases:
                    missing_phrases.append(phrase)
        if missing_numbers or missing_legal or missing_phrases:
            flagged.append({"sentence": sentence, "numbers_not_in_source": missing_numbers,
                            "legal_refs_not_in_source": missing_legal,
                            "keyword_phrases_not_in_source": missing_phrases[:3]})
    return flagged


def _answer_via_service(service: StudentAdvisoryService, question: str, mode: RetrievalMode,
                        search_result, diagnostics: dict | None = None) -> tuple[object, dict]:
    """Use the production answer path and record provider usage without logging credentials."""
    usage: dict = {}

    class CapturedCompletions:
        def __init__(self, client):
            self.client = client

        def create(self, *args, **kwargs):
            if diagnostics is not None:
                diagnostics["request_parameters"] = {
                    "model": kwargs.get("model"),
                    "temperature": kwargs.get("temperature"),
                    "max_tokens": kwargs.get("max_tokens"),
                    "thinking": (kwargs.get("extra_body") or {}).get("thinking"),
                }
            try:
                response = self.client.chat.completions.create(*args, **kwargs)
            except Exception as error:
                if diagnostics is not None:
                    diagnostics["provider_exception_type"] = type(error).__name__
                raise
            if response.usage:
                usage["input_tokens"] = response.usage.prompt_tokens or 0
                usage["output_tokens"] = response.usage.completion_tokens or 0
            if diagnostics is not None:
                choice = response.choices[0] if response.choices else None
                message = choice.message if choice else None
                details = getattr(response.usage, "completion_tokens_details", None)
                diagnostics.update({
                    "finish_reason": choice.finish_reason if choice else None,
                    "model_content_length": len(message.content or "") if message else None,
                    "reasoning_content_length": len(getattr(message, "reasoning_content", None) or "")
                    if message else None,
                    "reasoning_tokens": getattr(details, "reasoning_tokens", None),
                    "completion_token_details": details.model_dump(exclude_none=True)
                    if hasattr(details, "model_dump") else None,
                })
            return response

    def client_factory(*args, **kwargs):
        if diagnostics is not None:
            diagnostics["client_timeout_seconds"] = kwargs.get("timeout")
            diagnostics["client_max_retries"] = kwargs.get("max_retries")
        client = OpenAI(*args, **kwargs)
        return SimpleNamespace(chat=SimpleNamespace(completions=CapturedCompletions(client)))

    with patch("app.skill_runtime.student_qa.service.OpenAI", client_factory), patch.object(
        service.regulations_tool, "search", return_value=search_result
    ):
        response = service.answer(question, mode)
    return response, usage


def load_cases(path: Path) -> list[dict]:
    cases = []
    seen = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        case = json.loads(line)
        required = {"id", "question", "mode", "acceptable_sources", "expected_sections", "category", "unanswerable"}
        missing = required - case.keys()
        if missing or not (case.get("expected_answer") or case.get("required_points") or case.get("unanswerable")):
            raise ValueError(f"{path}:{line_number}: missing fields {sorted(missing)} or expected answer/points")
        if case["id"] in seen:
            raise ValueError(f"{path}:{line_number}: duplicate id {case['id']}")
        seen.add(case["id"])
        RetrievalMode(case["mode"])
        if not isinstance(case["acceptable_sources"], list) or not isinstance(case["expected_sections"], list):
            raise ValueError(f"{path}:{line_number}: sources and sections must be lists")
        if not isinstance(case["unanswerable"], bool):
            raise ValueError(f"{path}:{line_number}: unanswerable must be a boolean")
        if "expect_clarification" in case and not isinstance(case["expect_clarification"], bool):
            raise ValueError(f"{path}:{line_number}: expect_clarification must be a boolean")
        if "accept_insufficient_information" in case and not isinstance(case["accept_insufficient_information"], bool):
            raise ValueError(f"{path}:{line_number}: accept_insufficient_information must be a boolean")
        cases.append(case)
    if not cases:
        raise ValueError(f"{path}: no evaluation cases")
    return cases


def evaluate_case(service: StudentAdvisoryService, case: dict, *, with_model: bool = False,
                  input_price_per_million: float | None = None,
                  output_price_per_million: float | None = None) -> dict:
    started = time.perf_counter()
    result = service.regulations_tool.search(RegulationSearchInput(
        query=case["question"], mode=RetrievalMode(case["mode"]),
    ))
    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    citations = result.citations
    from scripts.source_refs import reference, recall
    found_sources = {item.source for item in citations}
    expected_sources = case["acceptable_sources"]
    passage_by_id = {item.id: item for item in service.linear.passages}
    source_recall = recall(expected_sources, [reference(passage_by_id[item.id].source,
                                                       passage_by_id[item.id].section,
                                                       passage_by_id[item.id].text)
                                              for item in citations if item.id in passage_by_id])
    found_sections = {item.section.casefold() for item in citations}
    section_hits = [any(section.casefold() in found for found in found_sections)
                    for section in case["expected_sections"]]
    source_hit = bool(source_recall) if source_recall is not None else None
    section_hit = any(section_hits) if section_hits else None
    passage_ids = set(passage_by_id)
    expected_clarification = case.get("expect_clarification")
    # This read-only tool has no clarification output yet. Keep this metric
    # separate from retrieval recall until the behavior is implemented.
    requested_clarification = bool(getattr(result, "clarification_question", None))
    row = {
        "id": case["id"],
        "category": case["category"],
        "selected_mode": result.retrieval.selected_mode.value,
        "graph_used": getattr(result.retrieval, "graph", None),
        "graph_message": getattr(result.retrieval, "graph_message", None),
        "source_recall_at_k": round(source_recall, 4) if source_recall is not None else None,
        "section_recall_at_k": round(sum(section_hits) / len(section_hits), 4)
        if section_hits else None,
        "source_hit_at_k": source_hit,
        "section_hit_at_k": section_hit,
        "citation_ids_in_corpus": all(item.id in passage_ids for item in citations),
        "unanswerable_without_evidence": not citations and not result.context if case["unanswerable"] else None,
        "citation_count": len(citations),
        "sources": sorted(found_sources),
        "latency_ms": elapsed_ms,
        "tool_calls": 1,
        "model_calls": 0,
        "model_tokens": 0,
        "model_cost_usd": 0,
        "answer_accuracy": None,
        "clarification_expected": expected_clarification,
        "clarification_requested": requested_clarification if expected_clarification is not None else None,
        "clarification_correct": requested_clarification == expected_clarification
        if expected_clarification is not None else None,
    }
    if with_model:
        diagnostics: dict = {}
        model_started = time.perf_counter()
        response, usage = _answer_via_service(service, case["question"], RetrievalMode(case["mode"]),
                                              result, diagnostics=diagnostics)
        model_elapsed_ms = round((time.perf_counter() - model_started) * 1000, 2)
        model_success = response.generated_by == "deepseek"
        answer = response.answer
        tokens = usage.get("input_tokens", 0) + usage.get("output_tokens", 0)
        cost = None
        if usage and input_price_per_million is not None and output_price_per_million is not None:
            cost = round((usage["input_tokens"] * input_price_per_million
                          + usage["output_tokens"] * output_price_per_million) / 1_000_000, 6)
        row.update({
            "answer": answer,
            "generated_by": response.generated_by,
            "model_success": model_success,
            "model_calls": 1,
            "model_input_tokens": usage.get("input_tokens"),
            "model_output_tokens": usage.get("output_tokens"),
            "model_tokens": tokens if usage else None,
            "model_cost_usd": cost,
            "model_elapsed_ms": model_elapsed_ms,
            "model_diagnostics": diagnostics,
            "model_response_empty": diagnostics.get("model_content_length") == 0,
            "outside_evidence": _outside_evidence(answer, result.context)
            if model_success else [],
            "refused_unanswerable": _refuses(answer) if case["unanswerable"] and model_success else None,
        })
        if case["unanswerable"]:
            row["needs_human_review"] = not model_success or not row["refused_unanswerable"]
        elif model_success:
            row.update(_rule_check(answer, case))
        else:
            row["needs_human_review"] = True
        if expected_clarification is not None:
            if model_success:
                asked_cohort, asked_program = _asked_clarification_fields(answer)
                row["clarification_requested"] = asked_cohort or asked_program
                row["clarification_complete"] = asked_cohort and asked_program
                row["insufficient_information_reported"] = _reports_insufficient_information(answer)
                row["clarification_correct"] = (
                    (row["clarification_complete"] or
                     case.get("accept_insufficient_information", False)
                     and row["insufficient_information_reported"])
                    if expected_clarification else not row["clarification_requested"]
                )
            else:
                row["clarification_requested"] = None
                row["clarification_correct"] = None
            row["needs_human_review"] |= not row["clarification_correct"]
    return row


def evaluate(cases_path: Path, config: AppSettings, *, with_model: bool = False,
             case_ids: set[str] | None = None, input_price_per_million: float | None = None,
             output_price_per_million: float | None = None) -> dict:
    cases = load_cases(cases_path)
    if case_ids is not None:
        missing_ids = case_ids - {case["id"] for case in cases}
        if missing_ids:
            raise ValueError(f"unknown case IDs: {sorted(missing_ids)}")
        cases = [case for case in cases if case["id"] in case_ids]
    if with_model and not config.deepseek_api_key:
        raise ValueError("--with-model requires DEEPSEEK_API_KEY")
    service = StudentAdvisoryService(config)
    rows = []
    for number, case in enumerate(cases, 1):
        row = evaluate_case(service, case, with_model=with_model,
                            input_price_per_million=input_price_per_million,
                            output_price_per_million=output_price_per_million)
        rows.append(row)
        if with_model:
            print(f"eval {number}/{len(cases)} id={case['id']} "
                  f"generated_by={row['generated_by']}", file=sys.stderr, flush=True)
    source_scores = [row["source_recall_at_k"] for row in rows if row["source_recall_at_k"] is not None]
    section_scores = [row["section_recall_at_k"] for row in rows if row["section_recall_at_k"] is not None]
    source_hits = [row["source_hit_at_k"] for row in rows if row["source_hit_at_k"] is not None]
    section_hits = [row["section_hit_at_k"] for row in rows if row["section_hit_at_k"] is not None]
    clarification_rows = [row for row in rows if row["clarification_expected"] is not None]
    scored_clarifications = [row for row in clarification_rows if row["clarification_correct"] is not None]
    positive_clarifications = [row for row in scored_clarifications if row["clarification_expected"]]
    negative_clarifications = [row for row in scored_clarifications if not row["clarification_expected"]]
    unanswerable_rows = [row for row in rows if row.get("refused_unanswerable") is not None]
    category_rows = defaultdict(list)
    for row in rows:
        category_rows[row["category"]].append(row)
    return {
        "schema_version": 1,
        "evaluation": "retrieval_and_model" if with_model else "retrieval_only",
        "backend": "local_bm25",
        "graph_enabled": config.graph_enabled,
        "top_k": config.linear_top_k,
        "cases_sha256": hashlib.sha256(cases_path.read_bytes()).hexdigest(),
        "retrieval_code_hash_version": RETRIEVAL_CODE_HASH_VERSION,
        "retrieval_code_files": list(RETRIEVAL_CODE_FILES),
        "retrieval_code_sha256": _retrieval_code_fingerprint(config.root),
        "answer_code_sha256": hashlib.sha256((config.root / "app/skill_runtime/student_qa/service.py").read_bytes()).hexdigest()
        if with_model else None,
        "eval_code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "case_count": len(rows),
        "mean_source_recall_at_k": round(sum(source_scores) / len(source_scores), 4) if source_scores else None,
        "mean_section_recall_at_k": round(sum(section_scores) / len(section_scores), 4) if section_scores else None,
        "source_hit_at_k": round(sum(source_hits) / len(source_hits), 4) if source_hits else None,
        "section_hit_at_k": round(sum(section_hits) / len(section_hits), 4) if section_hits else None,
        "hit_definition": "1 if at least one acceptable source/expected section appears in top k; mean excludes empty labels",
        "recall_definition": "fraction of listed acceptable sources/expected sections appearing in top k; mean excludes empty labels",
        "by_category": {category: {
            "count": len(group),
            "source_hit_at_k": round(sum(row["source_hit_at_k"] for row in group
                                         if row["source_hit_at_k"] is not None)
                                     / sum(row["source_hit_at_k"] is not None for row in group), 4)
            if any(row["source_hit_at_k"] is not None for row in group) else None,
            "section_hit_at_k": round(sum(row["section_hit_at_k"] for row in group
                                          if row["section_hit_at_k"] is not None)
                                      / sum(row["section_hit_at_k"] is not None for row in group), 4)
            if any(row["section_hit_at_k"] is not None for row in group) else None,
            "rule_pass_rate": round(sum(not row["needs_human_review"] for row in group) / len(group), 4)
            if with_model else None,
        } for category, group in sorted(category_rows.items())},
        "citation_provenance_rate": round(sum(row["citation_ids_in_corpus"] for row in rows) / len(rows), 4),
        "total_tool_calls": sum(row["tool_calls"] for row in rows),
        "total_model_calls": sum(row["model_calls"] for row in rows),
        "total_model_elapsed_ms": round(sum(row.get("model_elapsed_ms", 0) for row in rows), 2),
        "model_success_count": sum(row.get("model_success", False) for row in rows),
        "model_usage_count": sum(row.get("model_tokens") is not None for row in rows),
        "total_model_input_tokens": sum(row.get("model_input_tokens") or 0 for row in rows)
        if not with_model or all(row.get("model_input_tokens") is not None for row in rows) else None,
        "total_model_output_tokens": sum(row.get("model_output_tokens") or 0 for row in rows)
        if not with_model or all(row.get("model_output_tokens") is not None for row in rows) else None,
        "total_model_tokens": sum(row["model_tokens"] or 0 for row in rows)
        if not with_model or all(row["model_tokens"] is not None for row in rows) else None,
        "total_model_cost_usd": round(sum(row["model_cost_usd"] for row in rows), 6)
        if all(row["model_cost_usd"] is not None for row in rows) else None,
        "answer_accuracy": None,
        "clarification_cases": len(clarification_rows),
        "clarification_correct": sum(row["clarification_correct"] for row in scored_clarifications),
        "clarification_rate": round(sum(row["clarification_correct"] for row in scored_clarifications)
                                    / len(scored_clarifications), 4) if scored_clarifications else None,
        "clarification_positive_rate": round(sum(row["clarification_correct"] for row in positive_clarifications)
                                             / len(positive_clarifications), 4) if positive_clarifications else None,
        "unnecessary_clarification_rate": round(sum(row["clarification_requested"] for row in negative_clarifications)
                                                / len(negative_clarifications), 4) if negative_clarifications else None,
        "unanswerable_refusal_rate": round(sum(row["refused_unanswerable"] for row in unanswerable_rows)
                                           / len(unanswerable_rows), 4) if unanswerable_rows else None,
        "empty_model_response_count": sum(row.get("model_response_empty", False) for row in rows),
        "fallback_count": sum(row.get("generated_by") == "grounded-fallback" for row in rows)
        if with_model else 0,
        "outside_evidence_definition": "rough lexical flags: answer sentence contains number, legal reference or adjacent content words absent from retrieved context; not a factual verdict",
        "review_case_ids": [row["id"] for row in rows if row.get("needs_human_review")],
        "typical_errors": [{"id": row["id"], "category": row["category"], "answer": row["answer"],
                            "missing_points": row.get("missing_points", []),
                            "missing_numbers": row.get("missing_numbers", [])}
                           for row in rows if row.get("needs_human_review")][:10],
        "cases": rows,
    }


def rescore_saved_report(report_path: Path, cases_path: Path) -> dict:
    """Recheck saved answers without retrieval or model calls."""
    report = json.loads(report_path.read_text(encoding="utf-8"))
    cases = {case["id"]: case for case in load_cases(cases_path)}
    rows = report["cases"]
    for row in rows:
        case = cases[row["id"]]
        if not row.get("model_success") or case["unanswerable"]:
            continue
        row.update(_rule_check(row["answer"], case))
        if row.get("clarification_correct") is False:
            row["needs_human_review"] = True
    for category, summary in report["by_category"].items():
        group = [row for row in rows if row["category"] == category]
        summary["rule_pass_rate"] = round(sum(not row["needs_human_review"] for row in group) / len(group), 4)
    report["review_case_ids"] = [row["id"] for row in rows if row.get("needs_human_review")]
    report["typical_errors"] = [
        {"id": row["id"], "category": row["category"], "answer": row["answer"],
         "missing_points": row.get("missing_points", []), "missing_numbers": row.get("missing_numbers", [])}
        for row in rows if row.get("needs_human_review")
    ][:10]
    report["rescore_eval_code_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    report["rescore_cases_sha256"] = hashlib.sha256(cases_path.read_bytes()).hexdigest()
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=Path("evals/regulations/sample.jsonl"))
    parser.add_argument("--output", type=Path, help="optional JSON report path")
    parser.add_argument("--rescore-report", type=Path, help="recheck saved answers without model calls")
    parser.add_argument("--with-model", action="store_true", help="opt in to external answer generation")
    parser.add_argument("--ids", help="comma-separated case IDs for a trial run")
    parser.add_argument("--graph", action="store_true",
                        help="enable GraphRAG over output/ as the app's auto mode does (graphrag query calls are paid)")
    parser.add_argument("--input-price-per-million", type=float, help="USD per million input tokens")
    parser.add_argument("--output-price-per-million", type=float, help="USD per million output tokens")
    args = parser.parse_args()
    if args.rescore_report:
        if args.with_model or args.ids or not args.output or args.output.resolve() == args.rescore_report.resolve():
            parser.error("--rescore-report requires a different --output and cannot use --with-model or --ids")
        report = rescore_saved_report(args.rescore_report, args.cases)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"case_count": report["case_count"], "review_case_ids": report["review_case_ids"]},
                         ensure_ascii=False))
        return
    if args.with_model and not args.output:
        parser.error("--with-model requires --output (save full answers without logging them)")
    if args.with_model and args.output.resolve().parent != Path("evals/regulations").resolve():
        parser.error("model output must be inside evals/regulations/")
    for price in (args.input_price_per_million, args.output_price_per_million):
        if price is not None and price < 0:
            parser.error("token prices must be nonnegative")
    if args.graph and not args.with_model:
        parser.error("--graph calls graphrag query (paid); it requires --with-model")
    config = AppSettings(graph_enabled=args.graph)
    case_ids = set(args.ids.split(",")) if args.ids else None
    report = evaluate(args.cases, config, with_model=args.with_model, case_ids=case_ids,
                      input_price_per_million=args.input_price_per_million,
                      output_price_per_million=args.output_price_per_million)
    encoded = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(encoded, encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items()
                      if key not in {"cases", "typical_errors"}}, ensure_ascii=False, indent=2)
          if args.with_model else encoded, end="\n" if args.with_model else "")


if __name__ == "__main__":
    main()
