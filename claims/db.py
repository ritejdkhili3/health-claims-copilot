"""Accès Neo4j. Toutes les requêtes venant du LLM passent par une transaction en LECTURE."""
import os
from functools import lru_cache

from neo4j import GraphDatabase


@lru_cache
def driver():
    return GraphDatabase.driver(
        os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        auth=(os.getenv("NEO4J_USER", "neo4j"), os.getenv("NEO4J_PASSWORD", "testpassword")),
    )


def read(cypher: str, params: dict | None = None) -> list[dict]:
    """Exécute une requête en transaction lecture seule : Neo4j refuse toute écriture."""

    def work(tx):
        return [r.data() for r in tx.run(cypher, params or {})]

    with driver().session() as session:
        return session.execute_read(work)


def write(cypher: str, params: dict | None = None) -> None:
    """Réservé au script d'initialisation (jamais exposé au LLM)."""
    with driver().session() as session:
        session.execute_write(lambda tx: tx.run(cypher, params or {}).consume())
