"""Students' words find the articles (QUERY_ALIASES), and engineer-programme-only rules stay out of undergraduate
answers (ENGINEER_ONLY). From the evaluation of 300 vague questions, 2026-11-20."""
from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever, names_engineer


def corpus(tmp_path, files):
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    return LinearGraphRetriever(tmp_path)


def test_a_one_word_alias_brings_the_article_title(tmp_path):
    retriever = corpus(tmp_path, {
        "kb_a__x_01.md": "# A\n\n## Điều 19: Cảnh báo học tập và buộc thôi học\n\nSinh viên bị buộc thôi học khi không đạt quá nhiều tín chỉ.\n",
        "kb_b__y_01.md": "# B\n\n## Hướng dẫn chung\n\nMôn học, môn tự chọn, môn bắt buộc, lịch môn và phòng học của môn.\n",
    })
    assert retriever.search("rớt môn thì sao", 1)[0].passage.source == "kb_a__x_01.md"
    assert retriever.search("bị đuổi rồi thì sao", 1)[0].passage.source == "kb_a__x_01.md"


def test_round_three_aliases_reach_the_article_titles(tmp_path):
    retriever = corpus(tmp_path, {
        "kb_a__x_01.md": "# A\n\n## Điều 4: Trách nhiệm của sinh viên\n\nSinh viên sử dụng tài khoản đúng mục đích.\n",
        "kb_b__y_01.md": "# B\n\n## Điều 20: Hỗ trợ tài chính cho sinh viên\n\nXác nhận để ngân hàng xem xét hồ sơ.\n",
        "kb_c__z_01.md": "# C\n\n## Hướng dẫn chung\n\nĐăng ký lớp, bạn cùng lớp, vay sách thư viện của bạn.\n",
    })
    assert retriever.search("đăng ký giùm bạn được không", 1)[0].passage.source == "kb_a__x_01.md"
    assert retriever.search("vay vốn sinh viên cần gì", 1)[0].passage.source == "kb_b__y_01.md"


def test_round_four_aliases_reach_the_article_titles(tmp_path):
    retriever = corpus(tmp_path, {
        "kb_a__x_01.md": "# A\n\n## Điều 6: Thời gian đánh giá\n\nĐiểm của năm học là trung bình cộng các kỳ.\n",
        "kb_b__y_01.md": "# B\n\n## Điều 14: Đăng ký tốt nghiệp đại học\n\nSinh viên đăng ký xét theo kế hoạch.\n",
        "kb_c__z_01.md": "# C\n\n## Hướng dẫn chung\n\nĐiểm rèn luyện, ra trường, được nhận bằng, buổi học, nhiều buổi.\n",
    })
    assert retriever.search("điểm rèn luyện có cộng dồn không", 1)[0].passage.source == "kb_a__x_01.md"
    assert retriever.search("bao giờ em được ra trường", 1)[0].passage.source == "kb_b__y_01.md"


def test_tuition_per_credit_and_graduation_reach_their_tables(tmp_path):
    # Relabelled real cases u002/u003, 2026-12-02: the tables say "nghìn đồng/TCHP", the article "xét công nhận".
    retriever = corpus(tmp_path, {
        "kb_a__x_01.md": "# A\n\n## Phụ lục I mục I.1: Học phí chương trình chuẩn đại học chính quy\n\n"
                         "Đơn vị: nghìn đồng/TCHP.\n\n| Chương trình | Mức học phí |\n|---|---|\n| Toán tin | 680 |\n",
        "kb_b__y_01.md": "# B\n\n## Điều 14: Đăng ký tốt nghiệp đại học\n\n3. Sinh viên được xét công nhận tốt nghiệp "
                         "khi điểm trung bình tích lũy toàn khóa từ 2,0.\n",
        "kb_c__z_01.md": "# C\n\n## Bảng chuẩn tiếng Anh theo số tín chỉ tích lũy\n\nSố tín chỉ tích lũy tối thiểu, "
                         "bao nhiêu tín chỉ, tiền mượn sách mỗi cuốn bao nhiêu.\n",
    })
    assert retriever.search("Học phí mỗi tín chỉ của chương trình chuẩn là bao nhiêu tiền?", 1)[0].passage.source \
        == "kb_a__x_01.md"
    assert retriever.search("Cần tích lũy bao nhiêu tín chỉ và CPA tối thiểu bao nhiêu để được xét tốt nghiệp?",
                            1)[0].passage.source == "kb_b__y_01.md"


def test_a_second_programme_reaches_article_18(tmp_path):
    retriever = corpus(tmp_path, {
        "kb_a__x_01.md": "# A\n\n## Điều 18: Học cùng lúc hai chương trình\n\nHọc phần tương đương được công nhận.\n",
        "kb_b__y_01.md": "# B\n\n## Hướng dẫn chung\n\nMôn học, ngành học, miễn giảm, văn bằng của ngành.\n",
    })
    assert retriever.search("học ngành 2 có được miễn môn không", 1)[0].passage.source == "kb_a__x_01.md"
    assert retriever.search("học văn bằng hai cần gì", 1)[0].passage.source == "kb_a__x_01.md"


def test_passing_a_course_reaches_the_pass_mark(tmp_path):
    retriever = corpus(tmp_path, {
        "kb_a__x_01.md": "# A\n\n## Điều 5: Điểm học phần\n\n7. Điểm đạt của học phần: từ điểm D trở lên.\n",
        "kb_b__y_01.md": "# B\n\n## Hướng dẫn chung\n\nĐiểm môn học, qua môn, có điểm, đi qua cổng.\n",
    })
    assert retriever.search("4 điểm có qua không ạ", 1)[0].passage.source == "kb_a__x_01.md"
    assert retriever.search("mấy điểm thì qua môn", 1)[0].passage.source == "kb_a__x_01.md"


def test_gdqp_exemption_is_not_every_exemption(tmp_path):
    retriever = corpus(tmp_path, {
        "kb_a__x_01.md": "# A\n\n## Điều 4: Đối tượng được miễn, tạm hoãn học môn học GDQP&AN\n\nSinh viên đã hoàn thành nghĩa vụ.\n",
        "kb_b__y_01.md": "# B\n\n## Thủ tục nhập học\n\nHồ sơ nghĩa vụ quân sự, giấy di chuyển nghĩa vụ quân sự, quân sự.\n",
        "kb_c__z_01.md": "# C\n\n## Điều 3: Miễn học ngoại ngữ\n\nSinh viên có chứng chỉ được miễn học ngoại ngữ.\n",
    })
    assert retriever.search("đã đi nghĩa vụ quân sự có được miễn học giáo dục quốc phòng không", 1)[0].passage.source == "kb_a__x_01.md"
    assert retriever.search("được miễn học ngoại ngữ khi nào", 1)[0].passage.source == "kb_c__z_01.md"


def test_which_clubs_finds_the_list_but_founding_a_club_finds_the_rules(tmp_path):
    retriever = corpus(tmp_path, {
        "kb_a__x_01.md": "# A\n\n## Tên và trang liên hệ các CLB học thuật — Danh sách CLB sinh viên\n\nCLB Lập trình, CLB Robot.\n",
        "kb_b__y_01.md": "# B\n\n## Điều 4: Điều kiện, quy trình thành lập và công nhận CLB\n\nCLB sinh viên được thành lập khi có đủ thành viên.\n",
    })
    assert retriever.search("trường có những câu lạc bộ nào", 1)[0].passage.source == "kb_a__x_01.md"
    assert retriever.search("muốn thành lập câu lạc bộ cần điều kiện gì", 1)[0].passage.source == "kb_b__y_01.md"


def test_engineer_only_rules_keep_half_their_score_unless_asked(tmp_path):
    scope = "> Áp dụng: {};\n\n"
    retriever = corpus(tmp_path, {
        "kb_e__qd_01.md": "# E\n\n## Điều 25: Nghỉ học tạm thời\n\n" + scope.format("kỹ sư chuyên sâu") + "Nghỉ học tạm thời tối đa 02 học kỳ.\n",
        "kb_u__qd_01.md": "# U\n\n## Điều 16: Nghỉ học tạm thời và thôi học\n\n" + scope.format("đại học") + "Nghỉ học tạm thời tối đa 04 học kỳ chính, theo quy định.\n",
    })
    assert retriever.search("Nghỉ học tạm thời tối đa mấy học kỳ?", 1)[0].passage.source == "kb_u__qd_01.md"
    assert retriever.search("Kỹ sư chuyên sâu nghỉ học tạm thời tối đa mấy học kỳ?", 1)[0].passage.source == "kb_e__qd_01.md"
    assert names_engineer("chương trình KSCS") and not names_engineer("em học đại học")


def test_how_conduct_score_is_marked_finds_the_procedure(tmp_path):
    retriever = corpus(tmp_path, {
        "kb_a__x_01.md": "# A\n\n## Điều 4: Cách thức và quy trình đánh giá kết quả rèn luyện\n\nSinh viên tự đánh giá, lớp họp xét.\n",
        "kb_b__y_01.md": "# B\n\n## Điểm rèn luyện\n\nĐiểm rèn luyện được chấm theo học kỳ, điểm rèn luyện tối đa 100.\n",
    })
    assert retriever.search("điểm rèn luyện được chấm thế nào", 1)[0].passage.source == "kb_a__x_01.md"



def test_outside_reference_ranks_below_the_official_page(tmp_path):
    retriever = corpus(tmp_path, {
        # the same words in both: only the source decides; "lãi suất" is only in the outside reference
        "kb_11__tk-vay-von-2026_01.md": "# A\n\n## Giấy xác nhận sinh viên vay vốn ngân hàng\n\nGiấy xác nhận sinh viên để vay vốn ngân hàng. Lãi suất 6,24%/năm.\n",
        "kb_16__hd-giay-to-2026_01.md": "# B\n\n## Giấy xác nhận sinh viên vay vốn ngân hàng\n\nGiấy xác nhận sinh viên để vay vốn ngân hàng. Đăng ký trên eHUST.\n",
    })
    assert retriever.search("xin giấy xác nhận sinh viên để vay vốn ngân hàng", 1)[0].passage.source == "kb_16__hd-giay-to-2026_01.md"
    assert retriever.search("lãi suất ngân hàng vay vốn", 1)[0].passage.source == "kb_11__tk-vay-von-2026_01.md"


def test_student_slang_reaches_the_official_page(tmp_path):
    retriever = corpus(tmp_path, {
        "kb_a__x_01.md": "# A\n\n## Hạng mục thủ tục Đăng ký lớp đầy\n\nĐăng ký lớp đầy: gửi email Ban Đào tạo.\n",
        "kb_b__y_01.md": "# B\n\n## Trích sao bảng điểm\n\nTrích sao bảng điểm hệ đại học tại Ban Đào tạo.\n",
        "kb_c__z_01.md": "# C\n\n## Lớp học và slot\n\nMỗi lớp có slot, em hỏi lớp trưởng.\n",
    })
    assert retriever.search("lớp em full slot rồi có xin thêm được không", 1)[0].passage.source == "kb_a__x_01.md"
    assert retriever.search("xin bảng điểm có dấu ở đâu", 1)[0].passage.source == "kb_b__y_01.md"


def test_question_words_in_a_heading_do_not_outrank_the_answer(tmp_path):
    retriever = corpus(tmp_path, {
        "kb_a__x_01.md": "# A\n\n## Ký túc xá khoảng bao nhiêu một tháng, ở đâu, thế nào\n\nKý túc xá 500 nghìn.\n",
        "kb_b__y_01.md": "# B\n\n## Học phí chương trình chuẩn\n\nHọc phí chương trình chuẩn mỗi tín chỉ.\n",
    })
    assert retriever.search("học phí chương trình chuẩn bao nhiêu một tháng thế nào ở đâu", 1)[0].passage.source == "kb_b__y_01.md"


def test_second_audit_words_reach_the_articles(tmp_path):
    retriever = corpus(tmp_path, {
        "kb_a__x_01.md": "# A\n\n## Điều 17: Chuyển chương trình đào tạo, hình thức đào tạo\n\nSinh viên được xét chuyển khi đủ điều kiện.\n",
        "kb_b__y_01.md": "# B\n\n## Điều 4: Đối tượng được miễn, tạm hoãn học môn học GDQP&AN\n\nSinh viên ốm đau được tạm hoãn.\n",
        "kb_c__z_01.md": "# C\n\n## Học phí chuẩn sau đại học\n\nMức thu theo tín chỉ.\n",
        "kb_d__w_01.md": "# D\n\n## Hướng dẫn chung\n\nNgành học, học phí, quốc phòng, quân sự, thạc sĩ, xin hoãn, ốm.\n",
    })
    assert retriever.search("em muốn chuyển ngành thì làm sao", 1)[0].passage.source == "kb_a__x_01.md"
    assert retriever.search("em ốm không đi học quốc phòng được thì xin hoãn thế nào", 1)[0].passage.source == "kb_b__y_01.md"
    assert retriever.search("học phí thạc sĩ khoảng bao nhiêu", 1)[0].passage.source == "kb_c__z_01.md"
