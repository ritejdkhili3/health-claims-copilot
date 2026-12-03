"""Benchmark Text-to-Cypher : précision d'exécution par niveau de difficulté.

Une réponse est correcte si les RÉSULTATS de la requête générée sont identiques à ceux de la requête de référence
(on compare les valeurs, pas le texte du Cypher ni le nom des colonnes).
Usage : python -m eval.run_eval  → eval/report.json
"""
import json
from collections import defaultdict
from pathlib import Path

from dotenv import load_dotenv

from claims import db
from claims.llm import OpenAICompatible
from claims.text2cypher import generate_cypher

HERE = Path(__file__).parent


def normalise(rows: list[dict]) -> list[tuple]:
    def val(v):
        return round(v, 2) if isinstance(v, float) else str(v)

    return sorted(tuple(sorted(val(v) for v in r.values())) for r in rows)


def main() -> None:
    load_dotenv()
    llm = OpenAICompatible()
    questions = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
    details, stats = [], defaultdict(lambda: {"ok": 0, "total": 0, "essais": 0})
    for q in questions:
        attendu = normalise(db.read(q["reference"]))
        cypher, lignes, essais, erreurs, valide = generate_cypher(q["question"], llm)
        ok = valide and normalise(lignes) == attendu
        s = stats[q["difficulte"]]
        s["ok"] += ok
        s["total"] += 1
        s["essais"] += essais
        details.append({**q, "cypher_genere": cypher, "correct": ok, "essais": essais, "erreurs": erreurs})
        print(f"{'✅' if ok else '❌'} [{q['difficulte']}] {q['question']}")

    resume = {d: {"precision": round(s["ok"] / s["total"], 2), "essais_moyens": round(s["essais"] / s["total"], 2)}
              for d, s in stats.items()}
    total = sum(s["ok"] for s in stats.values()) / len(questions)
    report = {"modele": llm.model, "precision_globale": round(total, 2), "par_difficulte": resume,
              "tokens": llm.tokens, "details": details}
    (HERE / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "details"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
