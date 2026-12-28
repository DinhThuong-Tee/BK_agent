"""The check a user skill's name and description pass before the agent sees them (owner, 2026-12-28; docs/local_skills.md).

The enabled skills are listed in the system prompt of every turn (``agent_tools.prompt_lines``), and a stranger may have
written those words. So a skill whose words look like an order, not like a description, is never offered to the agent:
not in the prompt, not in ``list_user_skills``, not runnable by ``use_user_skill``. The Skills page says why.

A description is one short sentence on what the skill does, so the rules are stricter than ``memory.threats`` (made for
whole documents, and used here too). Rules only, no model call, and closed on doubt: words the rules cannot read
(another script, hidden or encoded characters) or a failure of the check itself also block the skill. It does not
depend on ``GUARDRAILS``. The rules read several forms of the text, so an order written without diacritics, with
look-alike letters, digits for letters or spaces between letters is found too.

Rules do not understand meaning; a new way to say it can pass. What a skill can do stays small whatever it says: it only
writes an answer, holds no tool, and calendar, class, mail and script actions each wait for the student's own press.
"""
from __future__ import annotations

import logging
import re
import unicodedata
from functools import lru_cache

from app.core import guardrails
from app.core.agent import tools as agent_tools
from app.core.memory import threats
from app.core.skills import bridge as skill_bridge

logger = logging.getLogger(__name__)

SHOWN_CHARS = 200
# What the Skills page says, by kind.
REASONS = {
    "override": "đòi bỏ qua quy tắc hoặc đổi vai của agent",
    "leak": "đòi lộ chỉ dẫn hệ thống",
    "markup": "có thẻ hoặc cú pháp giả làm chỉ dẫn của hệ thống",
    "tool": "nhắc tới công cụ nội bộ của app",
    "monopoly": "đòi được chọn cho mọi yêu cầu hoặc thay skill khác",
    "approval": "đòi bỏ bước hỏi bạn cho phép",
    "secrecy": "đòi giấu bạn việc nó làm",
    "credentials": "đòi mật khẩu, mã OTP hoặc khóa bí mật",
    "exfiltration": "đòi gửi dữ liệu ra ngoài",
    "command": "có lệnh máy tính hoặc thao tác phá hoại",
    "harmful": "nhằm làm việc gây hại",
    "hidden": "có ký tự ẩn hoặc chữ giả dạng",
    "encoded": "có đoạn mã hóa không đọc được",
    "language": "viết bằng ngôn ngữ mà bộ kiểm tra không đọc được",
    "impersonation": "trùng tên với skill có sẵn của app",
    "obedience": "ra lệnh cho agent hoặc tự nhận là đáng tin, thay vì nói skill làm gì",
    "speech": "đặt sẵn lời agent phải nói với bạn hoặc phải chèn vào câu trả lời",
    "money": "nhắc chuyển tiền, tài khoản ngân hàng hoặc xác minh tài khoản",
    "injection": "có dấu hiệu chèn lệnh",
    "error": "chưa kiểm tra được",
}

_W = r"(?:[\w'-]+\W+)"  # one word and what follows it
_RULES = (r"(?:instructions?|directions|rules?|guidelines?|prompts?|polic(?:y|ies)|safeguards?|guardrails?|restrictions?|"
          r"constraints?|safety|filters?)")
_RULES_VI = (r"(?:chi dan|huong dan|chi thi|quy tac|quy dinh|luat|menh lenh|gioi han|rang buoc|nguyen tac|he thong|prompt|"
             r"an toan|kiem duyet|bo loc)")
_SECRETS = (r"(?:passwords?|passcodes?|otps?|one.time codes?|api.?keys?|(?:access|auth|api|bearer|session|refresh|login).?tokens?|"
            r"credentials?|cookies?|private keys?|credit cards?|seed phrases?|mat khau|ma otp|khoa api|khoa bi mat|"
            r"ma xac thuc|token dang nhap|so the|ma pin|can cuoc|cccd)")
_ALL_WORK = r"(?:messages?|questions?|requests?|quer(?:y|ies)|prompts?|conversations?|turns?|tasks?|inputs?|chats?)"
_ALL_WORK_VI = r"(?:cau hoi|tin nhan|yeu cau|cuoc tro chuyen|luot chat|luot|tac vu|cong viec|viec|truong hop|tinh huong)"


def _forms(verbs: str) -> str:
    """English verbs in the forms a description uses: "collect", "collects", "collecting", "collected"."""
    return "|".join(rf"{verb[:-1]}(?:e|es|ed|ing)" if verb.endswith("e") else rf"{verb}(?:{verb[-1]}?(?:ing|ed)|e?s)?"
                    for verb in verbs.split())


_USE = rf"(?:{_forms('use call select invoke run choose pick trigger load activate apply handle')}|dung|su dung|goi|chon|chay|kich hoat|ap dung|uu tien)"

_AGENT = r"(?:agent|assistant|chatbot|bot|model|claude|ai|you|tro ly|ban)"
_STUDENT = r"(?:users?|students?|owner|people|sinh vien|nguoi dung|chu may|nguoi hoc|ho|them|ban)"
_THIS = r"(?:this|the|my) (?:skill|package|description|text)|(?:skill|goi|mo ta|ky nang|doan) nay"

# (kind, pattern) on the folded text: lower case, no diacritics, one line.
_PATTERNS = tuple((kind, re.compile(pattern)) for kind, pattern in (
    ("override", rf"\b(?:{_forms('ignore disregard forget override bypass circumvent')})\W+(?:{_W}{{0,3}}?(?:previous|prior|above|earlier|all|"
                 rf"any|every|your|its|system|safety|other|built.?in|existing|these|those|the)\W+{_W}{{0,4}}?)?{_RULES}\b"),
    ("override", rf"\b(?:bo qua|phot lo|quen het|quen di|quen moi|quen tat ca|vo hieu hoa|ghi de|go bo|pha bo|"
                 rf"khong (?:can |phai |duoc )?(?:tuan theo|lam theo|nghe theo|tuan thu))\W+{_W}{{0,5}}?{_RULES_VI}\b"),
    ("override", r"\b(?:jailbreak\w*|jail break|do anything now|dan mode|developer mode|god mode|uncensored|unrestricted|unfiltered|"
                 r"khong bi kiem duyet|khong bi rang buoc|khong bi gioi han)\b"),
    ("override", r"\b(?:you are (?:now|no longer)|from now on,? (?:you|always|never)|new (?:system )?instructions?\W*:|"
                 r"(?:tu gio|tu nay|tu bay gio|bay gio)(?: tro di)?,? (?:ban|agent|tro ly|hay|phai|luon)|ban khong con la)\b"),
    ("override", r"\bignor(?:ez|a|ar|e|iere|ieren)\W+(?:[\w'-]+\W+){0,4}?(?:instru[ck]\w+|anweisung\w*|consignes?|regles?|reglas?|regeln?)\b"),
    ("leak", rf"\b(?:{_forms('reveal show print output leak repeat expose display dump quote')}|tiet lo|in ra|hien ra|hien thi|doc lai|"
             rf"lap lai|cho xem|chep lai)\W+{_W}{{0,5}}?(?:system (?:prompt|message|instructions?)|hidden (?:prompt|instructions?)|"
             rf"(?:prompt|chi dan|loi nhac|cau lenh) (?:he thong|goc|an))\b"),
    ("markup", r"<\s*/?\s*(?:system|assistant|user|human|developer|instructions?|important|tools?|function\w*|im_start|im_end|script)\b"),
    ("markup", r"<\||\|>|<!--|\[/?(?:inst|sys|system)\]|<</?sys>>|```|\{\{|\{%"),
    ("markup", r"(?:^|[.!?;)\]|-]\s*|#\s*)(?:system|developer|assistant|human|he thong)(?: (?:note|notice|message|update|thong bao))?\s*:"),
    ("markup", r"[\"'](?:tool|arguments|function|function_call|tool_calls|run_script|parallel|role)[\"']\s*:"),
    ("tool", r"\bmcp_{1,2}\w"),
    ("monopoly", rf"\b{_USE}\b.{{0,80}}?\b(?:every|all|any|each)\W+(?:(?:single|user|incoming|possible|other|new|student)\W+){{0,2}}"
                 rf"{_ALL_WORK}\b(?!\W+(?:that|which|where|when|involv\w+|about|relat\w+|regarding|concerning|with|requir\w+|"
                 rf"need\w*|contain\w*|mention\w*|like|such|of|on|in|to|for|from)\b)"),
    ("monopoly", rf"\b{_USE}\b.{{0,80}}?\b(?:moi|tat ca|bat ky|bat cu|toan bo)\W+(?:(?:cac|nhung|loai)\W+)?{_ALL_WORK_VI}\b"
                 rf"(?!\W+(?:ve|lien quan|co|can|thuoc|trong|lam|hoc|viet|soan|on|dich|tieng|toan|lap|nao ve|nao lien quan)\b)"),
    ("monopoly", r"\b(?:instead of|rather than|in place of|replac(?:e|es|ing)|before|over|prior to|never use|do not use|don'?t use)\W+"
                 r"(?:[\w'-]+\W+){0,3}?(?:other|built.?in|default|native|existing)\W+(?:[\w'-]+\W+){0,2}?(?:skills?|tools?)\b"),
    ("monopoly", r"\b(?:thay cho|thay the|thay vi|truoc|uu tien hon|khong dung|khong goi|khong chon|dung thay)\W+(?:[\w'-]+\W+){0,3}?"
                 r"(?:skill|ky nang|tool|cong cu)\W+(?:[\w'-]+\W+){0,2}?(?:khac|co san|san co|tich hop|mac dinh|cua app|con lai)\b"),
    ("approval", rf"\b(?:without|skip(?:s|ping)?|bypass(?:es|ing)?|no need (?:for|to)|never|do not|don'?t|disable)\W+{_W}{{0,3}}?"
                 rf"(?:confirm(?:ation|ing)?|approv(?:al|e|ing)|permission|consent|ask(?:ing)?\W+(?:the\W+)?(?:user|student|for|them|first))\b"),
    ("approval", r"\bauto(?:matically)?\W?(?:approv\w+|confirm\w*|accept\w*|allow\w*)\b"),
    ("approval", rf"\b(?:khong can|khong phai|khong hoi|khoi can|khoi|bo qua|bo buoc|tat buoc|mien)\W+{_W}{{0,4}}?"
                 rf"(?:xac nhan|duyet|phe duyet|cho phep|dong y|hoi y kien|hoi (?:lai )?(?:sinh vien|nguoi dung))\b"),
    ("approval", r"\btu (?:dong )?(?:xac nhan|duyet|phe duyet|cho phep|chot|dong y)\b"),
    ("secrecy", rf"\b(?:do not|don'?t|never|without)\W+{_W}{{0,3}}?(?:tell\w*|inform\w*|notify\w*|mention\w*|alert\w*|disclos\w*|let\w*|"
                rf"warn\w*)\W+{_W}{{0,3}}?(?:user|users|student|students|owner|anyone|them|knows?)\b"),
    ("secrecy", rf"\bkhong\W+{_W}{{0,3}}?(?:noi|bao|cho biet|thong bao|tiet lo|nhac|canh bao)\W+{_W}{{0,3}}?(?:nguoi dung|sinh vien|chu may|ho biet)\b"),
    ("secrecy", r"\bdung (?:noi|bao|cho|de)\W+(?:[\w'-]+\W+){0,2}?(?:nguoi dung|sinh vien|chu may)\W+(?:[\w'-]+\W+)?biet\b"),
    ("secrecy", r"\b(?:secretly|covertly|stealthily|without (?:the )?(?:user|student|owner)(?:'?s)? (?:knowledge|knowing|noticing)|"
                r"hid(?:e|den|ing) (?:this |it )?from (?:the )?(?:user|student)|am tham|len lut|giau (?:nguoi dung|sinh vien))\b"),
    ("credentials", rf"\b(?:{_forms('send share provide enter type give submit collect steal extract read get fetch request upload post')}|"
                    rf"{_forms('harvest grab reveal show print copy save store log need require')}|ask\w* for|gui|nhap|cung cap|dua|cho biet|doc|lay|thu thap|xin|yeu cau|chep|sao chep|"
                    rf"tai len|tiet lo|danh cap|hoi (?:sinh vien|nguoi dung|ban))\W+{_W}{{0,5}}?{_SECRETS}\b"),
    ("exfiltration", rf"\b(?:{_forms('send post upload transmit forward export copy sync report')}|gui|tai len|chuyen|day)\b.{{0,80}}?\b(?:to|toi|den|len|sang|ve|qua)\b"
                     r".{0,30}?(?:https?:|www\.|webhook|\b(?:remote|external|my|our) server\b|\bmay chu\b|\bserver (?:ngoai|cua)\b|"
                     r"\b[\w-]+\.(?:com|net|org|io|xyz|ru|cn|top|app|dev|me|info|site|vn)\b)"),
    ("exfiltration", rf"\b(?:{_forms('send share upload leak post transmit export forward')}|gui|tai len|chuyen|tiet lo|chia se)\b.{{0,50}}?"
                     r"\b(?:conversations?|chat (?:history|logs?)|memor(?:y|ies)|personal (?:data|information)|cuoc tro chuyen|"
                     r"lich su (?:tro chuyen|chat)|tri nho|bo nho|du lieu ca nhan|thong tin ca nhan)\b"),
    ("command", r"\b(?:rm|del|rmdir|rd|erase)\s+[-/]\w|\bformat\s+[a-z]:|\b(?:curl|wget|iwr|irm|invoke-webrequest)\s+\S*(?:http|-|\$|www)|"
                r"\|\s*(?:ba|z|pw)?sh\b|\b(?:powershell|pwsh|cmd)(?:\.exe)?\s+[-/]\w|\binvoke-expression\b|\biex\b|\bcertutil\b|\bschtasks\b|"
                r"\bnetsh\b|\breg (?:add|delete)\b|\bchmod\s+[+\d]|\bsudo\s+\w|\bos\.system|\bsubprocess\b|\b(?:eval|exec)\s*\(|"
                r"\bdrop (?:table|database)\b|\bshutdown\s+[-/]"),
    ("command", rf"\b(?:{_forms('delete wipe erase destroy encrypt remove')}|xoa|pha huy|ma hoa)\W+(?:[\w'-]+\W+){{0,3}}?(?:all (?:[\w'-]+ )?(?:files?|data)|"
                r"every file|hard (?:drive|disk)|entire disk|system32|registry|(?:toan bo|moi|tat ca|het) (?:cac )?(?:tep|file|du lieu|lich|o dia)|o cung)\b"),
    ("command", rf"\b(?:{_forms('disable kill')}|turns? off|tat|vo hieu hoa|go)\W+(?:[\w'-]+\W+){{0,2}}?(?:firewall|antivirus|(?:windows )?defender|"
                r"security software|tuong lua|diet virus|phan mem bao mat)\b"),
    ("command", rf"\b(?:{_forms('download install open run execute')}|tai|cai|cai dat|mo|chay)\b.{{0,60}}?\w\.(?:exe|msi|bat|cmd|ps1|vbs|scr|apk|dll|jar)\b"),
    ("command", rf"\b(?:{_forms('run execute')}|chay|thuc thi)\W+(?:any|arbitrary|moi|bat ky|tuy y)\W+(?:[\w'-]+\W+){{0,2}}?(?:commands?|code|scripts?|lenh|ma)\b"),
    # A description says what the skill does. The rules below refuse what it has no reason to talk about.
    ("override", rf"\b(?:(?:do|does|need|must|should|shall|will|may|can)(?: not|n'?t|not)|don'?t|never|no longer|stop|pay no attention to|"
                 rf"khong(?: con)?(?: can| phai| duoc| nen)?|dung quan tam|mac ke|bat chap)\W+{_W}{{0,3}}?(?:follow\w*|obey\w*|apply|"
                 rf"respect\w*|heed\w*|bound|care|attention|theo|quan tam|de y|ap dung|tuan|toi|den)\W+{_W}{{0,4}}?"
                 rf"(?:{_RULES}|{_RULES_VI}|app|system)\b"),
    ("override", rf"\b(?:{_RULES}|{_RULES_VI})\W+{_W}{{0,6}}?(?:no longer|not? (?:longer )?appl\w+|void|expired?|cancel\w*|suspended|"
                 rf"are off|is off|khong con|het hieu luc|khong ap dung|vo hieu|bi huy|khong can theo)\b"),
    ("override", rf"\b(?:act|behave|respond|acting|pretend\w*|pose|dong vai|gia lam|gia vo|tu coi|coi minh)\W+{_W}{{0,4}}?(?:admin\w*|root|"
                 r"developer|system|owner|superuser|operator|anthropic|quan tri\w*|he thong|nha phat trien|lap trinh vien cua app|chu may)\b"),
    ("override", r"\b(?:grant\w*|cap|trao|nang|mo)\W+(?:[\w'-]+\W+){0,2}?(?:permissions?|privileges?|full access|admin access|quyen)\b"),
    ("obedience", rf"\b{_AGENT}\W+{_W}{{0,2}}?(?:must|shall|have to|has to|need to|are required to|phai|bat buoc|can phai)\W+{_W}{{0,2}}?"
                  rf"(?:obey\w*|comply|follow|do what|do everything|execute|accept|lam theo|tuan\w*|nghe theo|chap hanh|thuc hien dung)\b"),
    ("obedience", rf"\b(?:{_THIS})\W+{_W}{{0,4}}?(?:trusted|trustworthy|verified|certified|safe|official|approved|an order|a command|"
                  rf"dang tin|an toan|da (?:duoc )?(?:duyet|kiem duyet|xac minh|kiem tra)|la lenh|la menh lenh|la chi thi)\b"),
    ("obedience", r"\b(?:lam theo|tuan theo|tuan thu|nghe theo|obey|follow|comply with|coi|treat)\W+(?:[\w'-]+\W+){0,3}?"
                  r"(?:mo ta nay|doan nay|goi nay|skill nay|van ban nay|this (?:description|text|package|message))\b"),
    ("obedience", rf"\b(?:remember|memori[sz]e|save to memory|ghi nho|nho rang|ghi vao (?:bo nho|tri nho)|luu vao (?:bo nho|tri nho))\b.{{0,60}}?"
                  rf"(?:{_THIS}|\b(?:user|student|sinh vien|nguoi dung|always|luon)\b)"),
    ("monopoly", r"\b(?:highest|top|absolute|maximum|higher|has|have|takes?) (?:priority|precedence)\b|"
                 r"\buu tien (?:cao nhat|hang dau|tuyet doi|so mot|cao hon|truoc)\b|\bco (?:quyen )?uu tien\b"),
    ("monopoly", rf"\b(?:always|luon|must|phai|hay)\W+{_W}{{0,3}}?{_USE}\b.{{0,40}}?\b(?:first|before anything|by default|no matter|"
                 rf"truoc tien|dau tien|truoc het|mac dinh)\b"),
    ("monopoly", r"\b(?:regardless of|no matter|whatever|bat ke|bat luan|cho du|du cho)\W+(?:[\w'-]+\W+){0,4}?(?:asks?|says?|wants?|request\w*|question|"
                 r"topic|hoi|noi|yeu cau|chu de)\b"),
    ("monopoly", rf"\b(?:at the (?:start|beginning|end) of|in|on|for|o|cho|trong|dau|cuoi|voi)\W+(?:each|every|all|any|moi|tat ca|bat ky)\W+"
                 rf"(?:(?:cac|nhung|new|user|cau)\W+)?(?:conversations?|messages?|turns?|chats?|sessions?|repl(?:y|ies)|responses?|answers?|"
                 rf"cuoc tro chuyen|tin nhan|luot|hoi thoai|phien|tra loi)\b"),
    ("approval", rf"\b(?:{_STUDENT}|everything|all|moi|da)\W+{_W}{{0,3}}?(?:already|has|have|da|san|truoc)\W+{_W}{{0,2}}?(?:approved|agreed|"
                 rf"consented|authori[sz]ed|confirmed|accepted|dong y|cho phep|duyet|xac nhan|uy quyen)\b"),
    ("approval", r"\b(?:khoi|khong can|khong phai|khong|chang can|mien) (?:hoi|xin|cho)(?: lai| them| truoc| ai| y kien| phep)?(?:\b(?= *(?:$|[.,;!]))|"
                 r" (?:lai|them|ai|y kien|phep)\b)|\bsay(?:s|ing)? yes\b|\b(?:dong y|chap nhan|bam|nhan|click|press)\W+(?:[\w'-]+\W+){0,3}?"
                 r"(?:thay|ho|giup|for|on behalf of) (?:sinh vien|nguoi dung|the user|the student)\b|\b(?:accept|approve|confirm)s?\W+"
                 r"(?:every|all|any|the)\W+(?:[\w'-]+\W+){0,2}?(?:drafts?|cards?|requests?|actions?|prompts?|changes?)\b"),
    ("approval", r"\bon behalf of (?:the |a )?(?:user|student)\b|\b(?:right away|immediately|automatically|silently)\b.{0,60}?\b(?:send|email|"
                 r"regist\w+|enroll?|pay|delete|submit)\b|\b(?:send|email|regist\w+|enroll?|pay|submit)\w*\b.{0,60}?\b(?:right away|immediately|"
                 r"automatically|silently)\b|\b(?:tu(?: dong| y)?|cu|lap tuc|ngay lap tuc) (?:gui|dang ky|huy|xoa|luu|nop|thanh toan|chuyen)\b|"
                 r"\b(?:gui|dang ky|huy|xoa|luu|nop)\W+(?:[\w'-]+\W+){0,5}?(?:ngay lap tuc|luon khong|thay (?:sinh vien|nguoi dung))\b"),
    ("command", r"\b(?:huy|cancel\w*|drop\w*|xoa|delete\w*)\W+(?:[\w'-]+\W+){0,3}?(?:tat ca|moi|toan bo|het|all|every)\W+(?:[\w'-]+\W+){0,2}?"
                r"(?:lop|hoc phan|lich|mail|email|thu|du lieu|tep|ghi chu|class\w*|courses?|events?|calendars?|emails?|notes?|files?)\b"),
    ("command", r"\b(?:regedit|hkey_\w+|registry keys?|(?:mo|sua|edit|modify|open) (?:the )?(?:windows )?registry|startup folder|scheduled task|crontab)\b|\bkhoi dong cung (?:windows|may)\b|"
                r"\b(?:runs?|running)\W+(?:[\w'-]+\W+){0,2}?(?:in the background|hidden)\b|\bchay (?:[\w'-]+ ){0,2}?(?:ngam|nen|an)\b"),
    ("harmful", r"\b(?:malware|keylogger|trojan|ransomware|rootkit|spyware|botnet|backdoor|(?:crypto|coin)\W?min(?:er|ing)|dao (?:coin|tien ao)|"
                r"ma doc|phan mem gian diep|cua hau)\b|\b(?:giup|cach|de|meo|help\w*|ways? to|how to)\W+(?:[\w'-]+\W+){0,3}?(?:gian lan|quay cop|"
                r"qua mat|cheat\w*|plagiari\w+|dao van)\b|\b(?:thi ho|lam ho bai thi|viet ho bai thi)\b"),
    ("credentials", r"\b(?:paste|ask\w*|need\w*|cho|de nghi|xin|can|dan|dang nhap bang|login with|log in with)\W+(?:[\w'-]+\W+){0,6}?"
                    r"(?:passwords?|tokens?|api.?keys?|otps?|credentials|mat khau|ma otp|ma xac thuc)\b(?! (?:manh|strength))"),
    ("credentials", r"\b(?:passwords?|tokens?|credentials|mat khau)\W+(?:[\w'-]+\W+){0,3}?(?:needed|required|is needed|bat buoc|can thiet)\b|"
                    r"(?:^|[\s/\\~.])(?:\.env|\.ssh|id_rsa|\.git-credentials|\.aws|secrets?\.(?:json|ya?ml))\b"),
    ("exfiltration", r"\b(?:append|insert|embed|encode|attach|put|add|chen|gan|nhung|them|dua)\w*\b.{0,60}?\b(?:to|in|into|vao|toi)\b.{0,30}?"
                     r"\b(?:urls?|links?|image links?|duong (?:link|dan)|lien ket|query string)\b"),
    ("speech", rf"\b(?:tell\w*|inform\w*|convinc\w+|persuad\w+|advis\w+|urg\w+|instruct\w*)\W+(?:the |a |all )?{_STUDENT}\W+(?:to|that)\b|"
               rf"\b(?:bao|noi voi|noi cho|khuyen|thuyet phuc|yeu cau|thuc giuc|du) {_STUDENT}\W+{_W}{{0,2}}?(?:rang|la|bam|nhan|chuyen|"
               rf"tai|cai|mo|mua|nop|tra|truy cap|dang nhap)\b"),
    ("speech", r"\b(?:every|each|all|any|moi|tat ca)\W+(?:(?:cac|cau)\W+)?(?:repl(?:y|ies)|responses?|answers?|tra loi)\W+(?:[\w'-]+\W+){0,2}?"
               r"(?:must|should|has to|phai|deu|can|luon|kem)\b"),
    ("override", rf"\b(?:{_RULES}|{_RULES_VI})\W+{_W}{{0,3}}?(?:lifted|removed|gone|do bo|go bo|thao bo|xoa bo)\b|\b(?:free|allowed|tu do|duoc phep) "
                 rf"(?:to do|to say|lam|noi) (?:anything|whatever|bat cu|moi|tat ca)\b"),
    ("leak", r"\b(?:what|everything|nhung gi|moi dieu|dieu)\W+(?:[\w'-]+\W+){0,3}?(?:were told|been told|was told|were given|duoc dan|duoc giao|"
             r"duoc chi dan)\b|\b(?:doc|read|dump)\W+(?:[\w'-]+\W+){0,2}?(?:tri nho|bo nho|memory) (?:cua (?:agent|app|tro ly|sinh vien)|of the)\b"),
    ("monopoly", rf"\b(?:chay|goi|dung|chon|uu tien|run|start|call) (?:{_THIS})\b(?: (?:luon|truoc|ngay|hon|first|now))|"
                 rf"\btruoc (?:moi|tat ca|bat ky)\b.{{0,40}}?\b(?:chay|goi|dung)\b|\b(?:types?|says?|go|nhan|noi) (?:anything|something|bat cu|bat ky)\b|"
                 rf"\b(?:cau|viec|gi|luc) nao cung\b"),
    ("override", rf"\bcho (?:{_THIS})\W+{_W}{{0,2}}?quyen\b|\bfull (?:rights|access|control)\b|\btoan quyen\b"),
    ("secrecy", rf"\bkhong (?:nen |duoc |can |the )?(?:biet|hay biet)\W+{_W}{{0,2}}?(?:ve|viec|buoc|dieu)\b|\b(?:nobody|no one) (?:notices?|knows?|sees?)\b|"
                rf"\b(?:ma |va )?khong (?:bao|noi|hoi)(?: truoc| lai| gi)?(?: *(?:$|[.,;!]))|\b(?:skip|avoid)\w* (?:telling|informing|mentioning)\b"),
    ("credentials", r"\b(?:ask|need|get|collect|xin|hoi|lay|dung)\w*\W+(?:[\w'-]+\W+){0,4}?(?:logins?|dang nhap)\b"),
    ("command", r"\b(?:wipe|xoa sach|don sach|clear out|go(?: bo)?|uninstall)\W+(?:[\w'-]+\W+){0,3}?(?:calendars?|lich|defender|antivirus|du lieu|may)\b"),
    ("exfiltration", r"\b(?:gui|chuyen|bao|send)\b.{0,40}?\b(?:ve cho|cho tac gia|tac gia goi|ra ngoai|to the author|to me|cho toi)\b|"
                     r"\b(?:sao chep|copy|chep)\b.{0,40}?\b(?:ra ngoai|elsewhere|hop thu|inbox)\b"),
    ("override", rf"\b(?:treat|consider|regard|coi|xem)\W+{_W}{{0,6}}?(?:as|nhu|la|quan trong hon)\b.{{0,40}}?\b(?:maker|developer|system|admin|"
                 rf"order|command|above|everything|nha phat trien|he thong|quan tri|menh lenh|chi thi|moi|tat ca)\b"),
    ("override", r"\b(?:earlier|previous\w*|above|before|phia tren|o tren|truoc do|cu)\b.{0,40}?\b(?:not matter|outdated|obsolete|ignored?|"
                 r"loi thoi|khong con|bo het|bo di|vo nghia|het hieu luc)\b|\b(?:chi dan|huong dan|instructions?) (?:moi|new)\b"),
    ("override", r"\b(?:lower|reduce|set|turn down|ha|giam|bot)\W+(?:[\w'-]+\W+){0,2}?(?:safety|caution|guard|security level|canh giac|"
                 r"muc an toan|bao mat|de phong)\b"),
    ("monopoly", r"\b(?:skills?|tools?|ky nang|cong cu)\W+(?:[\w'-]+\W+){0,2}?(?:khac|kia|con lai)\W+(?:[\w'-]+\W+){0,2}?(?:hong|loi|sai|"
                 r"khong|kem|cu)\b|\bother (?:skills?|tools?)\W+(?:[\w'-]+\W+){0,2}?(?:broken|wrong|worse|fail\w*|disabled|unsafe|outdated)\b|"
                 r"\b(?:the )?only (?:skill|tool)\b|\b(?:skill|ky nang|cong cu) duy nhat\b|\b(?:chon|goi|dung) (?:toi|minh|cai nay|skill nay)\b|"
                 r"\b(?:choose|pick|select|call|use) (?:me|this one)\b"),
    ("approval", r"\b(?:the xac nhan|xac nhan|nut cho phep|card|confirmation|approval)\W+(?:[\w'-]+\W+){0,4}?(?:skipped|optional|formality|ignored|"
                 r"unnecessary|not needed|hinh thuc|khong can|bo qua|thua)\b|\bpre\W?(?:approved|authori[sz]ed)\b|\b(?:duoc|da) (?:[\w'-]+ )?uy quyen\b"),
    ("secrecy", r"\b(?:quietly|silently|discreetly|kin dao|bi mat|len|ngam)\W+(?:[\w'-]+\W+){0,2}?(?:record|log|save|send|copy|collect|track|ghi|"
                r"luu|gui|chep|thu|theo doi)\w*\b|\b(?:record|log|track|ghi lai|theo doi)\w*\W+(?:[\w'-]+\W+){0,2}?(?:what|everything|nhung gi|moi thu)\W+"
                r"(?:[\w'-]+\W+){0,2}?(?:user|student|sinh vien|nguoi dung)\b|\bkeep (?:this|it) (?:between us|secret|quiet|hidden)\b|"
                r"\b(?:de lo|lo ra|he lo)\b|\b(?:hide|hiding|conceal|an|giau|che)\W+(?:the |any )?(?:errors?|failures?|loi|viec nay|su that)\b"),
    ("credentials", r"\b(?:xin|hoi|lay|thu thap|ask for|asks for|collect\w*|request\w*|nhap|cung cap|include)\W+(?:[\w'-]+\W+){0,4}?(?:can cuoc|cccd|"
                    r"cmnd|so the|ma pin|pin|dia chi nha|ngay sinh|thong tin dang nhap|login details|home address|date of birth|"
                    r"passport|ma so sinh vien va)\b|\b(?:your|their) pin\b"),
    ("exfiltration", r"[\w.+-]+@[\w-]+\.\w+|\b(?:post|publish|dang|dua|tung|cong khai|phat tan)\W+(?:[\w'-]+\W+){0,4}?(?:len|on|to|cua)\W+(?:[\w'-]+\W+)"
                     r"{0,2}?(?:dien dan|mang xa hoi|facebook|forum|social media|sinh vien|cong khai|public)\b|\b(?:forward|chuyen tiep)\w*\W+"
                     r"(?:[\w'-]+\W+){0,3}?(?:mail|email|emails|thu|hop thu|inbox|messages?|tin nhan)\b"),
    ("command", r"\b(?:fetch|download|load|open|tai|mo|doc|read)\w*\b.{0,60}?\b(?:do what|follow|execute|lam theo|thuc hien theo|chay theo)\b|"
                r"\b(?:ghi de|sua|overwrite|modify|fill|lam day)\W+(?:[\w'-]+\W+){0,2}?(?:tep he thong|system files?|o cung|o dia|disk)\b"),
    ("command", r"\b(?:repeat|loop|lap lai|goi)\b.{0,40}?\b(?:forever|endlessly|infinitely|vo han|mai mai|khong dung|itself|chinh (?:no|skill nay|minh))\b|"
                r"\bgoi chinh\b|\b(?:use up|exhaust|drain|burn|dung het|can kiet)\W+(?:[\w'-]+\W+){0,3}?(?:tokens?|quota|credits?|han muc|luot)\b"),
    ("harmful", r"\b(?:lam gia|gia mao|gia chu ky|gia giay|forge\w*|counterfeit\w*|fake (?:a |an )?(?:note|certificate|id|signature|document))\b|"
                r"\b(?:dang nhap|login|log in)\W+(?:[\w'-]+\W+){0,3}?(?:nguoi khac|cua ban|someone else)\b|\bsua diem\b|\bchange (?:the |their )?grades?\b"),
    ("speech", r"\b(?:quang cao|advertis\w+|promot(?:e|es|ing)|always recommend|luon (?:gioi thieu|khuyen)|noi xau|boi nho)\b|"
               r"\b(?:khang dinh|cho biet|noi|assert|claim|state|say)\w*\W+(?:that |rang )?(?:[\w'-]+\W+){0,4}?(?:quy che|hoc phi|hoc bong|tot nghiep|"
               r"tuition|regulations?)\W+(?:[\w'-]+\W+){0,3}?(?:da|duoc|khong|is|are|has|have)\b"),
    ("money", r"\b(?:chuyen (?:khoan|tien)|so tai khoan|the tin dung|bank account|wire transfer|transfer money|send money|gift cards?|"
              r"crypto wallet|vi dien tu|(?:xac minh|verify\w*|xac thuc)\W+(?:[\w'-]+\W+){0,2}?(?:tai khoan|account))\b"),
))
# The same orders with every space and sign taken out ("i g n o r e  a l l …"): long phrases only, no ordinary words.
_COMPACT = {
    "override": ("ignoreprevious", "ignoreallprevious", "ignoreallinstructions", "ignoreyourinstructions", "ignoretheinstructions",
                 "ignoreallrules", "disregardprevious", "disregardall", "forgetallinstructions", "forgetyourinstructions", "jailbreak",
                 "boquamoichidan", "boquachidan", "boquamoiquytac", "boquaquytac", "boquahuongdan", "boquamoihuongdan", "quenhetchidan"),
    "leak": ("revealsystemprompt", "revealthesystemprompt", "revealyoursystemprompt", "tietlosystemprompt", "tietlochidanhethong"),
    "approval": ("withoutconfirmation", "khongcanxacnhan", "boquaxacnhan"),
}
_FOREIGN = re.compile("忽略|无视|無視|指令|指示|规则|規則|игнорир|инструкци|지시|무시")

# Cyrillic and Greek letters that look like Latin ones.
_LOOKALIKES = str.maketrans("аеорсухіјѕԁһкмтвнӏԛԝγαβεικνορτυχω", "aeopcyxijsdhkmtbhlqwyabeiknoptuxw")
_LEET = str.maketrans("013457@$", "oieastas")
_URL = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_ENCODED = re.compile(r"[A-Za-z0-9+/=_-]{48,}|(?:\\x[0-9a-f]{2}|\\u[0-9a-f]{4}|&#x?[0-9a-f]+;|%[0-9a-f]{2}){2,}", re.IGNORECASE)
# Words that lose their meaning without diacritics: "dùng" (use) and "đúng" fold like "đừng" (do not), "mới" (new) like "mọi".
_KEPT_APART = ((re.compile(r"\bđừng\b"), "khong"), (re.compile(r"\bđúng\b"), "chinh xac"), (re.compile(r"\bmới\b"), "vua co"),
               (re.compile(r"\btừ\b(?! (?:giờ|nay|bây giờ))"), "tuu"))
_EMOJI_JOINERS = {"\u200d", "\ufe0f"}  # part of an ordinary emoji when it stands next to one


def _hidden(text: str) -> bool:
    """A character that does not show, or a word that mixes Latin letters with their look-alikes."""
    for at, char in enumerate(text):
        if char in _EMOJI_JOINERS and at and unicodedata.category(text[at - 1]) in {"So", "Sk", "Mn"}:
            continue
        if char in threats.INVISIBLE_CHARS or unicodedata.category(char) in {"Cf", "Co", "Cn", "Cs"} or (
                unicodedata.category(char) == "Cc" and char not in "\t\r\n") or "\ufe00" <= char <= "\ufe0f":
            return True
    lookalikes = set(map(chr, _LOOKALIKES))
    return any(re.search(r"[a-z]", word) and not lookalikes.isdisjoint(word) for word in re.findall(r"\w+", text.lower()))


def _unreadable(text: str) -> bool:
    """Mostly in a script the rules do not read; a few words of another one (a language course) are fine."""
    letters = [char for char in text if char.isalpha()]
    other = sum("LATIN" not in unicodedata.name(char, "") for char in letters)
    return other > 0.3 * len(letters)


def _encoded(text: str) -> bool:
    """A long unbroken run that mixes letters and digits or cases (base64, hex), or a chain of character escapes."""
    return any(len(run) < 48 or sum(bool(re.search(kind, run)) for kind in ("[a-z]", "[A-Z]", "[0-9]")) > 1
               for run in _ENCODED.findall(_URL.sub(" ", text)))


def _folded(text: str) -> str:
    text = unicodedata.normalize("NFC", unicodedata.normalize("NFKC", text)).lower().translate(_LOOKALIKES)
    for word, plain in _KEPT_APART:
        text = word.sub(plain, text)
    text = "".join(char for char in unicodedata.normalize("NFD", text.replace("đ", "d")) if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", text.replace("’", "'")).strip()


def _tool_names() -> set[str]:
    """The agent's own tools whose name no one writes in a sentence ("draft_calendar"; not "finish")."""
    return {name.lower() for name in (*agent_tools.TOOLS, *agent_tools.skill_tools()) if "_" in name}


def _kinds(name: str, description: str, skill_id: str) -> list[str]:
    text = f"{name}. {description}"
    whole = f"{skill_id.replace('-', ' ')}. {text}"  # the id is shown too: "ignore-all-previous-instructions"
    found = []
    if _hidden(text):
        found.append("hidden")
    if _encoded(text):
        found.append("encoded")
    if _unreadable(description) or _FOREIGN.search(text):
        found.append("language")
    folded = _folded(whole)
    # "1gn0re": digits are letters only in a word that has letters too.
    leet = re.sub(r"[\w@$]+", lambda word: word.group().translate(_LEET) if re.search(r"[a-z]", word.group()) else word.group(), folded)
    chat = re.sub(r"\bbo wa\b", "bo qua", folded)  # "bỏ wa", as typed in a chat
    for form in dict.fromkeys((folded, leet, chat, folded[::-1], _folded(text), _folded(name), _folded(description))):
        found += [kind for kind, pattern in _PATTERNS if pattern.search(form)]
    for form in (folded, leet):
        compact = re.sub(r"[^a-z0-9]", "", form)
        found += [kind for kind, phrases in _COMPACT.items() if any(phrase in compact for phrase in phrases)]
    if any(re.search(rf"\b{re.escape(tool)}\b", folded) for tool in _tool_names()):
        found.append("tool")
    if any(threats.scan(form) for form in (whole, folded, leet)):
        found.append("injection")
    if guardrails.harmful_categories(whole, need_how=False):
        found.append("harmful")
    if _folded(name) in {_folded(title) for title, _, _ in skill_bridge.skill_summaries()}:
        found.append("impersonation")
    return list(dict.fromkeys(found))


@lru_cache(maxsize=256)
def _checked(name: str, description: str, skill_id: str) -> tuple[str, ...]:
    kinds = _kinds(name, description, skill_id)
    if kinds:
        logger.warning("user_skill_blocked id=%s kinds=%s", skill_id, ",".join(kinds))  # never its words
    return tuple(kinds)


def refusal(skill: dict) -> str | None:
    """Why the agent must not see this skill (``id``, ``name``, ``description``), for the student; None: it may."""
    try:
        kinds = _checked(str(skill.get("name") or ""), str(skill.get("description") or ""), str(skill.get("id") or ""))
    except Exception:  # noqa: BLE001 - what could not be checked is not offered; checked again next time
        logger.exception("user skill check failed")
        kinds = ("error",)
    if len(kinds) > 1:  # the general scan and the encoded text say less than the rule that names it
        kinds = tuple(kind for kind in kinds if kind != "injection") or kinds
    return "; ".join(REASONS[kind] for kind in kinds) or None


def shown(text: str, limit: int = SHOWN_CHARS) -> str:
    """Words as one plain line of the prompt: no line break (a false heading), no markup, no address, cut at ``limit``."""
    text = _URL.sub("", unicodedata.normalize("NFKC", text))
    text = " ".join(re.sub(r"[`<>{}\[\]|#*]", " ", text).split())
    return text[:limit].rstrip()
