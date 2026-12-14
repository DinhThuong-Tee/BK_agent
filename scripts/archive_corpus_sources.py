"""Archive already-used HUST pages and extract text from local source PDFs."""

import hashlib
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import urllib.request

import pdfplumber
import yaml

ROOT = Path(__file__).resolve().parents[1]


class TextOnly(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript"}:
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript"} and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.extend(line.strip() for line in data.splitlines() if line.strip())


def main():
    sources = ROOT / "data/corpus_sources"
    for folder in sorted(sources.iterdir()):
        if not folder.is_dir():
            continue
        pdf = folder / "source.pdf"
        if pdf.exists():
            extracted = folder / "extracted.txt"
            if not extracted.exists():
                with pdfplumber.open(pdf) as document:
                    content = "\n\f\n".join(page.extract_text() or "" for page in document.pages)
                if not content.strip():
                    content = ""
                extracted.write_text(content, encoding="utf-8")
                print(folder.name, "PDF text characters", len(content))
    for folder in sorted((ROOT / "data/corpus_updates").iterdir()):
        if not folder.is_dir():
            continue
        existing = sources / folder.name / "source.html"
        if existing.exists():
            parser = TextOnly()
            parser.feed(existing.read_text(encoding="utf-8", errors="replace"))
            (existing.parent / "extracted.txt").write_text("\n".join(parser.parts) + "\n", encoding="utf-8")
            continue
        if (sources / folder.name).exists():
            continue
        files = list(folder.glob("*.md"))
        if not files:
            continue
        data = yaml.safe_load(files[0].read_text(encoding="utf-8").split("---", 2)[1])
        url = data["source_url"]
        if not re.match(r"https://[a-z0-9.-]+\.hust\.edu\.vn/", url, re.I):
            raise ValueError(f"Non-HUST page: {url}")
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (corpus review)"})
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                raw = response.read()
                content_type = response.headers.get("Content-Type", "text/html").split(";", 1)[0]
        except Exception as exc:
            print(folder.name, "fetch failed:", type(exc).__name__, str(exc)[:120])
            continue
        target = sources / folder.name
        target.mkdir(parents=True)
        (target / "source.html").write_bytes(raw)
        parser = TextOnly()
        parser.feed(raw.decode("utf-8", errors="replace"))
        (target / "extracted.txt").write_text("\n".join(parser.parts) + "\n", encoding="utf-8")
        meta = {"url": url, "linked_from": data.get("linked_from"),
                "retrieved_on": (datetime.now(timezone.utc) + timedelta(hours=7)).date().isoformat(),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "bytes": len(raw), "content_type": content_type}
        (target / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(folder.name, "HTML bytes", len(raw))


if __name__ == "__main__":
    main()
