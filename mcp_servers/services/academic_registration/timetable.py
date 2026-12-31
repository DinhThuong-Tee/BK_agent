"""The school's semester timetable file ("THỜI KHÓA BIỂU KỲ 20261", .xlsx/.csv or rows pasted from
Excel) read by column name into class rows shared with class_table.

Columns used: Kỳ, Mã_lớp, Mã_lớp_kèm, Mã_HP, Tên_HP, Ghi_chú, Thứ, Thời_gian ("0920-1145"),
BĐ/KT (periods), Kíp (Sáng/Chiều), Tuần ("2-9,11-18"), Phòng, Cần_TN, SLĐK, SL_Max, Trạng_thái,
Loại_lớp, Mã_QL. One spreadsheet row is one meeting; rows with the same Mã_lớp form one class.
"""
from __future__ import annotations

import csv
import io
import re
import zipfile
from collections import Counter
from pathlib import Path
from uuid import uuid4
from xml.etree import ElementTree

from app.core.routing_text import fold
from app.core.files import put_in_place
from app.core.paths import HOME

FOLDER = HOME / "data" / "tkb"
# How the student gives the app a timetable file. No answer names FOLDER: the student never has to open the app's own
# folders; the chat upload puts the file there (save_upload).
SEND_FILE = ("Bạn tải file TKB của kỳ (.xlsx hoặc .csv) từ trang của Trường rồi gửi vào khung chat của BK-Agent (kéo thả file "
             "vào là được); mình đọc và giữ lại để tra cả những lần sau.")
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
WEEKDAYS = {"2": "T2", "3": "T3", "4": "T4", "5": "T5", "6": "T6", "7": "T7", "8": "CN", "cn": "CN"}
DAY_WORDS = {"hai": "2", "ba": "3", "tu": "4", "nam": "5", "sau": "6", "bay": "7", "chunhat": "cn"}
SESSIONS = {"sang": "S", "s": "S", "chieu": "C", "c": "C", "toi": "T", "t": "T"}
_cache: dict[str, tuple[float, list[dict]]] = {}
# Why a file could not be read at all (path → (mtime, reason)); unreadable_note tells the student, naming the file.
_errors: dict[str, tuple[float, str]] = {}
# A damaged or mislabelled file (not a zip, a part missing, broken XML, odd cells, a NUL byte in a .csv) raises one
# of these from read_file; it is an unreadable file, never a failed chat turn.
READ_ERRORS = (zipfile.BadZipFile, zipfile.LargeZipFile, KeyError, UnicodeDecodeError, ElementTree.ParseError,
               csv.Error, ValueError, IndexError, TypeError, AttributeError, StopIteration, EOFError, OSError)


def weekday_of(text):
    """"2", "T2", "Thứ 2", "Thứ hai", "Hai", "CN", "Chủ nhật" → T2…CN; None when unreadable."""
    folded = re.sub(r"^(thu|t)(?=\d|hai|ba|tu|nam|sau|bay)", "", key(text))
    return WEEKDAYS.get(DAY_WORDS.get(folded, folded))


def session_of(text, clock=None):
    """Kíp "S"/"Sáng"/"Buổi sáng" (C, T likewise); an empty or unknown cell falls back to the start hour."""
    session = SESSIONS.get(key(text).removeprefix("buoi"))
    if session or not clock:
        return session
    hour = int(clock[0][:2])
    return "S" if hour < 12 else "C" if hour < 18 else "T"


def weeks_of(text):
    """Tuần "2-9,11-18" (en dash, ";" and spaces around separators allowed) → week numbers; None when unreadable.
    Digits separated only by a space ("2 9") stay unreadable instead of becoming week 29."""
    text = re.sub(r"\s*([,\-])\s*", r"\1", text.replace("–", "-").replace("—", "-").replace(";", ",")).strip()
    if not re.fullmatch(r"[\d,\-]+", text):
        return None
    from mcp_servers.services.academic_registration.class_table import week_list
    return week_list(text)


def key(text):
    return re.sub(r"[^a-z0-9]", "", fold(str(text)))


def cell(value):
    text = "" if value is None else str(value).strip()
    return text[:-2] if re.fullmatch(r"\d+\.0", text) else text


def read_xlsx(data: bytes) -> list[list[str]]:
    """First worksheet as text rows, using only the standard library."""
    return next(_sheets(data))[2]


def read_sheets(data: bytes) -> list[tuple[str, list[list[str]]]]:
    """(name, text rows) of each worksheet that Excel shows, in the order of its tabs; the first one whatever its state."""
    return [(name, rows) for index, (name, shown, rows) in enumerate(_sheets(data)) if shown or index == 0]


def _sheets(data: bytes):
    """(name, shown, rows) of each worksheet, read one at a time: a timetable's reader stops after the first."""
    with zipfile.ZipFile(io.BytesIO(data)) as book:
        shared = []
        if "xl/sharedStrings.xml" in book.namelist():
            root = ElementTree.fromstring(book.read("xl/sharedStrings.xml"))
            shared = ["".join(node.text or "" for node in item.iter(f"{{{NS['m']}}}t")) for item in root.findall("m:si", NS)]
        workbook = ElementTree.fromstring(book.read("xl/workbook.xml"))
        rels = {rel.get("Id"): rel for rel in ElementTree.fromstring(book.read("xl/_rels/workbook.xml.rels"))}
        for index, sheet in enumerate(workbook.findall("m:sheets/m:sheet", NS)):
            rel = rels[sheet.get(REL)]
            if index and not (rel.get("Type") or "/worksheet").endswith("/worksheet"):  # a chart or macro sheet
                continue
            root = ElementTree.fromstring(book.read("xl/" + rel.get("Target").lstrip("/").removeprefix("xl/")))
            yield sheet.get("name") or "", sheet.get("state", "visible") == "visible", _sheet_rows(root, shared)


def _sheet_rows(sheet, shared: list[str]) -> list[list[str]]:
    rows = []
    for row in sheet.iter(f"{{{NS['m']}}}row"):
        values = {}
        for item in row.findall("m:c", NS):
            letters = re.match(r"[A-Z]+", item.get("r", "A"))[0]
            column = 0
            for letter in letters:
                column = column * 26 + ord(letter) - 64
            kind, value = item.get("t"), item.find("m:v", NS)
            if kind == "s" and value is not None:
                text = shared[int(value.text)]
            elif kind == "inlineStr":
                text = "".join(node.text or "" for node in item.iter(f"{{{NS['m']}}}t"))
            else:
                text = value.text if value is not None else ""
                if kind in (None, "n") and re.fullmatch(r"-?\d+\.\d{12,}", text or ""):  # 8.1999999999999993: Excel shows 8.2
                    text = f"{float(text):.15g}"
            values[column - 1] = cell(text)
        rows.append([values.get(index, "") for index in range(max(values, default=-1) + 1)])
    return rows


def read_text(text: str) -> list[list[str]]:
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return []
    sample = "\n".join(lines[:20])
    delimiter = "\t" if "\t" in sample else ";" if sample.count(";") > sample.count(",") else ","
    return [[cell(value) for value in row] for row in csv.reader(lines, delimiter=delimiter)]


def rows_from_table(table: list[list[str]]) -> list[dict]:
    """Class rows from a sheet whose header has Mã_lớp and Mã_HP; [] when there is no such header."""
    header_index = next((index for index, row in enumerate(table[:30])
                         if {"malop", "mahp"} <= {key(value) for value in row}), None)
    if header_index is None:
        return []
    columns = {key(value): position for position, value in enumerate(table[header_index]) if value}
    get = lambda row, name: row[columns[name]].strip() if name in columns and columns[name] < len(row) else ""
    classes = {}
    for row in table[header_index + 1:]:
        code = get(row, "malop")
        if not re.fullmatch(r"\d{5,7}", code):
            continue
        entry = classes.setdefault(code, {
            "class_code": code, "course_code": get(row, "mahp").upper() or None, "title": get(row, "tenhp") or None,
            "kind": re.sub(r"\s+", "", get(row, "loailop")).upper() or None, "companion": get(row, "malopkem") or None,
            "needs_tn": key(get(row, "cantn")) not in {"", "null", "khong", "0"}, "note": get(row, "ghichu") or None,
            "program": get(row, "maql") or None, "status": get(row, "trangthai") or None, "term": get(row, "ky") or None,
            "meetings": []})
        if get(row, "sldk").isdigit() and get(row, "slmax").isdigit():
            entry["registered"], entry["capacity"] = int(get(row, "sldk")), int(get(row, "slmax"))
        # An unreadable cell is reported on the class (shown with the selection), never guessed silently (review F134–F137).
        note = lambda text, entry=entry: entry.setdefault("issues", []).append(text)
        weekday = weekday_of(get(row, "thu"))
        if not weekday:
            if get(row, "thu"):
                note(f"ô Thứ “{get(row, 'thu')}” không đọc được nên buổi này không được kiểm tra trùng lịch")
            continue
        meeting = {"weekday": weekday}
        if get(row, "bd").isdigit() and get(row, "kt").isdigit():
            first, last = int(get(row, "bd")), int(get(row, "kt"))
            # Lab (TN) rows of the 20262 file hold the clock there ("645", "0915"), not tiết 1-14: as periods they
            # never clashed with a lecture's "2-3" (2026-12-24). Thời_gian has the same clock, read below.
            if 1 <= first <= last <= 14:
                meeting["periods"] = [first, last]
        clock = re.fullmatch(r"(\d{2})(\d{2})\s*-\s*(\d{2})(\d{2})", get(row, "thoigian"))
        if clock:
            meeting["clock"] = [f"{clock[1]}:{clock[2]}", f"{clock[3]}:{clock[4]}"]
        meeting["session"] = session_of(get(row, "kip"), meeting.get("clock"))
        if not meeting["session"]:
            note(f"ô Kíp “{get(row, 'kip')}” ({weekday}) không rõ sáng/chiều/tối" if get(row, "kip")
                 else f"thiếu Kíp ({weekday}) nên không rõ sáng/chiều/tối")
        if get(row, "tuan"):
            weeks = weeks_of(get(row, "tuan"))
            if weeks:
                meeting["weeks"] = weeks
            else:
                meeting["weeks_unknown"] = True
                note(f"ô Tuần “{get(row, 'tuan')}” ({weekday}) không đọc được nên coi như học mọi tuần")
        if get(row, "phong"):
            meeting["room"] = get(row, "phong")
        entry["meetings"].append(meeting)
    return list(classes.values())


def parse_text(text: str) -> list[dict]:
    return rows_from_table(read_text(text or ""))


def read_file(path: Path) -> list[dict]:
    data = path.read_bytes()
    if path.suffix.lower() == ".xlsx":
        return rows_from_table(read_xlsx(data))
    for encoding in ("utf-8-sig", "cp1258"):
        try:
            return parse_text(data.decode(encoding))
        except UnicodeDecodeError:
            continue
    return []


def rows_term(rows: list[dict]) -> str | None:
    """The semester in the Kỳ column (most common value)."""
    terms = Counter(_digits(row.get("term")) for row in rows if _digits(row.get("term")))
    return terms.most_common(1)[0][0] if terms else None


def save_upload(filename: str, data: bytes, rows: list[dict], folder: Path | None = None) -> Path:
    """Keep a timetable the student sent in chat as the newest file of its term, for load() here and in the MCP server.

    The term goes into the name, so "tkb.xlsx" of a new term does not replace the one of the last term; the same file
    sent again for the same term does. Raises OSError when it cannot be written (the old copy is open in Excel)."""
    folder = folder or FOLDER
    given = Path(filename)
    stem = re.sub(r"[^\w\- ]+", "_", given.stem).strip(" _")[:100] or "TKB"
    term = rows_term(rows)
    if term and term not in stem:
        stem += f"_{term}"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (stem + given.suffix.lower())
    partial = folder / f"{path.name}.{uuid4().hex}.part"  # not a name _files lists: never read half written
    try:
        partial.write_bytes(data)
        put_in_place(partial, path)
    finally:
        partial.unlink(missing_ok=True)
    return path


def _files(folder: Path) -> list[Path]:
    """Timetable files, newest first."""
    return sorted((path for path in folder.glob("*") if path.suffix.lower() in {".xlsx", ".csv"} and not path.name.startswith("~$")),
                  key=lambda path: path.stat().st_mtime, reverse=True) if folder.is_dir() else []


def read_error(exc: Exception) -> str:
    """The reason shown for a file read_file could not read."""
    if isinstance(exc, (zipfile.BadZipFile, zipfile.LargeZipFile, EOFError)):
        return "tệp không phải .xlsx hợp lệ hoặc đã hỏng"
    if isinstance(exc, KeyError):
        return "tệp .xlsx thiếu phần cần thiết (sheet hoặc danh mục sheet)"
    if isinstance(exc, ElementTree.ParseError):
        return "nội dung XML trong tệp bị lỗi"
    if isinstance(exc, (UnicodeDecodeError, csv.Error)):
        return "không đọc được chữ trong tệp (mã hóa hoặc ký tự lạ)"
    if isinstance(exc, OSError):
        return "không mở được tệp"
    return "cấu trúc tệp khác thời khóa biểu của Trường"


def _rows(path: Path) -> list[dict]:
    try:
        stamp = path.stat().st_mtime
    except OSError:
        return []
    cached = _cache.get(str(path))
    if not cached or cached[0] != stamp:
        try:
            rows = read_file(path)
            _errors.pop(str(path), None)
        except READ_ERRORS as exc:
            rows = []
            _errors[str(path)] = (stamp, read_error(exc))
        _cache[str(path)] = cached = (stamp, rows)
    return cached[1]


def file_error(path: Path) -> str | None:
    """Why ``path`` could not be read at all, or None (read, or not tried yet)."""
    _rows(path)
    return (_errors.get(str(path)) or (None, None))[1]


def _digits(semester) -> str:
    return re.sub(r"\D", "", str(semester or ""))


def file_term(path: Path) -> str | None:
    """The semester of a file: its Kỳ column (most common value), else a 20xxy code in its name."""
    if term := rows_term(_rows(path)):
        return term
    named = re.search(r"(?<!\d)(20\d{3})(?!\d)", path.stem)
    return named[1] if named else None


def load(folder: Path | None = None, semester: str | None = None) -> tuple[list[dict], str | None]:
    """Classes of the semester asked (the newest file of that semester), or of the newest file when none is asked.

    Files are cached until they change. A semester with no file gives no rows: using another semester's timetable
    would check seats and clashes against the wrong classes (plan item R3); ``missing_term_note`` explains it."""
    folder = folder or FOLDER
    files = _files(folder)
    if not files:
        return [], None
    if _digits(semester):
        path = next((path for path in files if file_term(path) == _digits(semester)), None)
        return (_rows(path), path.name) if path else ([], None)
    return _rows(files[0]), files[0].name


def unreadable_note(semester: str | None = None, folder: Path | None = None) -> str | None:
    """Why a timetable file that is there gave no class: before, the student was told to add a file that existed
    (skills review #42). Also names .xls files, which are not read."""
    folder = folder or FOLDER
    rows, name = load(folder, semester)
    notes = []
    error = file_error(folder / name) if name and not rows else None
    if error:
        notes.append(f"File thời khóa biểu {name} không đọc được ({error}). Bạn tải lại file của kỳ, hoặc mở bằng "
                     "Excel rồi lưu lại thành .xlsx, và gửi vào khung chat nhé.")
    elif name and not rows:
        notes.append(f"File thời khóa biểu {name} không đọc được lớp nào: cần dòng tiêu đề có cột Mã_lớp và Mã_HP "
                     "ở sheet đầu tiên.")
    old = sorted(path.name for path in folder.glob("*.xls")) if folder.is_dir() else []
    if old:
        notes.append("Tệp .xls chưa đọc được (" + ", ".join(old) + "); bạn mở bằng Excel, lưu lại thành .xlsx rồi gửi vào khung chat nhé.")
    return " ".join(notes) or None


def missing_term_note(semester: str | None, folder: Path | None = None) -> str | None:
    """Why the timetable of ``semester`` is not used, when data/tkb/ holds only other semesters."""
    folder = folder or FOLDER
    files = _files(folder)
    if not _digits(semester) or not files or any(file_term(path) == _digits(semester) for path in files):
        return None
    others = sorted({term for term in map(file_term, files) if term})
    return (f"Chưa có thời khóa biểu kỳ {semester}" + (f" (đang có kỳ {', '.join(others)})" if others else "")
            + "; mình chỉ dùng bảng lớp bạn dán/chụp, không dùng thời khóa biểu của kỳ khác.")
