"""Contrôles de cohérence d'un bulletin de soin.

Principe : les RÈGLES décident (déterministe, testable, auditable) ; le LLM ne sert qu'à expliquer.
"""
from dataclasses import asdict, dataclass

from claims import db


@dataclass
class Anomalie:
    type: str
    gravite: str  # 'bloquante' | 'à vérifier'
    message: str


CONTEXTE = """
MATCH (b:Bulletin {id: $id})-[:CONCERNE]->(a:Assure)
OPTIONAL MATCH (b)-[:PRESCRIT_PAR]->(m:Medecin)
OPTIONAL MATCH (a)-[:SOUSCRIT]->(c:Contrat)
OPTIONAL MATCH (b)-[:CONTIENT]->(p:Produit)
WITH b, a, m, c, collect(p {.*}) AS produits
OPTIONAL MATCH (p1:Produit)-[i:INTERAGIT_AVEC]-(p2:Produit)
WHERE p1.id IN [x IN produits | x.id] AND p2.id IN [x IN produits | x.id] AND p1.id < p2.id
WITH b, a, m, c, produits, collect({a: p1.nom, b: p2.nom, gravite: i.gravite, risque: i.risque}) AS interactions
OPTIONAL MATCH (autre:Bulletin)-[:CONCERNE]->(a)
WHERE autre.date.year = b.date.year AND autre.etat <> 'rejeté'
WITH b, a, m, c, produits, interactions, sum(autre.rembourse) AS rembourse_annee,
     [x IN collect(autre) WHERE x.id <> b.id AND x.date = b.date AND x.montant = b.montant | x.id] AS doublons
RETURN b {.*, date: toString(b.date)} AS bulletin, a {.*, date_naissance: toString(a.date_naissance)} AS assure,
       m {.*} AS medecin, c {.*} AS contrat, produits,
       [x IN interactions WHERE x.a IS NOT NULL] AS interactions, rembourse_annee, doublons
"""


def contexte(bulletin_id: str) -> dict | None:
    rows = db.read(CONTEXTE, {"id": bulletin_id})
    return rows[0] if rows else None


def evaluer(ctx: dict) -> list[Anomalie]:
    """Fonction pure : prend le contexte d'un bulletin et renvoie les anomalies."""
    out: list[Anomalie] = []
    a, m, c = ctx["assure"], ctx.get("medecin") or {}, ctx.get("contrat") or {}

    for p in ctx["produits"]:
        if p.get("sexe_requis") and p["sexe_requis"] != a["sexe"]:
            out.append(Anomalie("sexe", "bloquante",
                                f"{p['nom']} est réservé au sexe {p['sexe_requis']}, l'assuré est de sexe {a['sexe']}."))
        if p.get("age_min") is not None and a["age"] < p["age_min"]:
            out.append(Anomalie("age", "bloquante", f"{p['nom']} : âge minimum {p['age_min']} ans, l'assuré a {a['age']} ans."))
        if p.get("age_max") is not None and a["age"] > p["age_max"]:
            out.append(Anomalie("age", "bloquante", f"{p['nom']} : âge maximum {p['age_max']} ans, l'assuré a {a['age']} ans."))
        specs = p.get("specialites_autorisees") or []
        if specs and m.get("specialite") not in specs:
            out.append(Anomalie("prescripteur", "bloquante",
                                f"{p['nom']} doit être prescrit par : {', '.join(specs)} (prescripteur : {m.get('specialite')})."))

    for i in ctx.get("interactions", []):
        out.append(Anomalie("interaction", "bloquante" if i["gravite"] == "contre-indication" else "à vérifier",
                            f"{i['a']} + {i['b']} : {i['gravite']}, {i['risque']}."))

    plafond = c.get("plafond_annuel")
    if plafond is not None and ctx.get("rembourse_annee", 0) > plafond:
        out.append(Anomalie("plafond", "à vérifier",
                            f"Remboursements de l'année : {ctx['rembourse_annee']:.2f} € pour un plafond de {plafond} € "
                            f"(formule {c.get('formule')})."))

    if ctx.get("doublons"):
        out.append(Anomalie("doublon", "à vérifier",
                            f"Même assuré, même date et même montant que : {', '.join(ctx['doublons'])}."))
    return out


def controler(bulletin_id: str) -> dict:
    ctx = contexte(bulletin_id)
    if ctx is None:
        return {"bulletin": bulletin_id, "erreur": "bulletin introuvable"}
    anomalies = evaluer(ctx)
    return {"bulletin": bulletin_id, "statut": "OK" if not anomalies else "ANOMALIES",
            "anomalies": [asdict(x) for x in anomalies]}


def scanner(limit: int = 2000) -> list[dict]:
    """Contrôle tous les bulletins en attente et renvoie ceux qui posent problème."""
    ids = [r["id"] for r in db.read(
        "MATCH (b:Bulletin) WHERE b.etat = 'en_attente' RETURN b.id AS id ORDER BY id LIMIT $l", {"l": limit})]
    return [r for r in (controler(i) for i in ids) if r.get("statut") == "ANOMALIES"]
