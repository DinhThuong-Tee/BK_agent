from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from app.core.paths import CORPUS, HOME, PACKAGED, PROGRAM

if not PACKAGED:  # the packaged app has no .env: its user chooses everything in the app
    load_dotenv(PROGRAM / ".env")

# How much text one place keeps, in characters (one constant per kind, not a number at each call site):
# a message or answer kept in a turn's history or handed to a model/router, a script's output shown in the chat;
TURN_TEXT_LIMIT = 3000
# the text read from an attached file or an image (OCR) that goes into a question.
DOCUMENT_TEXT_LIMIT = 30000


@dataclass(frozen=True, slots=True)
class AppSettings:
    root: Path = PROGRAM
    input_dir: Path = CORPUS / "input"
    output_dir: Path = PROGRAM / "output"
    deepseek_model: str = os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash")
    deepseek_base_url: str = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    linear_top_k: int = int(os.getenv("LINEARRAG_TOP_K", "6"))
    # BM25 + local E5 vectors fused by RRF (variant A3: the same six passages for context and citations).
    # Always on: there is deliberately no environment switch. The index rebuilds itself when input/
    # changes; only offline comparison scripts construct AppSettings with these overridden.
    embedding_hybrid_enabled: bool = True
    regulations_context_variant: str = "a3"
    embedding_rrf_k: int = int(os.getenv("REGULATIONS_EMBEDDING_RRF_K", "60"))
    embedding_index_path: Path = CORPUS / ".cache" / "embeddings" / "regulations.npz"
    embedding_model_dir: Path = (HOME / ".cache" / "embeddings" / "models" /
                                 "multilingual-e5-small" / "614241f622f53c4eeff9890bdc4f31cfecc418b3" / "onnx")
    # The packaged app comes without GraphRAG (docs/packaging_plan.md P5).
    graph_enabled: bool = os.getenv("GRAPHRAG_ENABLED", "false" if PACKAGED else "true").lower() == "true"
    graph_global_enabled: bool = os.getenv("GRAPHRAG_GLOBAL_ENABLED", "true").lower() == "true"
    # Leiden level global search reads: 0 has the fewest, broadest community reports (cheapest).
    graph_global_level: int = int(os.getenv("GRAPHRAG_GLOBAL_LEVEL") or "0")
    # The main path's limits per turn (plan 5d); the calendar loop without the flag keeps 6 steps / 90 s.
    agent_max_steps: int = max(1, min(20, int(os.getenv("AGENT_MAX_STEPS", "8"))))
    agent_max_seconds: int = max(30, min(600, int(os.getenv("AGENT_MAX_SECONDS", "120"))))
    # Tokens one main-path turn's decisions may use (plan D5): a decision sends 18,000-20,000 (2026-12-24;
    # 98,293 after five), so 100,000 stopped a run before its 8 steps; 180,000 leaves them room.
    agent_max_tokens: int = max(10_000, min(1_000_000, int(os.getenv("AGENT_MAX_TOKENS", "180000"))))
    # How long an ``ask_user`` question card waits for the student (app/core/agent/questions.py): a card answered
    # later is refused, and a message typed after that tells the run the question timed out.
    ask_user_timeout_minutes: int = max(1, min(7 * 24 * 60, int(os.getenv("ASK_USER_TIMEOUT_MINUTES", "60"))))
    # The reads of the conversation's earlier questions kept for its next ones (app/core/agent/read_cache.py; owner,
    # 2026-12-15): those of the last READ_CACHE_TURNS questions, at most READ_CACHE_MINUTES old; 0 minutes = off.
    read_cache_minutes: int = max(0, min(24 * 60, int(os.getenv("READ_CACHE_MINUTES", "60"))))
    read_cache_turns: int = max(1, min(20, int(os.getenv("READ_CACHE_TURNS", "5"))))
    # After a turn, the memory compacts a long conversation and every few turns reviews what to remember, each in a
    # background thread with one model call (docs/memory.md). Tests turn it off and run it themselves.
    memory_background: bool = os.getenv("MEMORY_BACKGROUND", "true").lower() == "true"
    # Dreaming (app/core/memory/dreaming.py, docs/memory.md §5): once a day, when the app has had no chat for
    # DREAM_IDLE_MINUTES, one background pass consolidates MEMORY.md from the day's conversations. Needs
    # MEMORY_BACKGROUND too, so tests never dream on their own.
    memory_dreaming: bool = os.getenv("MEMORY_DREAMING", "true").lower() == "true"
    dream_idle_minutes: int = max(1, min(24 * 60, int(os.getenv("DREAM_IDLE_MINUTES", "30"))))
    # Rule checks on what goes into and comes out of a turn (app/core/guardrails.py, docs/guardrails.md).
    guardrails: bool = os.getenv("GUARDRAILS", "true").lower() == "true"
    # The script sandbox runs the Python with zlib when it was built (scripts/build_sandbox_python.py); false: the original one.
    skill_sandbox_zlib: bool = os.getenv("SKILL_SANDBOX_ZLIB", "true").lower() == "true"
    # Route images in data/wayfinding/out (app/skill_runtime/wayfinding/image_cleanup.py): an image not opened for N
    # days is deleted, and the oldest go while the folder is over M MB; one a message of the last 24 hours uses stays.
    wayfinding_image_max_days: int = max(1, min(3650, int(os.getenv("WAYFINDING_IMAGE_MAX_DAYS", "30"))))
    wayfinding_image_max_mb: int = max(10, min(100_000, int(os.getenv("WAYFINDING_IMAGE_MAX_MB", "100"))))
    # The agent may look for an MCP server in the public registry when no tool can do the work, and connect to one after
    # the student's word (app/core/agent/mcp_discovery.py, docs/mcp_servers.md). Off by default: a search keyword leaves
    # the computer, and the two tools change the measured prompt.
    mcp_discovery: bool = os.getenv("MCP_DISCOVERY", "false").lower() == "true"
    # Sending student emails through the student's own Gmail account (two steps, student confirms).
    # Off by default; also needs a provider client file and a connected account (see docs/student_mail.md).
    student_mail_send_enabled: bool = os.getenv("STUDENT_MAIL_SEND_ENABLED", "false").lower() == "true"
    # Extra recipient domains besides the addresses in the procedures table, e.g. "hust.edu.vn". Exact domain
    # match only (no subdomains). Empty by default: only addresses listed in the table can receive mail.

    @property
    def deepseek_api_key(self) -> str | None:
        return os.getenv("DEEPSEEK_API_KEY")

    @property
    def intent_model(self) -> str:
        return os.getenv('INTENT_MODEL') or self.deepseek_model

    @property
    def intent_base_url(self) -> str:
        return os.getenv('INTENT_BASE_URL') or self.deepseek_base_url

    @property
    def intent_api_key(self) -> str | None:
        explicit = os.getenv('INTENT_API_KEY')
        if explicit:
            return explicit
        if self.intent_base_url.rstrip('/') != self.deepseek_base_url.rstrip('/'):
            return None  # Never send the previous provider's key to a new endpoint.
        return self.deepseek_api_key

    @property
    def intent_fallback_models(self) -> list[str]:
        return list(dict.fromkeys(model.strip() for model in os.getenv('INTENT_FALLBACK_MODELS', '').split(',') if model.strip()))[:2]

    @property
    def intent_timeout_seconds(self) -> float:
        try:
            return max(3, min(45, float(os.getenv('INTENT_TIMEOUT_SECONDS', '20'))))
        except ValueError:
            return 20

    @property
    def intent_local_fast_path(self) -> bool:
        return os.getenv('INTENT_LOCAL_FAST_PATH', 'false').lower() == 'true'

    @property
    def advisory_model(self) -> str:
        return os.getenv('ADVISORY_MODEL') or self.deepseek_model

    @property
    def advisory_fallback_models(self) -> list[str]:
        # Tried in order when the advisory model errors or answers empty (one reseller can lose
        # its channels, as key.tongkhoapi.com did on 15/11/2026).
        models = (m.strip() for m in os.getenv('ADVISORY_FALLBACK_MODELS', '').split(','))
        return [m for m in dict.fromkeys(models) if m and m != self.advisory_model][:2]

    @property
    def advisory_timeout_seconds(self) -> float:
        # Writing a grounded answer takes longer than classifying an intent; keep its own budget.
        try:
            return max(10, min(180, float(os.getenv('ADVISORY_TIMEOUT_SECONDS', '60'))))
        except ValueError:
            return 60

    @property
    def advisory_max_tokens(self) -> int:
        # The proxy ignores thinking=disabled; at 1600 the model can spend the whole budget
        # on reasoning and return no answer. The holdout run used 4000 with no empty replies.
        try:
            return max(1600, min(8000, int(os.getenv('ADVISORY_MAX_TOKENS', '4000'))))
        except ValueError:
            return 4000

    @property
    def intent_disable_thinking(self) -> bool:
        return os.getenv('INTENT_DISABLE_THINKING', 'true').lower() == 'true'

    @property
    def langfuse_enabled(self) -> bool:
        return os.getenv('LANGFUSE_ENABLED', 'false').lower() == 'true'


def is_deepseek(model: str) -> bool:
    """DeepSeek models take thinking=disabled; resellers prefix ids ("rouyea98/deepseek-flash")."""
    return model.rsplit("/", 1)[-1].lower().startswith("deepseek")


settings = AppSettings()
