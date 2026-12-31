"""Remove personal data from user supplied text before external model calls.

The student's own name is not hidden (owner, 2026-12-03, so the agent's memory can keep a full name): a name the
student gives about themselves ("tôi là Đỗ Văn Thượng", "tên mình là …") stays, and so do the names in
``own_names`` (set for a chat turn from «Cá nhân hóa» and the memory's USER.md, ``memory.store.own_names``). Other
people's names (a lecturer, "họ tên: …" in a form, a contact) are still hidden.
"""
from __future__ import annotations

import re
from contextvars import ContextVar


REDACTED_EMAIL = "[email đã che]"  # what the model sees for an address (student_requests.agent_tools)
_EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?<!\w)(?:\+?84(?:[\s().-]*0)?|0)(?:[\s().-]*\d){9,10}(?!\w)")
_LONG_ID = re.compile(r"(?<!\w)\d{8,12}(?!\w)")
_CREDENTIAL = re.compile(
    r"(?i)\b(token|api[_ -]?key|secret|otp)"
    r"(\s*(?::|=|là|la|is)\s*)(\S+)"
)
# A password may contain spaces ("mật khẩu là hoa hong 99"): hide it up to the end of the line or a ";".
# Up to three words may name the account between the keyword and "là"/":" ("Mật khẩu Gmail là abc123",
# "mật khẩu tài khoản QLĐT: x"); before, those words let the password through both this rule and the chat refusal.
# A question about passwords ("mật khẩu mặc định là gì") is not a password.
_QUESTION_WORD = r"(?:gì|gi|bao nhiêu|bao nhieu|sao|thế nào|the nao|như thế nào|nhu the nao|ai|đâu|dau|mấy|may|gồm|gom)\b"
_PASSWORD = re.compile(
    r"(?i)\b((?:mật khẩu|mat khau|password|passwd)(?:\s+[^\s:=,;.?!]+){0,3}?)"
    r"(\s*[:=]\s*|\s+(?:là|la|is)\s+)"
    rf"(?!{_QUESTION_WORD})([^\n;]*[^\s;])")


def mentions_password(text: str) -> bool:
    """True when the text gives a password ("Mật khẩu Gmail là abc123"), not when it asks about one
    ("mật khẩu QLĐT là mã sinh viên đúng không?")."""
    return any(not match.group(3).rstrip().endswith("?") for match in _PASSWORD.finditer(text or ""))
def contains_secret(text: str) -> bool:
    """True when the text gives a password, an OTP, a token or an API key: never kept in the agent's memory."""
    text = text or ""
    return (mentions_password(text) or bool(_CREDENTIAL.search(text)) or bool(_BARE_TOKEN.search(text)))


_BARE_TOKEN = re.compile(r"(?<!\w)(?:\d{5,20}:[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9_]{12,})(?!\w)")
_NAMED_CONTACT = re.compile(r"(?i)(chuyên viên|người liên hệ)\s+[^,.;|\n)]+")
_SURNAMES = (
    "Nguyễn|Trần|Lê|Phạm|Hoàng|Huỳnh|Phan|Vũ|Võ|Đặng|Bùi|Đỗ|Hồ|Ngô|Dương|Trịnh|Đinh|Lương|Đoàn|Trương|Vương|"
    "Tạ|Tô|Kiều|Quách|Lưu|Tăng|Triệu|Phùng|Khổng|Hứa|Mạc|Nông|Chu|Lại|Lục|Nghiêm|Thân|Diệp|Đàm|Doãn|Khúc"
)  # place-name look-alikes (Hà, Giang, Cao, Thái, Lâm, Mai, Kim) stay out; the cued rule below covers them
# A capitalised word: an upper-case first letter, then lower-case letters. The ranges À-Ỵ / à-ỹ mix both cases
# (đ, ơ, ư lie inside À-Ỵ), so "Tô đẹp" or "2 đường đi" looked like names; the letters are listed by case instead.
_UPPER_LETTERS = "".join(char for char in map(chr, range(0xC0, 0x1EFA)) if char.isupper() and char.isalpha())
_LOWER_LETTERS = "".join(char for char in map(chr, range(0xDF, 0x1EFA)) if char.islower() and char.isalpha())
_NAME_WORD = rf"[A-Z{_UPPER_LETTERS}][a-z{_LOWER_LETTERS}]+"
_PERSON_NAME = re.compile(rf"\b(?:{_SURNAMES})(?:\s+{_NAME_WORD}){{1,4}}\b")
# Places of the school named after a person: with the place word before it the name is not somebody's ("họp ở thư viện
# Tạ Quang Bửu"). Without this an email the agent drafted read "thư viện [tên đã che]" (2026-12-22). An address ("ngõ 5
# Tạ Quang Bửu") and the name alone are still hidden.
_SCHOOL_PLACE = re.compile(r"(?i)(?<!\w)(?:thư\s+viện\s+tạ\s+quang\s+bửu|cổng\s+trần\s+đại\s+nghĩa)(?!\w)")
# "em là Hà Thu Trang", "tên mình là trịnh văn hùng", "họ tên: Mai Anh": the cue marks a name of any surname,
# or a known surname in lower case. The cue itself stays so the model still reads the sentence.
_CUED_NAME = re.compile(
    r"(?i:(\b(?:(?:em|tôi|mình|tớ|con|cháu)\s+(?:tên\s+)?là|tên\s+(?:của\s+)?(?:em|tôi|mình|tớ)?\s*(?:là|:)"
    r"|họ\s+(?:và\s+)?tên\s*(?:là|:)?)\s+))"
    rf"(?:{_NAME_WORD}(?:\s+{_NAME_WORD}){{1,4}}|(?i:{_SURNAMES})(?:\s+[a-zà-ỹđ]+){{1,3}})\b"
)
# Printed documents (a transcript, a form) write names in capitals: "Sinh viên NGUYỄN VĂN AN".
_UPPER_NAME_WORD = r"[A-ZÀ-ỴĐ]{1,7}"
_PERSON_NAME_UPPER = re.compile(rf"\b(?:{_SURNAMES.upper()})(?:\s+{_UPPER_NAME_WORD}){{1,4}}\b")
# "chị Mai Anh", "thầy Hà Văn Long": a form of address before two to four capitalised words names a person whatever
# the surname. "bạn"/"em" stay out ("các bạn Bách Khoa"), and one word is not enough ("học Anh văn" has no cue anyway).
_ADDRESSED_NAME = re.compile(rf"\b(thầy|cô|chị|anh|ông|bà)\s+{_NAME_WORD}(?:\s+{_NAME_WORD}){{1,3}}\b")
# One capitalised word after a form of address is a name too: "anh Hùng", "hỏi cô Lan", "bạn Hùng", "em Lan" and,
# unaccented, "thay Hung", "co Lan". "các bạn Bách Khoa" stays: a second capitalised word makes it a place. The form is in lower case,
# or capitalised where a sentence or clause starts ("Thầy Hùng dạy…"), so "phố Bà Triệu", "Hai Bà Trưng" stay.
# Titles and places after the form are not names ("cô Giáo", "Thầy Hiệu trưởng", "Thầy Cô", "Bà Rịa", "Cô Tô"),
# and capitalised "Anh" before "Văn"/"Quốc"/"Ngữ" is the subject or the country.
_NOT_A_GIVEN_NAME = (r"(?:Hiệu|Trưởng|Phó|Giáo|Chủ|Bí|Cố|Trợ|Rịa|Đen|Nà|Tô|Quốc|Ngữ|Thầy|Cô|Chị|Anh|Ông|Bà|Em|Bạn)"
                     r"(?![a-zà-ỹđ])")
_ADDRESSED_ONE_NAME = re.compile(
    rf"(?:\b(?P<low>thầy|cô|chị|anh|ông|bà|bạn|em|thay|co)|(?P<cap>(?:^|(?<=[.!?;:,\n(])\s*)"
    r"(?:Thầy|Cô|Chị|Ông|Bà|Anh(?!\s+(?:Văn|Quốc|Ngữ)\b))))"
    rf"\s+(?!{_NOT_A_GIVEN_NAME}){_NAME_WORD}\b(?!\s+{_NAME_WORD})", re.M)
# A date of birth after its cue: "ngày sinh 27/04/2004", "sinh ngày: 27-4-2004", "DOB 2004-04-27".
_BIRTH_DATE = re.compile(r"(?i)\b(ngày\s+sinh|ngay\s+sinh|sinh\s+ngày|sinh\s+ngay|dob|date\s+of\s+birth)(\s*[:\-]?\s*)"
                         r"(\d{1,4}[/.\-]\d{1,2}[/.\-]\d{1,4})")
# A name typed without diacritics after a clear cue: "thầy nguyen van an", "họ tên: tran thi binh". The cue must be
# written with its diacritics (or be "ho ten:" / "gv:" with a colon): unaccented "thay" / "co" are ordinary words
# ("thay do an" is "thay đồ án", "co le" is "có lẽ"), so they are not cues.
_FOLDED_SURNAMES = ("nguyen|tran|le|pham|hoang|huynh|phan|vu|vo|dang|bui|do|ho|ngo|duong|trinh|dinh|luong|doan|truong|"
                    "vuong|ta|to|kieu|quach|luu|tang|trieu|phung|khong|hua|mac|nong|chu|lai|luc|nghiem|than|diep|dam|khuc")
_UNACCENTED_NAME = re.compile(
    r"(?i)\b(thầy|cô|giảng\s+viên|họ\s+(?:và\s+)?tên\s*:?|ho\s+(?:va\s+)?ten\s*:|gv\s*:)\s+"
    rf"(?:{_FOLDED_SURNAMES})(?:\s+[a-z]+){{1,3}}\b(?![À-ỹđĐ])")
# After unaccented "thay"/"co" only a whole name counts: surname, one or two middle names from the usual ones, then
# a given name that is not an everyday word. "thay nguyen van an" is hidden; "thay do an" (thay đồ án), "co le thi
# minh nen" (có lẽ thì mình nên), "co le anh nen" and "thay le phi" are not: the word after the middle name is an
# everyday one.
_FOLDED_MIDDLE = "van|thi|duc|huu|ngoc|xuan|thanh|quang|cong|trung|tien|kim|bao|gia|hong|manh|quoc|tuan|thu|phuong|minh|anh"
_FOLDED_EVERYDAY = ("la|thi|minh|nen|se|da|dang|co|khong|duoc|lam|di|ve|roi|ma|va|cho|voi|hoc|nay|do|em|ban|toi|"
                    "cung|chi|phai|moi|can|biet|hay|nhe|a|oi|thay|bao|noi|hoi|day|mon|lop|ky|nam")
_THAY_CO_NAME = re.compile(
    rf"(?i)\b(thay|co)\s+(?:{_FOLDED_SURNAMES})(?:\s+(?:{_FOLDED_MIDDLE})){{1,2}}\s+(?!(?:{_FOLDED_EVERYDAY})\b)[a-z]+\b"
    r"(?![À-ỹđĐ])")
# A home address after its cue and a ":" or "là": "Địa chỉ: số 12 ngõ 5 Tạ Quang Bửu", "quê quán là Nam Định". A
# question ("địa chỉ phòng Đào tạo ở đâu?", "địa chỉ là gì") and an e-mail or web address are not one.
_ADDRESS = re.compile(
    r"(?i)\b(địa\s+chỉ(?:\s+(?:nhà|thường\s+trú|tạm\s+trú|liên\s+hệ))?(?:\s+(?:của\s+)?(?:em|mình|tôi|tớ))?|dia\s+chi(?:\s+(?:nha|"
    r"thuong\s+tru|tam\s+tru|lien\s+he))?|nơi\s+ở(?:\s+hiện\s+(?:tại|nay))?|noi\s+o|chỗ\s+ở|quê\s+quán|que\s+quan|"
    r"hộ\s+khẩu|ho\s+khau)(\s*:\s*|\s+(?:là|la)\s+)"
    r"(?!(?:email|e-mail|mail|web|website|gì|gi|đâu|dau|ở\s+đâu|o\s+dau)\b)([^\n;|?]*[^\s\n;|?])(?=\s*(?:$|[\n;|]))")
# A street address with no label: "số 12 ngõ 5 Tạ Quang Bửu, Hai Bà Trưng", "ở 45 Lê Thanh Nghị", "ngõ 12 phố Huế",
# "23 đường Giải Phóng". It starts with a house or lane number tied to a street word or to a capitalised street name,
# then runs over street words, numbers and capitalised words (commas and " - " between them). A count ("2 đường
# đi"), "năm 2 Bách Khoa", "phòng 203 nhà C1" and the school's own address ("số 1 Đại Cồ Việt") are not one.
_STREET_WORD = r"(?i:ngõ|ngách|hẻm|kiệt|đường|phố|ngo|ngach|hem|kiet|duong|pho)(?![\wà-ỹđ])"
_AREA_WORD = (r"(?i:số|ngõ|ngách|hẻm|kiệt|đường|phố|phường|quận|huyện|thị\s+xã|thành\s+phố|tp\.?|tỉnh|xã|thôn|xóm|tổ|"
              r"khu|ấp|so|ngo|ngach|hem|kiet|duong|pho|phuong|quan|huyen|tinh)(?![\wà-ỹđ])")
_HOUSE_NUMBER = r"(?<![\w/-])\d+[A-Za-z]?(?:/\d+)*(?![\w/-])"
_STREET_ADDRESS = re.compile(
    rf"(?:(?i:số|so)\s+(?!1\s+Đại\s+Cồ\s+Việt){_HOUSE_NUMBER}(?=\s+(?:{_STREET_WORD}|{_NAME_WORD}\s+{_NAME_WORD}))"
    rf"|{_HOUSE_NUMBER}\s+{_STREET_WORD}(?=\s+(?:\d|{_NAME_WORD}))"
    rf"|(?i:ngõ|ngách|hẻm|kiệt|ngo|ngach|hem|kiet)\s+{_HOUSE_NUMBER}"
    rf"|(?:(?<=\bở\s)|(?<=\btại\s)|(?<=\bo\s)|(?<=\btai\s)){_HOUSE_NUMBER}(?=\s+{_NAME_WORD}\s+{_NAME_WORD}))"
    rf"(?:(?:\s*,\s*|\s+-\s+|\s+)(?:{_AREA_WORD}|{_HOUSE_NUMBER}|{_NAME_WORD}))*")
# A given name on its own, from a list of common ones: "hôm qua Lan nhắn em", "đi cùng Mai và Hương", and at the
# start of a sentence before a verb, "Hùng bảo em …". A capitalised word inside a sentence is a proper noun, so the
# list leaves out names that are also course, place or office words ("An toàn", "Khoa học", "Phương pháp", "Trung
# tâm", "Thành phố", "Đức", "Việt", "Anh"). The word before must be lower case and not a place word ("miền Nam",
# "người Hà Giang"), and no capitalised word may follow ("đi Hà Nội"). "Mai" opens a sentence as "tomorrow".
_GIVEN_NAMES = ("Hùng|Lan|Hoa|Mai|Hương|Linh|Trang|Hà|Nam|Minh|Tuấn|Dũng|Hải|Hiếu|Huy|Hoàng|Long|Phong|Quân|Sơn|"
                "Thắng|Tùng|Khánh|Phúc|Vinh|Ngọc|Thảo|Thủy|Trâm|Uyên|Vy|Yến|Nhung|Nga|Oanh|Quỳnh|Tâm|Thư|Vân|Hằng|"
                "Hiền|Huyền|Giang|Duyên|Cường|Đạt|Hưng|Kiên|Lộc|Mạnh|Tú|Thịnh|Thượng|Nhi|My|Loan|Tuyết")
_PLACE_BEFORE = ("miền|phía|hướng|tiếng|nước|người|đất|thành|phố|đường|quận|huyện|tỉnh|xã|phường|trường|lớp|khoa|viện|"
                 "môn|ngành|ngõ|hẻm|cầu|chợ|sông|núi|hồ|làng|ở|tại|từ|về|đến|tới|ra|vào|đi|bến|ga|sân|nhà|khu|tòa|"
                 "phòng|hội|đội|giải|ngày|mùa|vùng|biển|đảo|chùa|đền|quê|thôn|xóm|ấp|kỳ|khóa|bằng|bổng|chuyên")
_NAME_VERB = ("bảo|nói|hỏi|nhắn|gửi|kể|rủ|cho|đã|vừa|mới|với|và|cũng|đang|sẽ|chưa|muốn|nhờ|gọi|ơi|chỉ|giúp|"
              "dặn|báo|mượn|trả|xin|biết|thấy|ạ")
_LONE_NAME = re.compile(
    rf"(?:(?P<start>^|(?<=[.!?;:,\n(])\s*)(?!Mai\b)(?:{_GIVEN_NAMES})(?=\s+(?:{_NAME_VERB})(?![\w]))"
    rf"|(?P<pre>(?<![\w])(?!(?:{_PLACE_BEFORE})(?![\w]))[a-z{_LOWER_LETTERS}]+\s+)(?:{_GIVEN_NAMES}))"
    rf"(?![\w])(?!\s+{_NAME_WORD})", re.M)
# A home address with no number, given about the student's own home: "nhà em ở phố Huế", "nhà em ở Hai Bà Trưng",
# "mình sống ở phường Bách Khoa, quận Hai Bà Trưng", "quê em ở Nam Định". It needs the first-person cue and, after
# "em ở" / "mình sống ở", a street or area word, so "em ở Hà Nội", "em ở ký túc xá" and "em ở miền Nam" stay.
_HOME_CUE = (r"(?:(?:nhà|phòng\s+trọ)\s+(?:của\s+)?(?:em|mình|tôi|tớ)\s+(?:ở|tại)|(?:em|mình|tôi|tớ)\s+(?:đang\s+)?"
             r"(?:sống|trọ|ở\s+trọ|thuê\s+nhà|thuê\s+trọ)\s+(?:ở|tại)|(?:em|mình|tôi|tớ)\s+ở)")
_HOME_AREA = (r"(?i:ngõ|ngách|hẻm|kiệt|đường|phố|phường|quận|huyện|thị\s+xã|thành\s+phố|tỉnh|xã|thôn|xóm|tổ|khu|ấp)"
              r"(?![\wà-ỹđ])")
_HOME_ADDRESS = re.compile(
    rf"(?P<cue>\b(?:{_HOME_CUE}\s+(?={_HOME_AREA}\s+(?:\d|{_NAME_WORD}))|(?:quê|nhà|phòng\s+trọ)\s+(?:của\s+)?"
    rf"(?:em|mình|tôi|tớ)\s+(?:ở|tại)\s+(?={_NAME_WORD})))(?:{_AREA_WORD}|{_HOUSE_NUMBER}|{_NAME_WORD})"
    rf"(?:(?:\s*,\s*|\s+-\s+|\s+)(?:{_AREA_WORD}|{_HOUSE_NUMBER}|{_NAME_WORD}))*")
# A street or ward after "ở"/"tại" with no house number and no "nhà em": "ở phố Huế", "gặp nhau tại đường Giải
# Phóng". The clause must not be about an office or a public place ("trường ở phường Bách Khoa", "Trung tâm ở đường
# Giải Phóng"); _redact_free_text checks the words before it with _PUBLIC_PLACE.
_STREET_AFTER_AT = re.compile(
    rf"(?P<cue>\b(?:ở|tại)\s+)(?={_HOME_AREA}\s+{_NAME_WORD})(?:{_AREA_WORD})"
    rf"(?:(?:\s*,\s*|\s+-\s+|\s+)(?:{_AREA_WORD}|{_HOUSE_NUMBER}|{_NAME_WORD}))*")
_PUBLIC_PLACE = re.compile(
    r"(?i)(?<![\w])(?:trường|phòng|thư\s+viện|khoa|viện|văn\s+phòng|trung\s+tâm|ký\s+túc\s+xá|ktx|cơ\s+sở|hội\s+trường|"
    r"ban|bệnh\s+viện|ngân\s+hàng|công\s+ty|cửa\s+hàng|quán|siêu\s+thị|chợ|sân|bến|ga|tòa|nhà\s+[A-Z]\w*|đại\s+học|"
    r"bộ|sở|ủy\s+ban|bưu\s+điện|công\s+an)(?![\w])")


def _street_after_at(match: re.Match) -> str:
    clause = re.split(r"[.!?;\n]", match.string[:match.start()])[-1]
    return match.group(0) if _PUBLIC_PLACE.search(clause) else match.group("cue") + "[địa chỉ đã che]"


# The same written without diacritics: "so 12 ngo 5 ta quang buu", "23 duong giai phong, hai ba trung", "nha em o
# pho hue". Unaccented words cannot be told apart by case, so it runs on to the first everyday word ("nhe", "a",
# "gan", …). A count ("co 2 duong di") and "so 12 cau hoi" are not one.
_FOLDED_STOP = ("nhe|nha|a|ah|nhi|roi|khong|ko|va|ma|thi|la|de|cho|em|minh|toi|ban|day|nay|duoc|gan|canh|doi|dien|"
                "sau|truoc|trong|ngoai|giup|voi|cua|nen|can|muon|o|tai|tu|den|di|nhung|hay|khac|nao|dau|gi")
_FOLDED_STREET = r"(?:ngo|ngach|hem|kiet|duong|pho)"
_FOLDED_TAIL = rf"(?:\s*,\s*|\s+)(?!(?:{_FOLDED_STOP})\b)[a-z0-9/]+\b(?![^\x00-\x7f])"
_FOLDED_HOME_CUE = (r"(?:(?:nha|phong\s+tro)\s+(?:cua\s+)?(?:em|minh|toi|to)\s+(?:o|tai)|(?:em|minh|toi|to)\s+"
                    r"(?:dang\s+)?(?:song|tro|thue\s+nha|thue\s+tro)\s+(?:o|tai))\s+")
_FOLDED_ADDRESS = re.compile(
    rf"(?i)(?P<cue>\b{_FOLDED_HOME_CUE})?(?<![\w/-])(?:"
    rf"(?:so\s+\d+[a-z]?(?:/\d+)*\s+{_FOLDED_STREET}\b|(?:ngo|ngach|hem|kiet)\s+\d+(?:/\d+)*)(?:{_FOLDED_TAIL})*"
    rf"|(?:\d+[a-z]?(?:/\d+)*\s+{_FOLDED_STREET}\b|(?<=\so\s)(?:pho|duong|phuong|quan|ngo|hem)\b)(?:{_FOLDED_TAIL})+)"
    r"(?![^\x00-\x7f])")
# Unaccented home without a street word: "nha em o hai ba trung", "que minh o nam dinh". The words run to the
# first everyday word; "nha em o xa truong" / "gan truong" (xa, gần) start with one and stay.
_FOLDED_HOME = re.compile(
    rf"(?i)(?P<cue>\b(?:nha|phong\s+tro|que)\s+(?:cua\s+)?(?:em|minh|toi|to)\s+(?:o|tai)\s+)"
    rf"(?!(?:{_FOLDED_STOP}|xa|ky|ki|ktx|truong)\b)[a-z0-9/]+\b(?![^\x00-\x7f])(?:{_FOLDED_TAIL})*(?![^\x00-\x7f])")
# An unaccented full name with no cue: "nguyen van an lop em", "em hoi tran thi binh roi". Only surnames that are not
# everyday words when unaccented (not "do" đô/đỗ, "le" lẽ, "dang" đang, "lai" lại, "doan" đoạn, "truong" trường), a
# middle name, then a given name that is not an everyday word ("tran thi dau" is trận thi đấu).
_FOLDED_PLAIN_SURNAMES = "nguyen|tran|pham|hoang|huynh|bui|trinh|vuong|kieu|quach|trieu|phung|nghiem"
_FOLDED_FULL_NAME = re.compile(
    rf"(?i)(?<![\w])(?:{_FOLDED_PLAIN_SURNAMES})(?:\s+(?:{_FOLDED_MIDDLE})){{1,2}}\s+"
    rf"(?!(?:{_FOLDED_EVERYDAY}|dau|lai|hoa)\b)[a-z]+\b(?![^\x00-\x7f])")
# An unaccented given name before a verb of talking: "hung bao em", "hom qua hoa nhan em". Only names that are not
# everyday words ("minh" mình, "mai" mai, "dung" đừng, "phong" phòng, "lan" lần, "huong" hướng are left out), and
# "dan" (dặn) is not a verb here: "huong dan" is hướng dẫn.
_FOLDED_GIVEN = ("hung|hoa|linh|trang|tuan|hieu|hoang|son|tung|khanh|phuc|vinh|ngoc|thao|thuy|tram|uyen|vy|"
                 "yen|nhung|oanh|quynh|huyen|giang|duyen|cuong|manh|thinh")
_FOLDED_TALK = "bao|noi|hoi|nhan|ru|nho|goi|muon|xin|ke|nhac"
_FOLDED_LONE_NAME = re.compile(
    rf"(?i)(?:(?P<start>^|(?<=[.!?;:,\n(])\s*)|(?P<pre>(?<![\w])[a-z]+\s+))"
    rf"(?:{_FOLDED_GIVEN})(?=\s+(?:{_FOLDED_TALK})\b(?![^\x00-\x7f]))", re.M)
# Any capitalised word before a verb of talking, where it opens a sentence or follows a lower-case word: "Khoa bảo
# em …", "hôm qua Đông nhắn em". Pronouns, kin, offices and time words are not names ("Em bảo", "Mẹ bảo", "Trường
# bảo", "Mọi người bảo"); "Phòng Đào tạo nhắn" has a capitalised word after it, so it is not one word.
_NOT_A_SPEAKER = ("Em|Mình|Tôi|Tớ|Bạn|Anh|Chị|Thầy|Cô|Ông|Bà|Con|Cháu|Ai|Người|Họ|Nó|Cậu|Mẹ|Bố|Ba|Má|Bác|Chú|Dì|"
                  "Trường|Phòng|Viện|Ban|Lớp|Nhà|Hệ|Web|App|Mọi|Cả|Bên|Chúng|Các|Có|Không|Đã|Vừa|Hôm|Mai|Sáng|Chiều|"
                  "Tối|Nay|Giờ|Sau|Trước|Khi|Nếu|Vì|Nên|Thì|Rồi|Vậy|Thế|Dạ|Vâng|Ừ|Chưa|Lúc|Hồi|Ngày|Tuần|Tháng|Năm|"
                  "Thứ|Bộ|Đoàn|Hội|Nhóm|Tổ|Hãy|Đừng|Cứ|Chỉ|Cũng|Admin|Ad|Shop|Google|Chatbot|Bot|Trợ|Quy|Điều|Luật|Đơn|Giấy|Phiếu|Mẫu|Thông|Văn")
_TALK = "bảo|nói|hỏi|nhắn|rủ|nhờ|gọi|dặn|kể|mượn|nhắc"  # not "xin": "Đơn xin …", "Giấy xin …"
_NAMED_SPEAKER = re.compile(
    rf"(?:(?P<start>^|(?<=[.!?;:,\n(])\s*)|(?P<pre>(?<![\w])(?!(?:{_PLACE_BEFORE})(?![\w]))[a-z{_LOWER_LETTERS}]+\s+))"
    rf"(?!(?:{_NOT_A_SPEAKER})(?![\w])){_NAME_WORD}(?=\s+(?:{_TALK})(?![\w]))", re.M)
# The student introducing themselves, first person only: the name after the cue is their own and is not hidden. The
# cue starts the message, a clause ("Chào bạn, tôi là …") or a line of a transcript ("[Sinh viên] mình là …"), so
# "bạn em là Nguyễn Văn An" (someone else) is hidden.
_SELF_NAME = re.compile(
    r"(?i:(?:^|[,.;:!?\n(\]]|\b(?:chào|dạ|vâng|ừ|à|hi|hello)\b)[\s,]*"
    r"(?:(?:em|tôi|mình|tớ|con|cháu)\s+(?:tên\s+)?là|tên\s+(?:của\s+)?(?:em|tôi|mình|tớ)\s*(?:là|:))\s+)"
    rf"(?P<name>{_NAME_WORD}(?:\s+{_NAME_WORD}){{0,4}}|(?i:{_SURNAMES})(?:\s+[a-zà-ỹđ]+){{1,3}})(?![\w])"
)  # one word is enough ("mình là Thượng"): the one-word name rules would hide it otherwise
# The student's own names for this turn (chat_api.begin_memory): kept as written wherever they appear.
own_names: ContextVar[tuple[str, ...]] = ContextVar("pii_own_names", default=())


# Event, draft and task IDs the app generates. A segment of only digits ("…-8000-315713341214", about 1 UUID in
# 40) would match _LONG_ID; the model then copied the masked ID back and a "move that event" request failed.
_UUID = re.compile(r"(?<![0-9A-Fa-f-])([0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12})(?![0-9A-Fa-f-])")


def person_names(text: str) -> list[str]:
    """Phrases the name rule would hide ("Trần Đại Nghĩa"), so a caller can keep the public ones."""
    return [match.group(0) for match in _PERSON_NAME.finditer(text or "")]


# "TS. Hoàng Minh Khuê", "PGS.TS Lê Văn B", "Giảng viên hướng dẫn: Trần Thị C", "GV: …". Not "thầy"/"cô" (a student writes
# them about anyone) and not a name in a table or after "họ tên": those stay hidden. On one line only: a column headed
# «GV» stands right above the first student's name.
_TITLED_NAME = re.compile(
    r"(?<!\w)(?:(?:GS|PGS|TSKH|TS|ThS|Th\.S|GVC|GVCC|GV|GVHD|Giáo sư|Phó giáo sư|Tiến sĩ|Thạc sĩ"
    r"|(?i:giảng viên)(?:[ \t]+(?:phụ trách|hướng dẫn|giảng dạy|chính|bộ môn))?(?:[ \t]+là)?)[ \t]*[.:]?[ \t]*)+"
    rf"(?P<name>{_NAME_WORD}(?:[ \t]+{_NAME_WORD}){{1,4}}|[{_UPPER_LETTERS}A-Z]{{2,}}(?:[ \t]+[{_UPPER_LETTERS}A-Z]{{2,}}){{1,4}})(?!\w)")


def titled_names(text: str) -> list[str]:
    """The names a document gives with an academic title, so a question about a course's lecturer can be answered (owner,
    2026-12-31; ``project_advisor.answer`` passes them as ``keep``)."""
    return list(dict.fromkeys(match.group("name") for match in _TITLED_NAME.finditer(text or "")))


def self_names(text: str) -> list[str]:
    """The names the student gives about themselves in ``text`` ("tôi là Đỗ Văn Thượng" → "Đỗ Văn Thượng")."""
    return [match.group("name") for match in _SELF_NAME.finditer(text or "")]


def cued_names(text: str) -> list[str]:
    """Every name after a cue ("họ tên: Hà Thu Trang"), for text known to be about the student (their USER.md)."""
    return [match.group(0)[len(match.group(1)):] for match in _CUED_NAME.finditer(text or "")]


def redact_user_text(text: str, keep=()) -> str:
    """Redact user text, including extracted attachments; corpus passages stay intact.

    ``keep``: phrases left as written, such as names the school's own documents use ("học bổng Trần Đại Nghĩa",
    "Thư viện Tạ Quang Bửu"), which are public and needed to find the answer (skills review #7). The student's own
    names (``own_names``, ``self_names``) are kept too."""
    text = text or ""
    names = {*own_names.get(), *self_names(text)}
    # In capitals too: "ĐỖ VĂN THƯỢNG" on the student's own transcript, "TƯ TƯỞNG HỒ CHÍ MINH" as a printed course name.
    wanted = {phrase for item in (*keep, *names) for phrase in (item, item.upper())}
    # Only phrases in this text: a part split off below holds none of them, so its own call goes straight on.
    phrases = sorted({phrase for phrase in wanted if phrase and phrase in text}, key=len, reverse=True)
    if phrases:
        pattern = re.compile("(" + "|".join(re.escape(phrase) for phrase in phrases) + ")")
        return "".join(part if index % 2 else redact_user_text(part) for index, part in enumerate(pattern.split(text)))
    # split() with a group keeps the UUIDs at the odd positions; they pass through unchanged.
    return "".join(part if index % 2 else _redact_free_text(part) for index, part in enumerate(_UUID.split(text)))


def _person(match: re.Match) -> str:
    place = any(found.start() < match.start() and match.end() == found.end()
                for found in _SCHOOL_PLACE.finditer(match.string))
    return match.group(0) if place else "[tên đã che]"


def _redact_free_text(text: str) -> str:
    text = _PASSWORD.sub(lambda match: match.group(1) + match.group(2) + "[bí mật đã che]", text)
    text = _CREDENTIAL.sub(lambda match: match.group(1) + match.group(2) + "[bí mật đã che]", text)
    text = _BARE_TOKEN.sub("[token đã che]", text)
    text = _EMAIL.sub(REDACTED_EMAIL, text)
    text = _PHONE.sub("[số điện thoại đã che]", text)
    text = _LONG_ID.sub("[mã định danh đã che]", text)
    text = _BIRTH_DATE.sub(lambda match: match.group(1) + match.group(2) + "[ngày sinh đã che]", text)
    text = _NAMED_CONTACT.sub(lambda match: match.group(1) + " [tên đã che]", text)
    text = _CUED_NAME.sub(lambda match: match.group(1) + "[tên đã che]", text)
    text = _ADDRESS.sub(lambda match: match.group(1) + match.group(2) + "[địa chỉ đã che]", text)
    # Before the name rules: "Tạ Quang Bửu" in an address would otherwise be taken for a name.
    text = _FOLDED_ADDRESS.sub(lambda match: (match.group("cue") or "") + "[địa chỉ đã che]", text)
    text = _STREET_ADDRESS.sub("[địa chỉ đã che]", text)
    text = _HOME_ADDRESS.sub(lambda match: match.group("cue") + "[địa chỉ đã che]", text)
    text = _STREET_AFTER_AT.sub(_street_after_at, text)
    text = _FOLDED_HOME.sub(lambda match: match.group("cue") + "[địa chỉ đã che]", text)
    text = _UNACCENTED_NAME.sub(lambda match: match.group(1) + " [tên đã che]", text)
    text = _THAY_CO_NAME.sub(lambda match: match.group(1) + " [tên đã che]", text)
    text = _ADDRESSED_NAME.sub(lambda match: match.group(1) + " [tên đã che]", text)
    text = _ADDRESSED_ONE_NAME.sub(lambda match: (match.group("low") or match.group("cap")) + " [tên đã che]", text)
    text = _LONE_NAME.sub(lambda match: (match.group("start") or match.group("pre") or "") + "[tên đã che]", text)
    text = _NAMED_SPEAKER.sub(lambda match: (match.group("start") or match.group("pre") or "") + "[tên đã che]", text)
    text = _FOLDED_FULL_NAME.sub("[tên đã che]", text)
    text = _FOLDED_LONE_NAME.sub(lambda match: (match.group("start") or match.group("pre") or "") + "[tên đã che]", text)
    text = _PERSON_NAME_UPPER.sub(_person, text)
    return _PERSON_NAME.sub(_person, text)


def redact_user_data(value):
    """Apply the same text rule to nested user supplied model payloads."""
    if isinstance(value, str):
        return redact_user_text(value)
    if isinstance(value, dict):
        return {key: redact_user_data(item) for key, item in value.items()}
    if isinstance(value, list):
        return [redact_user_data(item) for item in value]
    if isinstance(value, tuple):
        return tuple(redact_user_data(item) for item in value)
    return value
