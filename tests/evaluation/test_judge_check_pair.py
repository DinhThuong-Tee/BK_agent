"""The two-grader sheet: a blind random draw, agreement before discussion, judges against the settled grades."""
import json

import pytest

from scripts import judge_check_pair as pair

QUOTA = {"app": 3, "graph_local": 2, "norag": 1}


def rows(grade=1):
    return [{"set": "real", "id": f"c{n}", "unanswerable": n == 9,
             "answers": {m: {"text": f"{m} {n}"} for m in QUOTA},
             "judge": {j: {m: {"correctness": grade} for m in QUOTA} for j in ("g", "o")}} for n in range(10)]


def test_draw_takes_different_answerable_questions_and_ignores_the_judges():
    items = pair.draw(rows(), ["g", "o"], QUOTA, 1)
    assert len({item["id"] for item in items}) == 6 and "c9" not in {item["id"] for item in items}
    assert {m: sum(item["method"] == m for item in items) for m in QUOTA} == QUOTA
    other = pair.draw(rows(grade=2), ["g", "o"], QUOTA, 1)
    assert [(i["id"], i["method"]) for i in items] == [(i["id"], i["method"]) for i in other]


def test_a_heading_is_shown_like_any_bold_line():
    assert pair.render("# Học phí") == pair.render("**Học phí**") == "<p><b>Học phí</b></p>"


def test_render_lists_tables_links_and_escapes_html():
    page = pair.render("- a\n  - **b**\n\n| x | y |\n|---|---|\n| 1 | <script> |\n[Trang](https://a.vn/x)")
    assert page == ('<ul><li>a</li><li class="deep"><b>b</b></li></ul><table><tr><td>x</td><td>y</td></tr>'
                    "<tr><td>1</td><td>&lt;script&gt;</td></tr></table><p>Trang</p>")


@pytest.fixture
def sheet(tmp_path):
    out = tmp_path / "s"
    methods = ["app", "app", "graph_local", "norag"]
    out.with_suffix(".key.json").write_text(json.dumps({"sheet": "abc", "judges": ["g"], "items": [
        {"stt": n, "set": "real", "id": f"c{n}", "method": m, "grades": {"g": 1}, "seen": n == 4}
        for n, m in enumerate(methods, 1)]}), encoding="utf-8")

    def write(name, grades, code="abc"):
        lines = [f"# phieu {code} nguoi {name}", *(f"{n}: {g}  # 1: ghi chú" for n, g in enumerate(grades, 1))]
        (tmp_path / f"s_{name}.txt").write_text("\n".join(lines), encoding="utf-8")
    return out, write


def test_agree_then_score(sheet):
    out, write = sheet
    write("A", [2, 1, 1, 0])
    write("B", [2, 2, 1, 0])
    found = pair.agree(out)
    assert found["exact"] == 0.75 and found["differ"] == [2] and '"app"' not in json.dumps(found)
    settled = pair.files(out)["thongnhat"]
    with pytest.raises(SystemExit, match="câu 2"):
        pair.score(out)
    settled.write_text(settled.read_text(encoding="utf-8").replace("2:  ", "2: 2"), encoding="utf-8")
    pair.agree(out)  # does not overwrite what the two people settled
    judge = pair.score(out)["judges"]["g"]
    assert judge["exact"] == 0.25 and judge["bias"] == -0.25 and judge["without_seen"]["n"] == 3


def test_a_file_of_another_sheet_or_an_unfinished_one_is_refused(sheet):
    out, write = sheet
    write("A", [2, 1, 1, 0], code="khac")
    write("B", [2, 1, 1, 0])
    with pytest.raises(SystemExit, match="không phải"):
        pair.agree(out)
    write("A", [2, 1, "", 0])
    with pytest.raises(SystemExit, match="câu 3"):
        pair.agree(out)


def test_a_link_keeps_only_a_university_site():
    assert pair.inline("[Cổng](https://ctt.hust.edu.vn/a?b=1)") == "Cổng (ctt.hust.edu.vn)"
    assert pair.inline("[ctt.hust.edu.vn](https://ctt.hust.edu.vn/)") == "ctt.hust.edu.vn"
    assert pair.inline("[Bảng 7](https://storage.googleapis.com/x.pdf)") == "Bảng 7"


def test_the_full_sheet_shows_every_answer_once_and_each_question_once_a_pass():
    items = pair.draw_all(rows(), ["g", "o"], 1)
    assert len({(i["id"], i["method"]) for i in items}) == len(items) == 30
    assert all(len({i["id"] for i in items[start:start + 10]}) == 10 for start in (0, 10, 20))


def test_one_grader_is_scored_with_unanswerable_questions_apart(tmp_path):
    out = tmp_path / "s"
    out.with_suffix(".key.json").write_text(json.dumps({"sheet": "abc", "solo": True, "judges": ["g"], "items": [
        {"stt": n, "id": f"c{n}", "method": "app", "grades": {"g": 2}, "seen": False, "unanswerable": n == 3}
        for n in (1, 2, 3)]}), encoding="utf-8")
    (tmp_path / "s_A.txt").write_text("# phieu abc nguoi A\n1: 2\n2: 1\n3: 0\n", encoding="utf-8")
    found = pair.score(out)
    assert found["hand"]["answerable"]["app"] == {"n": 2, "full": 1, "acceptable": 2, "mean": 0.75}
    assert found["judges"]["g"]["n"] == 2 and found["judges"]["g"]["exact"] == 0.5
    assert found["judges"]["g"]["bias"] == 0.5 and found["judges"]["g"]["unanswerable"]["exact"] == 0
