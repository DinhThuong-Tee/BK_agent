"""Download the undergraduate programme pages of Trường Điện - Điện tử (seee.hust.edu.vn) and its four khoa pages
into data/corpus_sources/hd-ctdt-seee-2026/.

SEEE publishes no curriculum PDF: each programme page (/vi/dao-tao/<code>/) shows the overview, the PLOs and the
course table by knowledge block, with the standard semester marked by a coloured cell (class "g on"). The khoa pages
(/vi/gioi-thieu/don-vi/<khoa>/) link the programmes each khoa manages. Writes files/<name>.html (gitignored),
meta.json (url, sha256 per page) and extracted.txt (block text of every page, for review). The pages are UTF-8
without a charset header, so the bytes are decoded as UTF-8 explicitly.

    .venv\\Scripts\\python.exe -X utf8 scripts/fetch_seee_ctdt.py
"""

import datetime
import hashlib
import json
from pathlib import Path
import sys
import time

from bs4 import BeautifulSoup
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.fetch_ctsv_handbook import block_text

ROOT = Path(__file__).resolve().parents[1]
SID = "hd-ctdt-seee-2026"
BASE = "https://seee.hust.edu.vn"
PROGRAMMES = ["ee1", "ee2", "ee-e8", "ee-e18", "ee-ep", "ee-tn", "et1", "et2", "et-e4", "et-e5", "et-e9", "et-e16",
              "et-luh", "et-tn"]
KHOA = ["khoa-dien", "khoa-dien-tu", "khoa-kttt", "khoa-tu-dong-hoa"]


def main():
    folder = ROOT / "data/corpus_sources" / SID
    (folder / "files").mkdir(parents=True, exist_ok=True)
    pages, texts = {}, []
    targets = [(f"programme-{slug}", f"{BASE}/vi/dao-tao/{slug}/") for slug in PROGRAMMES]
    targets += [(f"khoa-{slug}", f"{BASE}/vi/gioi-thieu/don-vi/{slug}/") for slug in KHOA]
    for name, url in targets:
        response = requests.get(url, timeout=60, headers={"User-Agent": "Mozilla/5.0"})
        response.raise_for_status()
        raw = response.content
        (folder / "files" / f"{name}.html").write_bytes(raw)
        main_box = BeautifulSoup(raw.decode("utf-8"), "html.parser").select_one("main#main")
        assert main_box is not None, (name, "no main#main")
        texts.append(f"===== {name} {url} =====\n" + block_text(str(main_box)))
        pages[name] = {"url": url, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
        print(name, len(raw))
        time.sleep(1)
    (folder / "extracted.txt").write_text("\n".join(texts), encoding="utf-8")
    meta = {"url": f"{BASE}/vi/dao-tao/", "linked_from": None, "retrieved_on": datetime.date.today().isoformat(),
            "content_type": "text/html", "pages": pages}
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
