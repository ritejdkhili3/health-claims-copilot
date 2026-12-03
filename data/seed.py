"""Génère un graphe d'assurance santé SYNTHÉTIQUE dans Neo4j, avec des anomalies injectées volontairement.

Usage : python -m data.seed
Les produits et interactions servent uniquement à la démonstration : ce n'est pas une référence médicale.
"""
import random
from datetime import date, timedelta

from claims import db

PRODUITS = [
    # id, nom, dci, categorie, sexe_requis, age_min, age_max, specialites_autorisees, prix
    ("P01", "Paracétamol 1 g", "paracétamol", "Antalgique", None, 15, None, [], 3),
    ("P02", "Paracétamol sirop enfant", "paracétamol", "Antalgique", None, None, 12, [], 4),
    ("P03", "Amoxicilline 1 g", "amoxicilline", "Antibiotique", None, None, None, [], 7),
    ("P04", "Pilule œstroprogestative", "lévonorgestrel + éthinylestradiol", "Contraception", "F", 12, 55, [], 9),
    ("P05", "Tamsulosine 0,4 mg", "tamsulosine", "Urologie", "M", 18, None, [], 12),
    ("P06", "Isotrétinoïne 20 mg", "isotrétinoïne", "Dermatologie", None, 12, None, ["Dermatologie"], 25),
    ("P07", "Warfarine 5 mg", "warfarine", "Anticoagulant", None, 18, None, [], 6),
    ("P08", "Aspirine 500 mg", "acide acétylsalicylique", "Antalgique", None, 16, None, [], 3),
    ("P09", "Simvastatine 20 mg", "simvastatine", "Hypolipémiant", None, 18, None, [], 8),
    ("P10", "Clarithromycine 500 mg", "clarithromycine", "Antibiotique", None, 12, None, [], 11),
]
INTERACTIONS = [
    ("P07", "P08", "majeure", "risque hémorragique augmenté"),
    ("P09", "P10", "contre-indication", "risque d'atteinte musculaire (rhabdomyolyse)"),
]
SPECIALITES = ["Médecine générale"] * 4 + ["Dermatologie", "Pédiatrie", "Cardiologie", "Gynécologie"]
FORMULES = {"Essentiel": 800, "Confort": 1500, "Premium": 3000}


def _age(naissance: date, ref: date = date(2026, 6, 30)) -> int:
    return ref.year - naissance.year - ((ref.month, ref.day) < (naissance.month, naissance.day))


def generate(seed: int = 7, n_assures: int = 120, n_bulletins: int = 900) -> dict:
    rng = random.Random(seed)
    assures, contrats = [], []
    for i in range(1, n_assures + 1):
        naissance = date(1950, 1, 1) + timedelta(days=rng.randint(0, 27000))
        formule = rng.choice(list(FORMULES))
        assures.append({"id": f"A{i:03d}", "nom": f"Assuré {i:03d}", "sexe": rng.choice("FM"),
                        "date_naissance": naissance.isoformat(), "age": _age(naissance), "contrat": f"C{i:03d}"})
        contrats.append({"id": f"C{i:03d}", "formule": formule, "plafond_annuel": FORMULES[formule]})
    medecins = [{"id": f"M{i:02d}", "nom": f"Dr {i:02d}", "specialite": rng.choice(SPECIALITES)} for i in range(1, 31)]
    by_spec = {}
    for m in medecins:
        by_spec.setdefault(m["specialite"], []).append(m)
    prix = {p[0]: p[8] for p in PRODUITS}

    def compatible(assure):
        ok = []
        for pid, _, _, _, sexe, amin, amax, specs, _ in PRODUITS:
            if sexe and sexe != assure["sexe"]:
                continue
            if (amin and assure["age"] < amin) or (amax and assure["age"] > amax):
                continue
            ok.append((pid, specs))
        return ok

    bulletins, lignes = [], []
    for i in range(1, n_bulletins + 1):
        a = rng.choice(assures)
        choix = rng.sample([c for c in compatible(a) if c[0] not in ("P07", "P09")] or compatible(a), k=1)
        pid, specs = choix[0]
        medecin = rng.choice(by_spec[specs[0]] if specs else medecins)
        qte = rng.randint(1, 3)
        montant = round(25 + qte * prix[pid], 2)
        bulletins.append({"id": f"B{i:04d}", "date": (date(2025, 1, 1) + timedelta(days=rng.randint(0, 540))).isoformat(),
                          "montant": montant, "rembourse": round(montant * 0.7, 2),
                          "etat": rng.choices(["payé", "en_attente", "rejeté"], [85, 10, 5])[0],
                          "assure": a["id"], "medecin": medecin["id"]})
        lignes.append({"bulletin": f"B{i:04d}", "produit": pid, "quantite": qte})

    # --- Anomalies injectées (ce que l'outil doit retrouver) ---
    used: set[str] = set()

    def pick(cond):  # un assuré différent pour chaque scénario
        a = next(x for x in assures if cond(x) and x["id"] not in used)
        used.add(a["id"])
        return a

    hommes = [pick(lambda a: a["sexe"] == "M" and 18 <= a["age"] <= 55)]
    femmes = [pick(lambda a: a["sexe"] == "F" and a["age"] >= 18)]
    adultes = [pick(lambda a: a["age"] >= 30) for _ in range(6)]
    generalistes = by_spec["Médecine générale"]

    def add(bid, assure, medecin, produits, montant=60.0, jour="2026-03-10"):
        bulletins.append({"id": bid, "date": jour, "montant": montant, "rembourse": round(montant * 0.7, 2),
                          "etat": "en_attente", "assure": assure["id"], "medecin": medecin["id"]})
        lignes.extend({"bulletin": bid, "produit": p, "quantite": 1} for p in produits)

    add("X001", hommes[0], rng.choice(by_spec["Gynécologie"]), ["P04"])          # incohérence sexe
    add("X002", femmes[0], generalistes[0], ["P05"])                               # incohérence sexe
    add("X003", adultes[0], by_spec["Pédiatrie"][0], ["P02"])                      # incohérence âge
    add("X004", adultes[1], generalistes[1], ["P06"])                              # prescripteur non autorisé
    add("X005", adultes[2], generalistes[0], ["P07", "P08"])                       # interaction majeure
    add("X006", adultes[3], generalistes[2], ["P09", "P10"])                       # contre-indication
    add("X007", adultes[4], generalistes[0], ["P03"], montant=4200.0)              # plafond dépassé
    add("X008", adultes[5], generalistes[1], ["P01"], montant=48.5, jour="2026-04-02")
    add("X009", adultes[5], generalistes[1], ["P01"], montant=48.5, jour="2026-04-02")  # doublon

    return {"assures": assures, "contrats": contrats, "medecins": medecins, "bulletins": bulletins, "lignes": lignes,
            "produits": [dict(zip(["id", "nom", "dci", "categorie", "sexe_requis", "age_min", "age_max",
                                   "specialites_autorisees"], p[:8])) for p in PRODUITS],
            "interactions": [dict(zip(["a", "b", "gravite", "risque"], x)) for x in INTERACTIONS]}


def load(data: dict) -> None:
    db.write("MATCH (n) DETACH DELETE n")
    for label in ["Assure", "Contrat", "Medecin", "Produit", "Bulletin"]:
        db.write(f"CREATE CONSTRAINT {label.lower()}_id IF NOT EXISTS FOR (n:{label}) REQUIRE n.id IS UNIQUE")
    db.write("UNWIND $rows AS r CREATE (:Contrat {id: r.id, formule: r.formule, plafond_annuel: r.plafond_annuel})",
             {"rows": data["contrats"]})
    db.write("""UNWIND $rows AS r MATCH (c:Contrat {id: r.contrat})
                CREATE (a:Assure {id: r.id, nom: r.nom, sexe: r.sexe, date_naissance: date(r.date_naissance), age: r.age})
                CREATE (a)-[:SOUSCRIT]->(c)""", {"rows": data["assures"]})
    db.write("UNWIND $rows AS r CREATE (:Medecin {id: r.id, nom: r.nom, specialite: r.specialite})",
             {"rows": data["medecins"]})
    db.write("UNWIND $rows AS r CREATE (p:Produit) SET p = r", {"rows": data["produits"]})
    db.write("""UNWIND $rows AS r MATCH (a:Produit {id: r.a}), (b:Produit {id: r.b})
                CREATE (a)-[:INTERAGIT_AVEC {gravite: r.gravite, risque: r.risque}]->(b)""", {"rows": data["interactions"]})
    db.write("""UNWIND $rows AS r MATCH (a:Assure {id: r.assure}), (m:Medecin {id: r.medecin})
                CREATE (b:Bulletin {id: r.id, date: date(r.date), montant: r.montant, rembourse: r.rembourse, etat: r.etat})
                CREATE (b)-[:CONCERNE]->(a), (b)-[:PRESCRIT_PAR]->(m)""", {"rows": data["bulletins"]})
    db.write("""UNWIND $rows AS r MATCH (b:Bulletin {id: r.bulletin}), (p:Produit {id: r.produit})
                CREATE (b)-[:CONTIENT {quantite: r.quantite}]->(p)""", {"rows": data["lignes"]})


if __name__ == "__main__":
    d = generate()
    load(d)
    print(f"Graphe chargé : {len(d['assures'])} assurés, {len(d['bulletins'])} bulletins, {len(d['produits'])} produits.")
