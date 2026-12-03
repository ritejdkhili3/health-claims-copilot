"""RAG sur le schéma : on ne donne au LLM que les morceaux de schéma et les exemples utiles à la question.

Moins de tokens dans le prompt, et moins de confusion sur un grand schéma.
TF-IDF suffit pour un petit schéma ; on peut le remplacer par des embeddings (FAISS / Qdrant) sur un grand.
"""
import json
from functools import lru_cache
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from claims import schema

EXAMPLES_PATH = Path(__file__).resolve().parent / "few_shots.json"


@lru_cache
def _examples() -> list[dict]:
    return json.loads(EXAMPLES_PATH.read_text(encoding="utf-8"))


@lru_cache
def _index():
    docs = schema.chunks() + [e["question"] for e in _examples()]
    # n-grammes de caractères : robustes aux variantes (interagir, interagissent, interaction...)
    vec = TfidfVectorizer(strip_accents="unicode", lowercase=True, analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
    return vec, vec.fit_transform(docs)


def retrieve(question: str, k_schema: int = 6, k_examples: int = 3) -> tuple[list[str], list[dict]]:
    vec, matrix = _index()
    scores = cosine_similarity(vec.transform([question]), matrix)[0]
    n = len(schema.chunks())
    best_schema = sorted(range(n), key=lambda i: -scores[i])[:k_schema]
    best_ex = sorted(range(n, len(scores)), key=lambda i: -scores[i])[:k_examples]
    return [schema.chunks()[i] for i in sorted(best_schema)], [_examples()[i - n] for i in best_ex]
