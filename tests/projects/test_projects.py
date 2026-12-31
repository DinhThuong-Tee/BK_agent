import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

from fastapi.testclient import TestClient

from app import chat_store
from app.db.repositories import project_store
from app.skill_runtime.study_projects import project_documents
from app.main import app


class StudyProjectTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        db_patch = patch.object(chat_store, "DB_PATH", Path(self.temp.name) / "chat.sqlite3")
        db_patch.start()
        self.addCleanup(db_patch.stop)
        env_patch = patch.dict("os.environ", {"CHAT_DATABASE_URL": "", "DEEPSEEK_API_KEY": ""})
        env_patch.start()
        self.addCleanup(env_patch.stop)
        self.client = TestClient(app)

    def create(self, name="Giải tích 1"):
        response = self.client.post("/v1/projects", json={"name": name, "subject": "Toán", "level": "Năm 1"})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_create_edit_and_list_project(self):
        project = self.create()
        response = self.client.patch(f"/v1/projects/{project['id']}", json={"student_goal": "Ôn thi", "student_notes": "Yếu tích phân"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["student_notes"], "Yếu tích phân")
        listed = self.client.get("/v1/projects").json()["projects"]
        self.assertEqual([item["id"] for item in listed], [project["id"]])
        # The project overview is a page of the React client (tests/structure/test_web_next.py); an unknown project is a 404.
        self.assertEqual(self.client.get(f"/projects/{uuid4()}", follow_redirects=False).status_code, 404)

    def test_a_taken_name_is_refused_and_the_list_counts_documents(self):  # T-PRJ-02, T-PRJ-03
        first = self.create("Đồ án tốt nghiệp")
        for name in ("Đồ án tốt nghiệp", "  đồ án  TỐT nghiệp ", "ĐỒ ÁN TỐT NGHIỆP"):
            response = self.client.post("/v1/projects", json={"name": name})
            self.assertEqual(response.status_code, 409, name)
            self.assertIn("Đã có dự án tên “Đồ án tốt nghiệp”", response.json()["detail"])
        second = self.create("Vật lý")
        self.assertEqual(self.client.patch(f"/v1/projects/{second['id']}", json={"name": "đồ án tốt nghiệp"}).status_code, 409)
        # Renaming a project to its own name in other letters is not a clash.
        self.assertEqual(self.client.patch(f"/v1/projects/{first['id']}", json={"name": "Đồ Án Tốt Nghiệp"}).status_code, 200)
        self.client.post(f"/v1/projects/{first['id']}/documents", content=b"De bai do an.", headers={"X-Filename": "de-bai.txt"})
        counts = {item["name"]: item["document_count"] for item in self.client.get("/v1/projects").json()["projects"]}
        self.assertEqual(counts, {"Đồ Án Tốt Nghiệp": 1, "Vật lý": 0})

    def test_documents_are_scoped_and_retrieved(self):
        first, second = self.create(), self.create("Vật lý")
        upload = self.client.post(f"/v1/projects/{first['id']}/documents", content="Tích phân là giới hạn của tổng Riemann.".encode(),
                                  headers={"X-Filename": "slide.md", "Content-Type": "text/plain"})
        self.assertEqual(upload.status_code, 201, upload.text)
        self.assertEqual(len(project_documents.relevant_chunks(first["id"], "Tích phân Riemann")), 1)
        self.assertEqual(project_documents.relevant_chunks(second["id"], "Tích phân Riemann"), [])
        self.assertEqual(self.client.get(f"/v1/projects/{second['id']}/documents").json()["documents"], [])
        response = self.client.post("/v1/chat", json={"project_id": first["id"], "session_id": str(uuid4()),
                                                     "request_id": str(uuid4()), "question": "Tích phân Riemann là gì?"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["citations"][0]["source"], "slide.md")
        self.assertEqual(self.client.post(f"/v1/projects/{first['id']}/documents", content=b"binary",
                                          headers={"X-Filename": "notes.exe"}).status_code, 415)
        self.assertEqual(self.client.post(f"/v1/projects/{first['id']}/documents", content=b"%PDF-broken",
                                          headers={"X-Filename": "slide.pdf"}).status_code, 422)

    def test_the_rare_topic_word_outranks_common_words(self):
        """J3: BM25 over the project's chunks. The old score was the share of question words in a chunk, so
        passages full of the question's common words beat the one passage about its topic."""
        project = self.create()
        notes = {f"chuong-{index}.md": f"Định nghĩa và ví dụ về biến đổi tuyến tính trong không gian vectơ, phần 10{index}." for index in range(5)}
        notes["laplace.md"] = "Bảng Laplace của hàm mũ và hàm lượng giác; Laplace ngược."
        for filename, text in notes.items():  # one short file is one chunk
            upload = self.client.post(f"/v1/projects/{project['id']}/documents", content=text.encode(),
                                      headers={"X-Filename": filename, "Content-Type": "text/plain"})
            self.assertEqual(upload.status_code, 201, upload.text)
        hits = project_documents.relevant_chunks(project["id"], "Định nghĩa và ví dụ biến đổi Laplace")
        self.assertEqual(hits[0][1], "laplace.md")  # was: a chuong-*.md file, 7 of 8 question words

    def upload(self, project, filename, text):
        response = self.client.post(f"/v1/projects/{project['id']}/documents", content=text.encode(), headers={"X-Filename": filename})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_a_question_about_the_uploaded_document_gets_the_newest_one(self):
        """"Các", "chính", "nêu" are in nearly every text: ranked by them, an older file came first (2026-12-31)."""
        project = self.create()
        self.upload(project, "cu.txt", "Các khái niệm về giới hạn. Tài nguyên và cách tính. Nêu các ý chính của chương. " * 40)
        self.upload(project, "moi.txt", "Mạng máy tính gồm nhiều tầng. Giao thức TCP truyền dữ liệu tin cậy. " * 40)
        files = lambda question: [hit[1] for hit in project_documents.relevant_chunks(project["id"], question)]
        for question in ("Hãy tóm tắt tài liệu vừa tải và nêu các ý chính.", "tóm tắt tài liệu", "Tài liệu này nói về gì?",
                         "hay tom tat slide moi nhat giup minh"):
            self.assertEqual(set(files(question)), {"moi.txt"}, question)
        for question in ("Tóm tắt các tài liệu", "tóm tắt tất cả các tài liệu trong dự án"):
            self.assertEqual(files(question)[:2], ["moi.txt", "cu.txt"], question)
        self.assertEqual(files("Tóm tắt phần giới hạn trong tài liệu")[0], "cu.txt")  # a topic: ranked as before

    def test_a_topic_made_of_request_words_is_still_a_topic(self):
        project = self.create()
        self.upload(project, "tai-chinh.txt", "Tài chính doanh nghiệp: dòng tiền và chi phí vốn.")
        self.upload(project, "mang.txt", "Giao thức TCP truyền dữ liệu tin cậy.")
        self.assertEqual(project_documents.relevant_chunks(project["id"], "tài liệu về tài chính")[0][1], "tai-chinh.txt")

    def test_the_same_text_is_kept_once(self):
        project = self.create()
        first = self.upload(project, "chuong-1.txt", "Giao thức TCP.")
        again = self.upload(project, "chuong-1 (1).txt", "Giao thức TCP.")
        self.assertEqual((again["id"], again["filename"], again["duplicate"]), (first["id"], "chuong-1.txt", True))
        self.assertFalse(self.upload(project, "chuong-1.txt", "Giao thức UDP.")["duplicate"])  # a new text under the old name
        self.assertFalse(self.upload(self.create("Vật lý"), "chuong-1.txt", "Giao thức TCP.")["duplicate"])
        self.assertEqual(len(project_store.documents(project["id"])), 2)

    def test_copies_stored_before_do_not_fill_the_passages(self):
        copies = [{"id": str(index), "filename": "a.txt", "content": "Giao thức TCP."} for index in range(3)]
        with patch.object(project_documents, "documents", return_value=copies):
            self.assertEqual(len(project_documents.relevant_chunks("p", "Giao thức TCP")), 1)

    @staticmethod
    def office_file(parts):
        output = BytesIO()
        with ZipFile(output, "w") as archive:
            archive.writestr("[Content_Types].xml", "<Types/>")
            for path, content in parts.items():
                archive.writestr(path, content)
        return output.getvalue()

    @staticmethod
    def pdf_file():
        stream = b"BT /F1 12 Tf 72 720 Td (Riemann integral example) Tj ET"
        objects = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        ]
        result = bytearray(b"%PDF-1.4\n")
        offsets = [0]
        for index, obj in enumerate(objects, 1):
            offsets.append(len(result))
            result.extend(f"{index} 0 obj\n".encode() + obj + b"\nendobj\n")
        start_xref = len(result)
        result.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
        for offset in offsets[1:]:
            result.extend(f"{offset:010d} 00000 n \n".encode())
        result.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{start_xref}\n%%EOF".encode())
        return bytes(result)

    def test_word_and_powerpoint_upload_are_searchable(self):
        project = self.create()
        docx = self.office_file({"word/document.xml": (
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body><w:p><w:r><w:t>Định lý giá trị trung bình</w:t></w:r></w:p></w:body></w:document>')})
        pptx = self.office_file({
            "ppt/slides/slide1.xml": '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
                'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:p><a:r><a:t>Giới thiệu</a:t></a:r></a:p></p:sld>',
            "ppt/slides/slide2.xml": '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
                'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:p><a:r><a:t>Chuỗi Fourier</a:t></a:r></a:p></p:sld>',
        })
        for filename, content in [("bai-giang.docx", docx), ("slides.pptx", pptx)]:
            response = self.client.post(f"/v1/projects/{project['id']}/documents", content=content,
                                        headers={"X-Filename": filename, "Content-Type": "application/octet-stream"})
            self.assertEqual(response.status_code, 201, response.text)
        word_hits = project_documents.relevant_chunks(project["id"], "Định lý giá trị trung bình")
        slide_hits = project_documents.relevant_chunks(project["id"], "Chuỗi Fourier")
        self.assertEqual(word_hits[0][1], "bai-giang.docx")
        self.assertEqual(slide_hits[0][1:3], ("slides.pptx", "slide 2"))
        self.assertEqual(self.client.post(f"/v1/projects/{project['id']}/documents", content=b"broken",
                                          headers={"X-Filename": "broken.docx"}).status_code, 422)

    def test_chat_upload_pdf_word_and_slides_updates_project_knowledge(self):
        project = self.create()
        session = str(uuid4())
        files = [
            ("lecture.pdf", self.pdf_file(), "Riemann integral"),
            ("lecture.docx", self.office_file({"word/document.xml":
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                '<w:body><w:p><w:r><w:t>Đạo hàm riêng</w:t></w:r></w:p></w:body></w:document>'}), "Đạo hàm riêng"),
            ("slides.pptx", self.office_file({"ppt/slides/slide1.xml":
                '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
                'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                '<a:p><a:r><a:t>Chuỗi Taylor</a:t></a:r></a:p></p:sld>'}), "Chuỗi Taylor"),
        ]
        for filename, data, question in files:
            upload = self.client.post(f"/v1/chat/attachments?session_id={session}&project_id={project['id']}",
                                      content=data, headers={"X-Filename": filename, "Content-Type": "application/octet-stream"})
            self.assertEqual(upload.status_code, 200, upload.text)
            self.assertTrue(upload.json()["saved_to_project"])
            response = self.client.post("/v1/chat", json={"project_id": project["id"], "session_id": session,
                                                          "request_id": str(uuid4()), "attachment_id": upload.json()["attachment_id"],
                                                          "question": f"Giải thích {question}"})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertIn(filename, [item["source"] for item in response.json()["citations"]])
        stored = self.client.get(f"/v1/projects/{project['id']}/documents").json()["documents"]
        self.assertEqual({item["filename"] for item in stored}, {name for name, _, _ in files})
        self.assertEqual(self.client.get("/v1/chat/sessions").json()["sessions"], [])
        self.assertEqual(project_documents.relevant_chunks(project["id"], "Tóm tắt tài liệu vừa tải")[0][1], "slides.pptx")
        # Typed without diacritics too (skills review B).
        self.assertEqual(project_documents.relevant_chunks(project["id"], "tom tat tai lieu vua tai")[0][1], "slides.pptx")

    def test_project_chat_is_isolated_and_idempotent(self):
        project = self.create()
        session, request = str(uuid4()), str(uuid4())
        body = {"project_id": project["id"], "session_id": session, "request_id": request, "question": "Giải thích đạo hàm"}
        with patch("app.main.service.answer") as ordinary, patch("app.main.agent.handle") as tools:
            response = self.client.post("/v1/chat", json=body)
            self.assertEqual(response.status_code, 200, response.text)
            ordinary.assert_not_called()
            tools.assert_not_called()
        self.assertEqual(self.client.post("/v1/chat", json=body).json(), response.json())
        self.assertEqual(len(self.client.get(f"/v1/chat/sessions?project_id={project['id']}").json()["sessions"]), 1)
        self.assertEqual(self.client.get("/v1/chat/sessions").json()["sessions"], [])
        self.assertEqual(len(self.client.get(f"/v1/chat/sessions/{session}/messages?project_id={project['id']}").json()["messages"]), 2)
        self.assertEqual(self.client.get(f"/v1/chat/sessions/{session}/messages").status_code, 404)
        self.assertEqual(self.client.post("/v1/chat", json={**body, "project_id": str(uuid4())}).status_code, 404)
        self.assertEqual(self.client.post("/v1/chat", json={**body, "project_id": None}).status_code, 409)

    def test_project_chat_rejects_existing_ordinary_session(self):
        project = self.create()
        session = str(uuid4())
        chat_store.record_exchange(session, str(uuid4()), "Chat thường", {"answer": "Xin chào"})
        response = self.client.post("/v1/chat", json={"project_id": project["id"], "session_id": session,
                                                      "request_id": str(uuid4()), "question": "Xin chào"})
        self.assertEqual(response.status_code, 409)


if __name__ == "__main__":
    unittest.main()


def test_project_tokens_fold_d_with_stroke():
    # Phase 3: project retrieval uses routing_text.fold, so "đ" folds to "d" ("điều" was tokenised as "ieu").
    from app.skill_runtime.study_projects.project_documents import _tokens
    assert {"dieu", "dinh"} <= _tokens("Điều 12 quy định")
    assert _tokens("Điều kiện") & _tokens("dieu kien") == {"dieu", "kien"}


class ProjectDeleteTests(unittest.TestCase):
    """J2: a project is deleted only with its name typed again; documents go, conversations stay."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        for target, value in ((chat_store, Path(self.temp.name) / "chat.sqlite3"),):
            patcher = patch.object(target, "DB_PATH", value)
            patcher.start()
            self.addCleanup(patcher.stop)
        env = patch.dict("os.environ", {"CHAT_DATABASE_URL": ""})
        env.start()
        self.addCleanup(env.stop)
        self.client = TestClient(app)

    def test_delete_needs_the_name_and_keeps_conversations(self):
        project = self.client.post("/v1/projects", json={"name": "Giải tích 1"}).json()
        upload = self.client.post(f"/v1/projects/{project['id']}/documents", content=b"Chuong 1: dao ham",
                                  headers={"Content-Type": "text/plain", "X-Filename": "chuong1.txt"})
        self.assertEqual(upload.status_code, 201)
        session = str(uuid4())
        project_store.bind_session(project["id"], session)
        chat_store.record_exchange(session, str(uuid4()), "Đạo hàm là gì?", {"answer": "Là tốc độ thay đổi."})

        wrong = self.client.post(f"/v1/projects/{project['id']}/delete", json={"name": "Giải tích 2"})
        self.assertEqual(wrong.status_code, 409)
        self.assertEqual(self.client.get(f"/v1/projects/{project['id']}").status_code, 200)

        done = self.client.post(f"/v1/projects/{project['id']}/delete", json={"name": " Giải tích 1 "})
        self.assertEqual(done.json(), {"deleted": True, "documents": 1, "conversations": 1})
        self.assertEqual(self.client.get(f"/v1/projects/{project['id']}").status_code, 404)
        self.assertEqual(len(chat_store.transcript(session)), 2)  # the conversation stays
        self.assertIn(session, [item["id"] for item in self.client.get("/v1/chat/sessions").json()["sessions"]])
        self.assertEqual(self.client.post(f"/v1/projects/{project['id']}/delete", json={"name": "Giải tích 1"}).status_code, 404)


class ProjectUploadLimitsTests(unittest.TestCase):
    """Skills review 2026-12-08: database calls of the upload run off the event loop; reading a PDF is bounded in
    time; a password-protected PDF is named as such, not as a scan."""
    setUp = StudyProjectTests.setUp
    create = StudyProjectTests.create
    pdf_file = staticmethod(StudyProjectTests.pdf_file)

    def test_upload_runs_its_database_calls_in_worker_threads(self):
        from app.skill_runtime.study_projects import project_routes
        project = self.create()
        offloaded = []
        real = project_routes.run_in_threadpool

        async def recording(function, *args, **kwargs):
            offloaded.append(function.__name__)
            return await real(function, *args, **kwargs)

        with patch.object(project_routes, "run_in_threadpool", recording):
            response = self.client.post(f"/v1/projects/{project['id']}/documents", content=b"Ghi chu tuan 1",
                                        headers={"X-Filename": "ghichu.txt"})
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(offloaded, ["require_project", "extract_document", "add_document"])

    def test_a_password_protected_pdf_is_named_as_such(self):
        encrypted = self.pdf_file().replace(b"/Root 1 0 R >>", b"/Root 1 0 R /Encrypt 6 0 R >>")
        with self.assertRaises(project_documents.HTTPException) as raised:
            project_documents.extract_document("bai.pdf", encrypted)
        self.assertIn("mật khẩu", raised.exception.detail)

    def test_reading_a_pdf_stops_at_the_time_budget_and_keeps_what_was_read(self):
        class Page:
            def __init__(self, text):
                self.text = text

            def extract_text(self):
                return self.text

        class Pdf:
            pages = [Page("Trang một"), Page("Trang hai"), Page("Trang ba")]

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        clock = iter([0.0, 0.0, 1.0, 999.0])  # started, before page 1, before page 2, before page 3
        with patch("pdfplumber.open", return_value=Pdf()), \
                patch.object(project_documents.time, "monotonic", lambda: next(clock)):
            text = project_documents.extract_document("dai.pdf", b"%PDF-1.4 x")
        self.assertIn("Trang hai", text)
        self.assertNotIn("Trang ba", text)
        self.assertIn("2/3 trang", text)
        with patch.object(project_documents, "PDF_SECONDS", -1.0), \
                self.assertRaises(project_documents.HTTPException) as raised:
            project_documents.extract_document("dai.pdf", self.pdf_file())
        self.assertIn("quá lâu", raised.exception.detail)
