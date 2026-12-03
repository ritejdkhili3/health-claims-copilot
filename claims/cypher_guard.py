"""Garde-fou sur le Cypher généré par le LLM, AVANT exécution.

1. Lecture seule : aucune clause d'écriture ni procédure d'administration.
2. Schéma : chaque label et chaque type de relation doit exister (attrape les hallucinations).
3. Taille : ajoute LIMIT si absent.
Les erreurs sont renvoyées au LLM pour qu'il corrige sa requête.
La transaction Neo4j est en plus ouverte en lecture seule (défense en profondeur).
"""
import re
from dataclasses import dataclass, field

from claims.schema import NODES, RELATIONS

WRITE = re.compile(r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|LOAD\s+CSV|FOREACH)\b", re.I)
PROCS = re.compile(r"\bCALL\s+(dbms|db\.create|apoc\.(create|merge|refactor|periodic|load|export))", re.I)
STRINGS = re.compile(r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"")
REL_TYPES = re.compile(r"\[[^\]]*?:\s*([A-Za-z_|:\s!]+?)\s*(?:\*[\d.]*)?\s*(?:\{[^\]]*)?\]")
NODE_LABELS = re.compile(r"\(\s*[A-Za-z_]\w*\s*:\s*([A-Za-z_][\w:|]*)|\(\s*:\s*([A-Za-z_][\w:|]*)")


@dataclass
class Verdict:
    ok: bool
    cypher: str
    erreurs: list[str] = field(default_factory=list)


def extract(text: str) -> str:
    """Récupère la requête dans la réponse du LLM (bloc ```cypher``` ou texte brut)."""
    m = re.search(r"```(?:cypher)?\s*(.*?)```", text, re.S | re.I)
    return (m.group(1) if m else text).strip().rstrip(";").strip()


def check(cypher: str, default_limit: int = 100) -> Verdict:
    code = STRINGS.sub("''", cypher)  # on ignore le contenu des chaînes ('SET' dans un nom, etc.)
    erreurs = []
    if ";" in code:
        erreurs.append("Une seule requête à la fois.")
    if WRITE.search(code) or PROCS.search(code):
        erreurs.append("Requête refusée : seules les lectures (MATCH ... RETURN) sont autorisées.")
    if not re.search(r"\bRETURN\b", code, re.I):
        erreurs.append("La requête doit contenir RETURN.")

    for groups in NODE_LABELS.findall(code):
        for label in re.split(r"[:|]", groups[0] or groups[1]):
            if label and label not in NODES:
                erreurs.append(f"Label inconnu : {label}. Labels valides : {', '.join(NODES)}.")
    for group in REL_TYPES.findall(code):
        for rel in re.split(r"[|:!\s]+", group):
            if rel and rel not in RELATIONS:
                erreurs.append(f"Relation inconnue : {rel}. Relations valides : {', '.join(RELATIONS)}.")

    if not erreurs and not re.search(r"\bLIMIT\s+\d+\s*$", code, re.I):
        cypher = f"{cypher}\nLIMIT {default_limit}"
    return Verdict(ok=not erreurs, cypher=cypher, erreurs=sorted(set(erreurs)))
