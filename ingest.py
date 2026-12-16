"""Индексация PDF: docs/*.pdf -> index/pages.jsonl (одна строка = одна страница).

Запуск: python ingest.py   (повторный запуск пересобирает индекс; нужен после добавления PDF)
Названия документов для ответов — docs/titles.json (имя файла -> название), иначе имя файла.
"""
import json
import re
import sys
from pathlib import Path

import pymupdf

from common import CFG, ROOT

DOCS = ROOT / CFG["docs_dir"]
INDEX = ROOT / "index"

# Старые PDF с шрифтами cp1251 без таблицы Unicode отдают «ÓÑÒÀÍÎÂÊÀ» вместо «УСТАНОВКА».
MOJI = re.compile(r"[À-ÿ¨¸]")


def fix_mojibake(text: str) -> str:
    letters = re.findall(r"[^\W\d_]", text)
    if not letters or len(MOJI.findall(text)) / len(letters) < 0.3:
        return text
    return MOJI.sub(lambda m: bytes([ord(m.group())]).decode("cp1251"), text)


def main():
    titles_file = DOCS / "titles.json"
    titles = json.loads(titles_file.read_text("utf-8")) if titles_file.exists() else {}
    INDEX.mkdir(exist_ok=True)
    n_pages = n_docs = 0
    skipped = []
    with open(INDEX / "pages.jsonl", "w", encoding="utf-8") as out:
        for pdf in sorted(DOCS.glob("*.pdf")):
            try:
                doc = pymupdf.open(pdf)
            except Exception as e:  # пустой или битый файл
                skipped.append(f"{pdf.name} ({e.__class__.__name__})")
                continue
            title = titles.get(pdf.name, pdf.stem)
            pages = []
            for i, page in enumerate(doc):
                text = fix_mojibake(" ".join(page.get_text().split()))
                if len(text) >= 40:
                    pages.append({"file": pdf.name, "title": title, "page": i + 1, "text": text})
            if not pages:
                skipped.append(f"{pdf.name} (нет текста — скан, нужен OCR)")
                continue
            for p in pages:
                out.write(json.dumps(p, ensure_ascii=False) + "\n")
            n_docs += 1
            n_pages += len(pages)
    print(f"Готово: {n_docs} документов, {n_pages} страниц -> index/pages.jsonl")
    for s in skipped:
        print("  пропущен:", s)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
