# 🩺 Assistant IA pour gestionnaires d'assurance santé — Text-to-Cypher · Neo4j · MCP

![tests](https://github.com/ritejdkhili3/health-claims-copilot/actions/workflows/tests.yml/badge.svg)

Un gestionnaire de remboursements santé passe beaucoup de temps à **chercher l'information** dans plusieurs écrans et à **vérifier les bulletins de soin** à la main. Cet assistant fait deux choses :

1. **Répondre en langage naturel.** Exemple : *« Quel est le montant moyen remboursé par formule de contrat ? »*. Le LLM traduit la question en requête **Cypher**, l'exécute sur un graphe **Neo4j** et formule la réponse.
2. **Contrôler automatiquement les bulletins.** Il signale un médicament incompatible avec le sexe ou l'âge, un prescripteur non autorisé, une interaction médicamenteuse, un plafond dépassé ou un doublon.

> Projet personnel inspiré de mon stage de fin d'études (assistant IA pour l'assurance santé).
> **Réécrit de zéro** : aucun code ni aucune donnée de l'entreprise. Le graphe est **synthétique** et les médicaments servent uniquement à la démonstration : ce n'est pas une référence médicale.

---

## Architecture

```mermaid
graph LR
    U[Gestionnaire<br/>widget web] --> API[API FastAPI]
    API --> T2C[Text-to-Cypher]
    T2C --> RAG[RAG sur le schéma<br/>+ exemples]
    T2C --> LLM[LLM<br/>Groq / Ollama / OpenAI]
    T2C --> G{Garde-fou Cypher}
    G -->|refus + erreurs| LLM
    G -->|OK| N[(Neo4j<br/>lecture seule)]
    API --> C[Contrôles de cohérence<br/>règles métier]
    C --> N
    MCP[Serveur MCP] --> G & C
    EXT[Claude Desktop / Cursor / agents] -.-> MCP
```

### Graphe (Neo4j)
`(:Assure)-[:SOUSCRIT]->(:Contrat)` · `(:Bulletin)-[:CONCERNE]->(:Assure)` · `(:Bulletin)-[:PRESCRIT_PAR]->(:Medecin)` · `(:Bulletin)-[:CONTIENT]->(:Produit)` · `(:Produit)-[:INTERAGIT_AVEC]-(:Produit)`

120 assurés, 900 bulletins et 9 anomalies **injectées volontairement**, que l'outil doit retrouver (`data/seed.py`).

## Choix techniques

| Problème | Solution |
|---|---|
| Le LLM invente des labels ou des relations | **Garde-fou** (`cypher_guard.py`) : chaque label et chaque relation est vérifié contre le schéma, et les erreurs sont **renvoyées au LLM pour correction** (3 essais maximum). |
| Le LLM pourrait modifier la base | Trois niveaux de protection : refus des clauses d'écriture, refus des procédures d'administration et **transaction Neo4j en lecture seule**. |
| Prompt trop long sur un grand schéma | **RAG sur le schéma** : seuls les morceaux de schéma et les exemples proches de la question sont envoyés au LLM (TF-IDF sur n-grammes de caractères, remplaçable par des embeddings). |
| Décisions de contrôle non fiables si un LLM les prend | Les **règles décident** (déterministe, testable, auditable). Le LLM ne sert qu'à expliquer. |
| Réutiliser les outils dans d'autres IA | **Serveur MCP** : `get_schema`, `read_cypher`, `controler_bulletin`, `bulletins_suspects`. |
| Mesurer la qualité du Text-to-Cypher | **Benchmark** (`eval/`) : précision d'exécution par niveau de difficulté. On compare les *résultats* de la requête générée à ceux d'une référence, avec le nombre d'essais et de tokens. |

## Tests

21 tests :
- **Unitaires** : garde-fou, règles, RAG.
- **D'intégration sur un vrai Neo4j** : l'outil retrouve les 9 anomalies injectées, la lecture seule est imposée, la boucle de correction fonctionne (avec un faux LLM qui se trompe puis corrige), et on teste aussi le serveur MCP en stdio et l'API.

Dans GitHub Actions, Neo4j tourne comme service.

```bash
python -m pytest -v
```

## Lancer le projet

```bash
git clone https://github.com/ritejdkhili3/health-claims-copilot.git
cd health-claims-copilot
cp .env.example .env              # clé Groq gratuite, ou Ollama en local

# Option 1 : tout avec Docker
docker compose up --build         # → http://localhost:8000

# Option 2 : en local
docker run -d -p 7687:7687 -e NEO4J_AUTH=neo4j/testpassword neo4j:5
pip install -r requirements.txt
python -m data.seed
uvicorn api.main:app --reload     # → http://localhost:8000
python -m eval.run_eval           # benchmark Text-to-Cypher
```

**API** : `POST /chat` · `GET /bulletins/{id}/controle` · `GET /anomalies?type=interaction` · `GET /health` · documentation sur `/docs`

**Serveur MCP dans Claude Desktop :**
```json
{ "mcpServers": { "assurance-sante": { "command": "python", "args": ["-m", "mcp_server.server"], "cwd": "<chemin du projet>" } } }
```

## Structure

```
├── claims/
│   ├── text2cypher.py   # pipeline question → Cypher → réponse, avec boucle de correction
│   ├── cypher_guard.py  # garde-fou : lecture seule, schéma, LIMIT
│   ├── retriever.py     # RAG sur le schéma + exemples (few-shot)
│   ├── checks.py        # contrôles de cohérence des bulletins
│   ├── schema.py        # schéma du graphe (source unique de vérité)
│   ├── db.py            # Neo4j (transactions en lecture)
│   └── llm.py           # client compatible OpenAI
├── mcp_server/server.py # serveur MCP
├── api/                 # FastAPI + widget web
├── data/seed.py         # graphe synthétique + anomalies injectées
├── eval/                # benchmark Text-to-Cypher
└── tests/
```

---
**Ritej Dkhili** — AI & Data Engineer · [Portfolio](https://ritejdkhili3.github.io)
