"""The pure parts of scripts/benchmark_embeddings.py: windows, fusion, the choice of alpha."""
import numpy as np

from scripts import benchmark_embeddings as bench


def test_a_short_section_has_one_window():
    assert bench.token_windows([0, 9, 5, 2], 4, 2) == [[0, 9, 5, 2]]


def test_a_long_section_gets_its_start_and_its_end():
    ids = [0, 9, *range(10, 20), 2]  # <s>, prefix, ten words, </s>
    first, last = bench.token_windows(ids, 6, 2)
    assert first == [0, 9, 10, 11, 12, 2]
    assert last == [0, 9, 17, 18, 19, 2]


def test_best_window_keeps_the_higher_similarity():
    matrix = bench.BestWindow(np.array([[1.0, 0.0], [0.0, 1.0]]), np.array([[0.0, 1.0], [0.0, 1.0]]))
    assert (matrix @ np.array([0.2, 0.8])).tolist() == [0.8, 0.8]
    assert matrix.shape == (2, 2)


def test_rrf_keeps_the_first_lexical_passage():
    lexical = [("a", 9.0)]
    assert bench.fuse_rrf(lexical, ["b", "c"], 2) == ["a", "b"]
    assert bench.keep_first(["b", "c"], "a", 2) == ["a", "b"]


def test_linear_fusion_follows_alpha():
    lexical = [("a", 10.0), ("b", 5.0)]
    similarity = {"a": 0.70, "b": 0.80, "c": 0.90}
    assert bench.fuse_linear(lexical, ["c", "b"], similarity, 0.0, 3)[:2] == ["a", "b"]
    assert bench.fuse_linear(lexical, ["c", "b"], similarity, 1.0, 3) == ["c", "b", "a"]


def test_linear_fusion_ranks_an_excluded_passage_last():
    found = bench.fuse_linear([("a", 1.0)], ["b", "x"], {"a": 0.5, "b": 0.9, "x": -np.inf}, 0.9, 3)
    assert found[-1] == "x"


def test_alpha_is_chosen_on_the_tuning_sets_only():
    def row(name, good):
        return {"set": name, "scores": {f"m/linear@{alpha}": {"hit@k": float(alpha == good), "mrr@k": 0.0}
                                        for alpha in bench.ALPHAS}}
    assert bench.choose_alpha([row("real", 0.3), row("holdout", 0.8), row("vague_holdout", 0.8)], "m") == 0.3


def test_mrr_gain_is_paired():
    rows = [{"scores": {"a": {"mrr@k": value}, "b": {"mrr@k": value + 0.1}}} for value in (0.0, 0.5, 0.9)]
    found = bench.mrr_gain(rows, "a", "b", resamples=50, seed=1)
    assert round(found["gain"], 6) == 0.1 and all(round(edge, 6) == 0.1 for edge in found["ci95"])
