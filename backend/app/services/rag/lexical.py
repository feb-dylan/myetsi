"""BM25 keyword search for Burmese.

Burmese has no spaces between words, so text is split into syllables (app.utils.myanmar)
and indexed as syllable unigrams + bigrams. This needs no model, works with spelling
variants better than exact-word search, and backs up the embedding search, whose
Burmese quality is only moderate.
"""

import math
import re
from collections import Counter
from collections.abc import Callable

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


# English: words instead of syllables. Common function and question words carry no topic.
STOP_WORDS = frozenset(
    "a an the is are was were be been being am do does did of to in on at by for with from "
    "and or but if then than that this these those it its as into about what which who whom "
    "whose why how when where there here can could will would should may might must shall "
    "i you he she we they me him her us them my your our their please tell explain give "
    "describe say said mean means meaning called call some any all each other such so not "
    "no yes also just very more most much many".split()
)
_WORD = re.compile(r"[a-z0-9]+")


def _stem(word: str) -> str:
    """Very light stemming so "strands" matches "strand" and "proteins" matches "protein"."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def tokenize_english(text: str) -> list[str]:
    words = [_stem(w) for w in _WORD.findall(text.lower())]
    content = [w for w in words if w not in STOP_WORDS]
    bigrams = [f"{a} {b}" for a, b in zip(content, content[1:], strict=False)]
    return content + bigrams


def tokenizer_for(language: str) -> Callable[[str], list[str]]:
    return tokenize_english if language == "en" else tokenize


class BM25Index:
    def __init__(
        self,
        documents: list[str],
        *,
        k1: float = 1.5,
        b: float = 0.75,
        language: str = "my",
    ):
        self.k1, self.b = k1, b
        self.tokenize = tokenizer_for(language)
        self.docs = [Counter(self.tokenize(d)) for d in documents]
        self.lengths = np.array([sum(d.values()) for d in self.docs], dtype=np.float32)
        self.avg_length = float(self.lengths.mean()) if len(self.docs) else 0.0
        df: Counter[str] = Counter()
        for doc in self.docs:
            df.update(doc.keys())
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query: str) -> np.ndarray:
        result = np.zeros(len(self.docs), dtype=np.float32)
        terms = set(self.tokenize(query))
        for i, doc in enumerate(self.docs):
            norm = self.k1 * (1 - self.b + self.b * self.lengths[i] / (self.avg_length or 1))
            for term in terms:
                tf = doc.get(term)
                if tf:
                    result[i] += self.idf[term] * tf * (self.k1 + 1) / (tf + norm)
        return result
