"""OCR scanned PDF pages with the bundled Tesseract (vie) for manual review.

Writes <out_dir>/page-N.png (300 dpi) and page-N.txt. The OCR text is raw; every
corpus use must be proofread against the page image (verification: ocr_da_soat).

Usage: python -X utf8 scripts/ocr_pages.py <pdf> <out_dir> [first last]
"""
from pathlib import Path
import subprocess
import sys

import pypdfium2

ROOT = Path(__file__).resolve().parents[1]
TESSERACT = ROOT / ".tools/Tesseract/tesseract.exe"


def ocr(pdf_path, out_dir, first=1, last=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    pdf = pypdfium2.PdfDocument(str(pdf_path))
    last = last or len(pdf)
    for number in range(first, last + 1):
        image = out / f"page-{number}.png"
        pdf[number - 1].render(scale=300 / 72).to_pil().save(image)
        subprocess.run([str(TESSERACT), str(image), str(out / f"page-{number}"), "-l", "vie", "--psm", "6"],
                       check=True, capture_output=True)
        print(out / f"page-{number}.txt")


if __name__ == "__main__":
    args = sys.argv[1:]
    ocr(args[0], args[1], *(int(a) for a in args[2:4]))
