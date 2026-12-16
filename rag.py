"""Вопрос -> ключевые слова (ИИ) -> поиск страниц -> ответ ИИ только по найденным страницам, со ссылками."""
import json
import logging
import re

import httpx

from common import CFG, env
from search import Index

API = "https://openrouter.ai/api/v1/chat/completions"

EXPAND = """Ты помогаешь искать по инструкциям к котлам, колонкам, кондиционерам и насосам.
Список документов:
{titles}

Вопрос пользователя: «{q}»

Верни JSON без пояснений:
{{"device": "название документа из списка, если вопрос явно про него, иначе пустая строка",
  "keywords": "10-20 слов для поиска: термины из вопроса, их синонимы ТЕХНИЧЕСКИМ языком инструкций (не зажигается -> воспламенение, розжиг, отсутствие горения) и название раздела, где это обычно описано (возможные неисправности и методы устранения, техническое обслуживание, порядок работы) — на русском И украинском; коды ошибок как в вопросе"}}"""

ANSWER = """Ты — помощник по технической документации. Отвечай ТОЛЬКО по фрагментам инструкций ниже.
Правила:
- Язык ответа — как у вопроса (русский или украинский).
- Коротко и по делу: 2–8 строк, шаги списком, если это порядок действий. Без markdown-заголовков и без **.
- После каждого факта ставь номер фрагмента в квадратных скобках, например [2].
- Если во фрагментах ответа нет — так и скажи одной фразой и предложи уточнить модель. Ничего не выдумывай.
- Если речь о работе с газом, разборке или ремонте — добавь одну строку: обращаться к сертифицированному мастеру.

Фрагменты:
{ctx}

Вопрос: {q}"""


class Assistant:
    def __init__(self):
        self.index = Index()
        self.key = env("OPENROUTER_KEY")
        if not self.key:
            raise SystemExit("Нет ключа: задайте переменную окружения OPENROUTER_KEY")
        self.http = httpx.Client(timeout=60)

    def _chat(self, prompt: str, max_tokens: int) -> str:
        r = self.http.post(API, headers={"Authorization": f"Bearer {self.key}"}, json={
            "model": CFG["model"], "max_tokens": max_tokens, "temperature": 0.1,
            "reasoning": {"enabled": False},  # без «размышлений»: быстрее и дешевле
            "messages": [{"role": "user", "content": prompt}],
        })
        r.raise_for_status()
        msg = r.json()["choices"][0]["message"]
        if not msg.get("content"):
            raise RuntimeError(f"Пустой ответ модели: {json.dumps(r.json(), ensure_ascii=False)[:800]}")
        return msg["content"].strip()

    def expand(self, q: str) -> dict:
        for _ in range(2):  # один повтор: изредка модель отвечает не JSON или сеть рвётся
            try:
                raw = self._chat(EXPAND.format(titles="\n".join(self.index.titles()), q=q), 400)
                return json.loads(re.search(r"\{.*\}", raw, re.S).group())
            except Exception as e:
                err = e
        logging.getLogger("rag").warning("расширение запроса не удалось: %r", err)
        return {"device": "", "keywords": ""}  # без расширения поиск всё равно работает

    def ask(self, q: str) -> dict:
        ex = self.expand(q)
        query = f"{q} {ex.get('keywords', '')} {ex.get('device', '')}"
        hits = self.index.search(query, k=CFG["top_k"] * 3)
        dev = ex.get("device") or ""
        if dev and any(h["title"] == dev for h in hits):  # вопрос про конкретный прибор — берём его страницы
            hits = [h for h in hits if h["title"] == dev] + [h for h in hits if h["title"] != dev]
        hits = hits[: CFG["top_k"]]
        if not hits:
            return {"answer": "В инструкциях ничего не нашёл. Уточните модель прибора или переформулируйте вопрос.",
                    "sources": [], "cited": []}
        ctx = "\n\n".join(f"[{i + 1}] {h['title']}, стр. {h['page']}:\n{h['text'][:CFG['max_page_chars']]}"
                          for i, h in enumerate(hits))
        answer = self._chat(ANSWER.format(ctx=ctx, q=q), 1200)
        cited = []
        for n in re.findall(r"\[(\d+)\]", answer):
            i = int(n) - 1
            if 0 <= i < len(hits) and i not in cited:
                cited.append(i)
        return {"answer": answer, "sources": hits, "cited": cited, "expanded": ex}
