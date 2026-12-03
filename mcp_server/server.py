"""Serveur MCP : expose le graphe d'assurance santé à n'importe quel client IA (Claude Desktop, Cursor, agents...).

Lancement : python -m mcp_server.server   (stdio)
            MCP_TRANSPORT=streamable-http python -m mcp_server.server   (HTTP, port 8001)
"""
import os

from mcp.server.fastmcp import FastMCP

from claims import checks, cypher_guard, db, schema

mcp = FastMCP("assurance-sante", port=int(os.getenv("MCP_PORT", "8001")))


@mcp.tool()
def get_schema() -> str:
    """Renvoie le schéma du graphe (labels, propriétés, relations)."""
    return schema.as_text()


@mcp.tool()
def read_cypher(query: str) -> dict:
    """Exécute une requête Cypher en LECTURE SEULE après vérification (schéma, pas d'écriture, LIMIT)."""
    verdict = cypher_guard.check(query)
    if not verdict.ok:
        return {"erreurs": verdict.erreurs}
    try:
        return {"cypher": verdict.cypher, "lignes": db.read(verdict.cypher)}
    except Exception as e:
        return {"erreurs": [f"Erreur Neo4j : {e}"]}


@mcp.tool()
def controler_bulletin(bulletin_id: str) -> dict:
    """Contrôle de cohérence d'un bulletin : sexe, âge, prescripteur, interactions, plafond, doublon."""
    return checks.controler(bulletin_id)


@mcp.tool()
def bulletins_suspects(limit: int = 2000) -> list[dict]:
    """Liste les bulletins en attente qui présentent au moins une anomalie."""
    return checks.scanner(limit)


if __name__ == "__main__":
    mcp.run(transport=os.getenv("MCP_TRANSPORT", "stdio"))
