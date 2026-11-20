"""BM25 keyword search for Burmese.

Burmese has no spaces between words, so text is split into syllables (app.utils.myanmar)
and indexed as syllable unigrams + bigrams. This needs no model, works with spelling
variants better than exact-word search, and backs up the embedding search, whose
Burmese quality is only moderate.
"""

import math
from collections import Counter

import numpy as np

from app.utils.myanmar import segment_syllables

# Question words and particles that carry no topic (they would match every passage).
STOP_SYLLABLES = frozenset(
    "ဘာ လဲ ဆို တာ ပါ တယ် သည် ၏ နဲ့ နှင့် ကို က မှာ တွင် ဘယ် လို လောက် ရဲ့ ပေး ရှင်း ပြ "
    "ရ မ လား သလဲ ဖြစ် ခြင်း များ တွေ နိုင် ။ ၊ ? ! . ,".split()
)


def tokenize(text: str) -> list[str]:
    syllables = [s.lower() for s in segment_syllables(text) if s.strip()]
    content = [s for s in syllables if s not in STOP_SYLLABLES]
    bigrams = [f"{a}{b}" for a, b in zip(syllables, syllables[1:], strict=False)]
    return content + [b for b in bigrams if not set(b) <= set("။၊?!.,")]


class BM25Index:
    def __init__(self, documents: list[str], *, k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs = [Counter(tokenize(d)) for d in documents]
        self.lengths = np.array([sum(d.values()) for d in self.docs], dtype=np.float32)
        self.avg_length = float(self.lengths.mean()) if len(self.docs) else 0.0
        df: Counter[str] = Counter()
        for doc in self.docs:
            df.update(doc.keys())
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query: str) -> np.ndarray:
        result = np.zeros(len(self.docs), dtype=np.float32)
        terms = set(tokenize(query))
        for i, doc in enumerate(self.docs):
            norm = self.k1 * (1 - self.b + self.b * self.lengths[i] / (self.avg_length or 1))
            for term in terms:
                tf = doc.get(term)
                if tf:
                    result[i] += self.idf[term] * tf * (self.k1 + 1) / (tf + norm)
        return result
