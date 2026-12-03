"""Tests unitaires : aucune base ni LLM nécessaire."""
import json
from pathlib import Path

import pytest

from claims import cypher_guard
from claims.checks import evaluer
from claims.retriever import retrieve

ROOT = Path(__file__).resolve().parent.parent


# --- Garde-fou Cypher -------------------------------------------------------
@pytest.mark.parametrize("q", [
    "MATCH (a:Assure) DETACH DELETE a RETURN 1",
    "MATCH (a:Assure) SET a.age = 0 RETURN a",
    "CREATE (x:Assure {id:'hack'}) RETURN x",
    "MERGE (a:Assure {id:'A001'}) RETURN a",
    "CALL dbms.components() YIELD name RETURN name",
    "MATCH (a:Assure) RETURN a; MATCH (n) DELETE n",
])
def test_guard_refuse_ecritures(q):
    assert not cypher_guard.check(q).ok


def test_guard_detecte_label_et_relation_inventes():
    v = cypher_guard.check("MATCH (p:Patient)-[:A_CONSULTE]->(m:Medecin) RETURN p")
    assert not v.ok
    assert any("Patient" in e for e in v.erreurs) and any("A_CONSULTE" in e for e in v.erreurs)


def test_guard_ignore_mots_cles_dans_les_chaines():
    assert cypher_guard.check("MATCH (p:Produit) WHERE p.nom = 'SET DELETE' RETURN p.nom").ok


def test_guard_ajoute_limit():
    v = cypher_guard.check("MATCH (a:Assure) RETURN a.id")
    assert v.ok and v.cypher.endswith("LIMIT 100")
    assert cypher_guard.check("MATCH (a:Assure) RETURN a.id LIMIT 5").cypher.endswith("LIMIT 5")


def test_extract_bloc_cypher():
    assert cypher_guard.extract("Voici :\n```cypher\nMATCH (a:Assure) RETURN a;\n```") == "MATCH (a:Assure) RETURN a"


def test_exemples_et_references_respectent_le_garde_fou():
    queries = [e["cypher"] for e in json.loads((ROOT / "claims/few_shots.json").read_text(encoding="utf-8"))]
    queries += [e["reference"] for e in json.loads((ROOT / "eval/questions.json").read_text(encoding="utf-8"))]
    for q in queries:
        assert cypher_guard.check(q).ok, q


# --- RAG sur le schéma ------------------------------------------------------
def test_retriever_trouve_la_relation_utile():
    schema_parts, examples = retrieve("Quels médicaments interagissent avec l'aspirine ?")
    assert any("INTERAGIT_AVEC" in s for s in schema_parts)
    assert "interagissent" in examples[0]["question"]


# --- Règles de cohérence ----------------------------------------------------
def ctx(**kw):
    base = {"assure": {"sexe": "F", "age": 40}, "medecin": {"specialite": "Médecine générale"},
            "contrat": {"plafond_annuel": 800, "formule": "Essentiel"}, "produits": [], "interactions": [],
            "rembourse_annee": 100.0, "doublons": []}
    base.update(kw)
    return base


def types(c):
    return [a.type for a in evaluer(c)]


def test_bulletin_sans_probleme():
    assert types(ctx(produits=[{"nom": "Paracétamol", "age_min": 15}])) == []


def test_regles_sexe_age_prescripteur():
    assert types(ctx(produits=[{"nom": "Tamsulosine", "sexe_requis": "M"}])) == ["sexe"]
    assert types(ctx(produits=[{"nom": "Sirop enfant", "age_max": 12}])) == ["age"]
    assert types(ctx(produits=[{"nom": "Isotrétinoïne", "specialites_autorisees": ["Dermatologie"]}])) == ["prescripteur"]


def test_regles_interaction_plafond_doublon():
    c = ctx(interactions=[{"a": "X", "b": "Y", "gravite": "contre-indication", "risque": "r"}],
            rembourse_annee=900.0, doublons=["B0002"])
    anomalies = evaluer(c)
    assert [a.type for a in anomalies] == ["interaction", "plafond", "doublon"]
    assert anomalies[0].gravite == "bloquante"
