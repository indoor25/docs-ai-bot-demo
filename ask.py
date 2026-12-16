"""Проверка из командной строки: python ask.py "Oberon ошибка E01 что делать?" """
import sys

from rag import Assistant

sys.stdout.reconfigure(encoding="utf-8")
a = Assistant()
for q in sys.argv[1:] or [input("Вопрос: ")]:
    r = a.ask(q)
    print(f"\n=== {q}\n(поиск: {r.get('expanded')})\n{r['answer']}\n-- источники:")
    for i, h in enumerate(r["sources"]):
        mark = "*" if i in r["cited"] else " "
        print(f" {mark}[{i + 1}] {h['title']}, стр. {h['page']} (score {h['score']})")
