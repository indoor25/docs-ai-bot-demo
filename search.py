"""Поиск страниц по индексу: BM25 с простым «стеммингом» (обрезка слов), без внешних сервисов."""
import json
import math
import re
from collections import Counter

from common import ROOT

# Похожие кириллические буквы в кодах ошибок: «Е03» (кириллица) == «E03» (латиница)
LOOKALIKE = str.maketrans("аевкмнорстхі", "aebkmhopctxi")
STOP = set("""и в во не что он на я с со как а то все она так его но да ты к у же вы за бы по только ее мне было вот от меня
еще нет о из ему теперь когда даже ну вдруг ли если уже или ни быть был него до вас нибудь опять уж вам ведь там потом себя
ничего ей может они тут где есть надо ней для мы тебя их чем была сам чтоб без будто чего раз тоже себе под будет ж тогда кто
этот того потому этого какой совсем ним здесь этом один почти мой тем чтобы нее сейчас были куда зачем всех никогда можно при
наконец два об другой хоть после над больше тот через эти нас про всего них какая много разве три эту моя впрочем хорошо свою
этой перед иногда лучше чуть том нельзя такой им более всегда конечно всю между та це що як та і й з до на не від для за при
або чи але його її їх він вона воно вони ми ви ти я є був була було були буде бути цей ця ці той також дуже так ні щоб коли
який яка яке які the a an of to and in for is on with""".split())


def tokens(text: str) -> list[str]:
    out = []
    for w in re.findall(r"[^\W_]+", text.lower().replace("ё", "е")):
        if w in STOP:
            continue
        if any(c.isdigit() for c in w):  # коды ошибок и модели: E03, 24F, F28
            w = w.translate(LOOKALIKE)
            out.append(w)
            digits = re.sub(r"\D", "", w)
            if digits and digits != w:
                out.append(digits)  # «E03» найдёт и «03»
        elif len(w) > 1:
            out.append(w[:6])  # грубый стемминг: давление/давления -> давлен
    return out


class Index:
    def __init__(self):
        self.pages = [json.loads(l) for l in open(ROOT / "index" / "pages.jsonl", encoding="utf-8")]
        self.tf = []
        df = Counter()
        for p in self.pages:
            # название документа учитываем с весом 3: «Oberon давление» найдёт страницы Oberon
            c = Counter(tokens(p["text"]) + tokens(p["title"]) * 3)
            self.tf.append(c)
            df.update(c.keys())
        n = len(self.pages)
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}
        self.lens = [sum(c.values()) for c in self.tf]
        self.avg = sum(self.lens) / n

    def search(self, query: str, k: int = 6, k1: float = 1.4, b: float = 0.75) -> list[dict]:
        q = Counter(tokens(query))
        scores = []
        for i, tf in enumerate(self.tf):
            s = 0.0
            for t, qn in q.items():
                f = tf.get(t)
                if f:
                    s += qn * self.idf[t] * f * (k1 + 1) / (f + k1 * (1 - b + b * self.lens[i] / self.avg))
            if s > 0:
                scores.append((s, i))
        scores.sort(reverse=True)
        return [{**self.pages[i], "score": round(s, 2)} for s, i in scores[:k]]

    def titles(self) -> list[str]:
        return sorted({p["title"] for p in self.pages})
