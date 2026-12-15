"""Source guards for the React client in web/src (its behaviour is covered by vitest: cd web; npm test).

- Sending an email has one caller: the "Xác nhận gửi" button of MailSendBox, after the student reviewed the plan.
- Model output is never turned into HTML: no innerHTML / dangerouslySetInnerHTML anywhere in the client.
- No browser dialog (window.confirm / alert / prompt, titled "127.0.0.1:8000 says"): questions go through askConfirm
  and notices through showToast (web/src/layout/popup.ts).
- Every #id the stylesheets style exists in the markup (the port lost id="send" once, and the send button its look).
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCES = [path for path in (ROOT / "web" / "src").rglob("*.ts*") if ".test." not in path.name and not path.name.endswith(".d.ts")]  # generated types name paths, they call nothing


def test_only_the_mail_send_box_confirms_an_email():
    callers = sorted(path.relative_to(ROOT).as_posix() for path in SOURCES
                     if "/mail/confirm" in path.read_text(encoding="utf-8") or "mailConfirm(" in path.read_text(encoding="utf-8"))
    assert callers == ["web/src/api/studentRequests.ts", "web/src/cards/MailSendBox.tsx"]


def test_no_html_injection_points():
    assert SOURCES, "web/src is missing"
    offenders = [path.name for path in SOURCES
                 if "dangerouslySetInnerHTML" in (text := path.read_text(encoding="utf-8")) or ".innerHTML" in text]
    assert offenders == []


def test_no_browser_dialogs():
    native = re.compile(r"(?<![\w.])(?:window\.)?(?:confirm|alert|prompt)\(")
    offenders = sorted(path.relative_to(ROOT).as_posix() for path in SOURCES
                       if native.search(re.sub(r"^\s*(//|\*).*$", "", path.read_text(encoding="utf-8"), flags=re.M)))
    assert offenders == []


def test_every_styled_id_exists_in_the_markup():
    styles = [*(ROOT / "web" / "src").rglob("*.css")]
    selectors = {match for path in styles for match in re.findall(r"#([a-z][a-z0-9-]*)", path.read_text(encoding="utf-8"))
                 if not re.fullmatch(r"[0-9a-f]{3,8}", match)}
    markup = "".join(path.read_text(encoding="utf-8") for path in SOURCES if path.suffix == ".tsx")
    missing = sorted(name for name in selectors if f'id="{name}"' not in markup)
    assert missing == []
