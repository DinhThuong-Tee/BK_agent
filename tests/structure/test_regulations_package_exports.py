"""Keep the regulation tool's package import compatible with its direct module."""

from app.skill_runtime.student_qa.regulations import RegulationsSearchTool as PackageRegulationsSearchTool
from app.skill_runtime.student_qa.regulations.search import RegulationsSearchTool as SearchRegulationsSearchTool


def test_regulations_search_tool_package_and_module_identity():
    assert PackageRegulationsSearchTool is SearchRegulationsSearchTool


def test_legacy_routing_exports_preserve_identity():
    from app.skill_runtime.student_qa.regulations import routing
    from app.skill_runtime.student_qa.regulations import routing as moved

    assert routing.QuestionRouter is moved.QuestionRouter
    assert routing.RetrievalPlan is moved.RetrievalPlan


def test_legacy_retrieval_exports_preserve_identity():
    from app.skill_runtime.student_qa.regulations import retrieval
    from app.skill_runtime.student_qa.regulations import retrieval as moved

    for name in ("Passage", "RetrievedPassage", "LinearGraphRetriever", "HEADING", "_terms", "_entities"):
        assert getattr(retrieval, name) is getattr(moved, name)


def test_legacy_embedding_model_exports_and_absolute_path():
    from pathlib import Path
    from app.skill_runtime.student_qa.regulations import embedding_model
    from app.skill_runtime.student_qa.regulations import embedding_model as moved

    old_root = Path(__file__).resolve().parents[2]
    old_path = (old_root / ".cache" / "embeddings" / "models" / "multilingual-e5-small"
                / "614241f622f53c4eeff9890bdc4f31cfecc418b3" / "onnx")
    assert str(moved.DEFAULT_MODEL_DIR.resolve()) == str(old_path.resolve())
    assert embedding_model.DEFAULT_MODEL_DIR is moved.DEFAULT_MODEL_DIR
    assert embedding_model.LocalE5Embedding is moved.LocalE5Embedding


def test_legacy_embedding_index_exports_and_absolute_path():
    from pathlib import Path
    from app.skill_runtime.student_qa.regulations import embedding_index
    from app.skill_runtime.student_qa.regulations import embedding_index as moved

    old_path = Path(__file__).resolve().parents[2] / ".cache" / "embeddings" / "regulations.npz"
    assert str(moved.DEFAULT_INDEX_PATH.resolve()) == str(old_path.resolve())
    assert embedding_index.DEFAULT_INDEX_PATH is moved.DEFAULT_INDEX_PATH
    assert embedding_index.build_index is moved.build_index
    assert embedding_index.load_index is moved.load_index


def test_legacy_hybrid_retriever_export_preserves_identity():
    from app.skill_runtime.student_qa.regulations import hybrid_retrieval
    from app.skill_runtime.student_qa.regulations import hybrid_retrieval as moved

    assert hybrid_retrieval.HybridRegulationRetriever is moved.HybridRegulationRetriever
