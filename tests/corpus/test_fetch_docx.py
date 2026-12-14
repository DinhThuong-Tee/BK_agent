import io
import unittest
import zipfile

from scripts.fetch_hust_sources import docx_text


def make_docx(paragraphs: str) -> bytes:
    xml = (
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<w:body>{paragraphs}</w:body>'
        '</w:document>'
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('word/document.xml', xml.encode('utf-8'))
    return buffer.getvalue()


class TestDocxText(unittest.TestCase):
    def test_two_paragraphs_keep_order(self):
        data = make_docx('<w:p><w:t>Dòng đầu</w:t></w:p>'
                         '<w:p><w:t>Dòng sau</w:t></w:p>')
        self.assertEqual(docx_text(data), 'Dòng đầu\nDòng sau\n')

    def test_multiple_runs_join_into_one_line(self):
        data = make_docx('<w:p><w:t>ĐƠN ĐỀ NGHỊ</w:t>'
                         '<w:t> CẤP BẢN SAO</w:t></w:p>')
        self.assertEqual(docx_text(data), 'ĐƠN ĐỀ NGHỊ CẤP BẢN SAO\n')

    def test_empty_and_whitespace_paragraphs_are_skipped(self):
        data = make_docx('<w:p></w:p>'
                         '<w:p><w:t>   </w:t></w:p>'
                         '<w:p><w:t>Nội dung</w:t></w:p>')
        self.assertEqual(docx_text(data), 'Nội dung\n')

    def test_html_entity_is_unescaped(self):
        data = make_docx('<w:p><w:t>ký tên &amp; ghi rõ họ tên</w:t></w:p>')
        self.assertEqual(docx_text(data), 'ký tên & ghi rõ họ tên\n')

    def test_preserved_space_text_tag_is_read(self):
        data = make_docx('<w:p><w:t>Phần đầu</w:t>'
                         '<w:t xml:space="preserve"> phần sau</w:t></w:p>')
        self.assertEqual(docx_text(data), 'Phần đầu phần sau\n')

    def test_vietnamese_diacritics_are_preserved(self):
        data = make_docx('<w:p><w:t>Căn cước hoặc hộ chiếu</w:t></w:p>')
        self.assertEqual(docx_text(data), 'Căn cước hoặc hộ chiếu\n')

    def test_paragraph_attributes_and_properties(self):
        data = make_docx(
            '<w:p w:rsidR="00A1" w:rsidRDefault="00B2">'
            '<w:pPr><w:jc w:val="center"/></w:pPr>'
            '<w:r><w:t>CÁC LƯU Ý:</w:t></w:r>'
            '</w:p>'
        )
        self.assertEqual(docx_text(data), 'CÁC LƯU Ý:\n')


if __name__ == '__main__':
    unittest.main()
