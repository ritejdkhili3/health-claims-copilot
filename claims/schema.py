"""Schéma du graphe : source unique de vérité pour le validateur et le RAG."""

NODES = {
    "Assure": "Personne assurée. Propriétés : id, nom, sexe ('F' ou 'M'), date_naissance (date), age (entier).",
    "Contrat": "Contrat santé souscrit. Propriétés : id, formule ('Essentiel', 'Confort', 'Premium'), plafond_annuel (euros remboursables par an).",
    "Medecin": "Médecin prescripteur. Propriétés : id, nom, specialite (ex. 'Médecine générale', 'Dermatologie', 'Pédiatrie', 'Cardiologie').",
    "Produit": "Médicament. Propriétés : id, nom, dci (principe actif), categorie, sexe_requis ('F', 'M' ou null), "
               "age_min, age_max (null si aucune limite), specialites_autorisees (liste, vide = toutes).",
    "Bulletin": "Bulletin de soin (demande de remboursement). Propriétés : id, date (date), montant (dépense en euros), "
                "rembourse (montant remboursé en euros), etat ('payé', 'en_attente', 'rejeté').",
}

RELATIONS = {
    "SOUSCRIT": ("Assure", "Contrat", "un assuré souscrit un contrat"),
    "CONCERNE": ("Bulletin", "Assure", "un bulletin concerne un assuré"),
    "PRESCRIT_PAR": ("Bulletin", "Medecin", "un bulletin est prescrit par un médecin"),
    "CONTIENT": ("Bulletin", "Produit", "un bulletin contient des médicaments ; propriété quantite"),
    "INTERAGIT_AVEC": ("Produit", "Produit", "interaction médicamenteuse ; propriétés gravite ('majeure', 'contre-indication') et risque"),
}


def chunks() -> list[str]:
    """Morceaux de schéma indexés par le RAG (un par nœud et par relation)."""
    out = [f"(:{label}) {desc}" for label, desc in NODES.items()]
    out += [f"(:{a})-[:{rel}]->(:{b}) : {desc}" for rel, (a, b, desc) in RELATIONS.items()]
    return out


def as_text() -> str:
    return "\n".join(chunks())
