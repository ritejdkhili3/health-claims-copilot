"""Tests d'intégration avec un vrai Neo4j (ignorés si la base n'est pas joignable).
En CI, Neo4j tourne comme service GitHub Actions."""
import asyncio
import json
import sys
from pathlib import Path

import pytest

from claims import db

ROOT = Path(__file__).resolve().parent.parent

try:
    db.read("RETURN 1 AS ok")
    NEO4J = True
except Exception:
    NEO4J = False

pytestmark = pytest.mark.skipif(not NEO4J, reason="Neo4j non disponible")


@pytest.fixture(scope="module", autouse=True)
def graphe():
    from data.seed import generate, load

    load(generate())


ATTENDU = {"X001": "sexe", "X002": "sexe", "X003": "age", "X004": "prescripteur", "X005": "interaction",
           "X006": "interaction", "X007": "plafond", "X009": "doublon"}


def test_scanner_retrouve_toutes_les_anomalies_injectees():
    from claims.checks import scanner

    trouves = {r["bulletin"]: {a["type"] for a in r["anomalies"]} for r in scanner()}
    for bulletin, type_ in ATTENDU.items():
        assert type_ in trouves.get(bulletin, set()), bulletin


def test_lecture_seule_imposee_par_neo4j():
    with pytest.raises(Exception):
        db.read("CREATE (:Assure {id: 'pirate'})")
    assert db.read("MATCH (a:Assure {id: 'pirate'}) RETURN count(a) AS n")[0]["n"] == 0


def test_requetes_de_reference_executables():
    for e in json.loads((ROOT / "eval/questions.json").read_text(encoding="utf-8")):
        db.read(e["reference"])
    for e in json.loads((ROOT / "claims/few_shots.json").read_text(encoding="utf-8")):
        db.read(e["cypher"])


class FauxLLM:
    """Simule un LLM qui se trompe d'abord (label inventé), puis corrige grâce au retour du garde-fou."""

    def __init__(self):
        self.reponses = iter([
            "```cypher\nMATCH (p:Patient) RETURN count(p) AS nb\n```",
            "```cypher\nMATCH (a:Assure) RETURN count(a) AS nb\n```",
            "Il y a 120 assurés.",
        ])
        self.prompts = []

    def __call__(self, system, user):
        self.prompts.append(user)
        return next(self.reponses)


def test_text2cypher_boucle_de_correction():
    from claims.text2cypher import ask

    llm = FauxLLM()
    res = ask("Combien y a-t-il d'assurés ?", llm)
    assert res.valide and res.essais == 2
    assert res.lignes == [{"nb": 120}]
    assert "Label inconnu : Patient" in llm.prompts[1]  # l'erreur a bien été renvoyée au LLM
    assert res.reponse == "Il y a 120 assurés."


def test_serveur_mcp_via_stdio():
    from langchain_mcp_adapters.client import MultiServerMCPClient

    async def run():
        client = MultiServerMCPClient({"sante": {"command": sys.executable, "args": ["-m", "mcp_server.server"],
                                                 "transport": "stdio", "cwd": str(ROOT)}})
        tools = {t.name: t for t in await client.get_tools()}
        refus = await tools["read_cypher"].ainvoke({"query": "MATCH (n) DETACH DELETE n RETURN 1"})
        controle = await tools["controler_bulletin"].ainvoke({"bulletin_id": "X004"})
        return set(tools), str(refus), str(controle)

    noms, refus, controle = asyncio.run(run())
    assert {"get_schema", "read_cypher", "controler_bulletin", "bulletins_suspects"} <= noms
    assert "lectures" in refus
    assert "prescripteur" in controle


def test_api():
    from fastapi.testclient import TestClient

    from api.main import app

    c = TestClient(app)
    assert c.get("/health").json()["neo4j"] is True
    assert c.get("/bulletins/X006/controle").json()["anomalies"][0]["gravite"] == "bloquante"
    assert c.get("/bulletins/INCONNU/controle").status_code == 404
    assert {b["bulletin"] for b in c.get("/anomalies?type=sexe").json()["bulletins"]} == {"X001", "X002"}
