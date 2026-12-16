"""Appendix tables of rules for past cohorts only ("khóa cũ") rank below the current rules unless the question names their cohort
(notes/can-quyet-dinh.md item 13, option b: the K65 appendices of QĐ 119/2021 back in the index)."""
from pathlib import Path

from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever, covered_cohorts, misses_old_cohort

HEADER = "# HUST — Ngoại ngữ\n\n## {title}\n\n> Văn bản: {doc}; {validity}.\n> Áp dụng: đại học; khóa: {cohorts}; chương trình: CTĐT chuẩn.\n> Nguồn: {sid}.\n\n"
BODY = "Yêu cầu chuẩn tiếng Anh theo số tín chỉ tích lũy và chuẩn đầu ra: khi xét tốt nghiệp đạt {level}. " * 6


def write(folder: Path, name: str, title: str, cohorts: str, validity: str, level: str):
    text = HEADER.format(title=title, doc="Quy định ngoại ngữ", validity=validity, cohorts=cohorts, sid=name) + BODY.format(level=level)
    (folder / f"kb_09_ngoai_ngu__{name}_01.md").write_text(text, encoding="utf-8")


def test_scope_cohorts_ignore_the_note_in_brackets():
    assert covered_cohorts("> Áp dụng: đại học; khóa: K65–K67 (từ K68 áp dụng quy định 2024); chương trình: x.") == {"k65", "k66", "k67"}
    assert covered_cohorts("> Áp dụng: đại học; khóa: K70, K71; chương trình: x.") == {"k70", "k71"}
    assert misses_old_cohort(frozenset({"k65", "k66", "k67"}), "Chuẩn đầu ra tiếng Anh là bao nhiêu?")
    assert not misses_old_cohort(frozenset({"k65", "k66", "k67"}), "Chuẩn đầu ra tiếng Anh K67 là bao nhiêu?")
    assert not misses_old_cohort(None, "Chuẩn đầu ra tiếng Anh là bao nhiêu?")


def test_old_cohort_rules_rank_second_unless_their_cohort_is_asked(tmp_path):
    # Both match the words alike and the old one is listed first, so only the weight puts it second.
    write(tmp_path, "a-old-k65", "Phụ lục 3 Bảng 3.2 chuẩn đầu ra tiếng Anh", "K65–K67 (từ K68 áp dụng quy định 2024)", "khóa cũ", "Bậc 3")
    write(tmp_path, "b-new-k68", "Phụ lục 3 Bảng 3.2 chuẩn đầu ra tiếng Anh", "K68–K69", "hiện hành", "Bậc 3.1")
    retriever = LinearGraphRetriever(tmp_path)
    general = [hit.passage.source for hit in retriever.search("Chuẩn đầu ra tiếng Anh chương trình chuẩn là bao nhiêu?", 2)]
    assert general[0].startswith("kb_09_ngoai_ngu__b-new-k68")
    asked = [hit.passage.source for hit in retriever.search("Chuẩn đầu ra tiếng Anh chương trình chuẩn K67 là bao nhiêu?", 2)]
    assert asked[0].startswith("kb_09_ngoai_ngu__a-old-k65")


def test_articles_of_past_cohort_rules_stay_in_the_results(tmp_path):
    # QĐ 5743/2022 (K65–K67) is still the answer on APTIS certificates: only appendix tables are left out.
    write(tmp_path, "a-old-k65", "APTIS chứng chỉ tiếng Anh", "K65–K67 (bổ sung)", "khóa cũ", "APTIS")
    retriever = LinearGraphRetriever(tmp_path)
    found = [hit.passage.source for hit in retriever.search("Trường có nhận chứng chỉ APTIS không?", 2)]
    assert found and found[0].startswith("kb_09_ngoai_ngu__a-old-k65")


# --- «Cá nhân hóa»: the student's own cohort and level steer a chat turn's search (app/core/persona/personalization.py) ------
from contextlib import contextmanager  # noqa: E402

from app.core.persona.personalization import SearchProfile, search_profile  # noqa: E402
from app.skill_runtime.student_qa.regulations.retrieval import scope_cohort_ranges  # noqa: E402


@contextmanager
def profile(cohort=None, level="dai_hoc"):
    token = search_profile.set(SearchProfile(cohort, level))
    try:
        yield
    finally:
        search_profile.reset(token)


def test_scope_cohort_ranges_read_every_form_the_corpus_uses():
    line = "> Áp dụng: đại học; khóa: {}; chương trình: x."
    assert scope_cohort_ranges(line.format("K65–K67 (từ K68 áp dụng quy định 2024)")) == ((65, 67),)
    assert scope_cohort_ranges(line.format("K71 trở đi")) == ((71, 99),)
    assert scope_cohort_ranges(line.format("từ K62 (mục 1)")) == ((62, 99),)
    assert scope_cohort_ranges(line.format("K70 trở về trước")) == ((0, 70),)
    assert set(scope_cohort_ranges(line.format("K71, K70, K69 và K68 trở về trước"))) == {(0, 68), (69, 69), (70, 70), (71, 71)}
    assert scope_cohort_ranges(line.format("tất cả các khóa đang học")) == ()


def test_the_students_own_cohort_ranks_its_rules_first(tmp_path):
    write(tmp_path, "a-k68", "Chuẩn đầu ra tiếng Anh", "K68–K69 (K70, K71 có quy định riêng)", "hiện hành", "Bậc 3.1")
    write(tmp_path, "b-k71", "Chuẩn đầu ra tiếng Anh", "K71 trở đi", "hiện hành", "Bậc 3.2")
    retriever = LinearGraphRetriever(tmp_path)
    question = "Chuẩn đầu ra tiếng Anh là bao nhiêu?"
    first = lambda: retriever.search(question, 2)[0].passage.source  # noqa: E731
    before = first()
    with profile(68):
        assert first().startswith("kb_09_ngoai_ngu__a-k68")
    with profile(71):
        assert first().startswith("kb_09_ngoai_ngu__b-k71")
        # A cohort named in the question wins over the profile.
        assert retriever.search("Chuẩn đầu ra tiếng Anh K68 là bao nhiêu?", 2)[0].passage.source.startswith("kb_09_ngoai_ngu__a-k68")
    assert first() == before                                          # the profile does not outlive its turn


def test_a_past_cohort_student_keeps_their_cohorts_tables(tmp_path):
    write(tmp_path, "a-old-k65", "Phụ lục 3 Bảng 3.2 chuẩn đầu ra tiếng Anh", "K65–K67 (từ K68 áp dụng quy định 2024)", "khóa cũ", "Bậc 3")
    write(tmp_path, "b-new-k68", "Phụ lục 3 Bảng 3.2 chuẩn đầu ra tiếng Anh", "K68–K69", "hiện hành", "Bậc 3.1")
    retriever = LinearGraphRetriever(tmp_path)
    question = "Chuẩn đầu ra tiếng Anh chương trình chuẩn là bao nhiêu?"
    assert [hit.passage.source[:24] for hit in retriever.search(question, 2)] == ["kb_09_ngoai_ngu__b-new-k"]
    with profile(66):
        assert retriever.search(question, 2)[0].passage.source.startswith("kb_09_ngoai_ngu__a-old-k65")


def test_a_postgraduate_student_gets_the_postgraduate_rules_at_full_weight(tmp_path):
    body = "Học viên được bảo lưu kết quả học tập và nghỉ học tạm thời theo quy định. " * 6
    (tmp_path / "kb_05_hoc_vu__qd-a_01.md").write_text("# A\n\n## Điều 15. Nghỉ học tạm thời\n\n" + body, encoding="utf-8")
    (tmp_path / "kb_33_sau_dai_hoc__qd-b_01.md").write_text("# B\n\n## Điều 15. Nghỉ học tạm thời\n\n" + body, encoding="utf-8")
    retriever = LinearGraphRetriever(tmp_path)
    score = lambda: {hit.passage.source[:5]: hit.score for hit in retriever.search("Nghỉ học tạm thời thế nào?", 2)}  # noqa: E731
    plain = score()
    assert plain["kb_33"] < plain["kb_05"]
    with profile(None, "thac_si"):
        assert score()["kb_33"] >= plain["kb_05"] > plain["kb_33"]
