"""Question en français → Cypher → données → réponse.

    question ─► RAG schéma + exemples ─► LLM (Cypher) ─► garde-fou ─► Neo4j (lecture) ─► LLM (réponse)
                                              ▲               │ erreur        │ erreur
                                              └───── correction (2 essais max) ◄┘
"""
import json
import time
from dataclasses import asdict, dataclass, field

from claims import cypher_guard, db
from claims.llm import LLM
from claims.retriever import retrieve

SYSTEM_CYPHER = """Tu traduis des questions de gestionnaires d'assurance santé en requêtes Cypher pour Neo4j.
Règles :
- Utilise UNIQUEMENT les labels, relations et propriétés du schéma fourni.
- Lecture seule : MATCH / OPTIONAL MATCH / WITH / RETURN / ORDER BY / LIMIT.
- Les dates sont des objets date : utilise b.date.year, b.date.month, ou date('2025-01-01').
- Donne des alias clairs aux colonnes retournées.
Réponds uniquement avec la requête dans un bloc ```cypher```."""

SYSTEM_ANSWER = """Tu es l'assistant d'un gestionnaire d'assurance santé. Réponds en français, de façon courte et précise,
uniquement à partir des résultats fournis. Si les résultats sont vides, dis-le. N'invente aucun chiffre."""

MAX_ESSAIS = 3


@dataclass
class Resultat:
    question: str
    cypher: str = ""
    lignes: list = field(default_factory=list)
    reponse: str = ""
    valide: bool = False
    essais: int = 0
    erreurs: list = field(default_factory=list)
    duree_s: float = 0.0


def _prompt(question: str) -> str:
    schema_parts, examples = retrieve(question)
    ex = "\n\n".join(f"Question : {e['question']}\n```cypher\n{e['cypher']}\n```" for e in examples)
    return f"Schéma pertinent :\n" + "\n".join(schema_parts) + f"\n\nExemples :\n{ex}\n\nQuestion : {question}"


def generate_cypher(question: str, llm: LLM) -> tuple[str, list, int, list, bool]:
    """Génère, valide et exécute ; renvoie (cypher, lignes, essais, erreurs rencontrées, succès)."""
    user = _prompt(question)
    erreurs: list[str] = []
    for essai in range(1, MAX_ESSAIS + 1):
        cypher = cypher_guard.extract(llm(SYSTEM_CYPHER, user))
        verdict = cypher_guard.check(cypher)
        if verdict.ok:
            try:
                return verdict.cypher, db.read(verdict.cypher), essai, erreurs, True
            except Exception as e:  # erreur de syntaxe ou d'exécution Neo4j
                probleme = [f"Erreur Neo4j : {str(e)[:300]}"]
        else:
            probleme = verdict.erreurs
        erreurs += probleme
        user = (f"{_prompt(question)}\n\nTa requête précédente :\n```cypher\n{cypher}\n```\n"
                f"Problèmes :\n- " + "\n- ".join(probleme) + "\nCorrige la requête.")
    return cypher, [], MAX_ESSAIS, erreurs, False


def ask(question: str, llm: LLM) -> Resultat:
    t0 = time.perf_counter()
    res = Resultat(question)
    res.cypher, res.lignes, res.essais, res.erreurs, res.valide = generate_cypher(question, llm)
    if not res.valide:
        res.reponse = "Je n'ai pas réussi à construire une requête valide pour cette question."
    else:
        data = json.dumps(res.lignes[:50], ensure_ascii=False, default=str)
        res.reponse = llm(SYSTEM_ANSWER, f"Question : {question}\nRequête : {res.cypher}\nRésultats : {data}")
    res.duree_s = round(time.perf_counter() - t0, 2)
    return res


def as_dict(res: Resultat) -> dict:
    return asdict(res)
