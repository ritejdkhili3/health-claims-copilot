"""API FastAPI + widget de chat.  Lancement : uvicorn api.main:app --reload"""
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

load_dotenv()

from claims import checks, db, text2cypher  # noqa: E402
from claims.llm import OpenAICompatible  # noqa: E402

app = FastAPI(title="Assistant gestionnaire santé", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
STATIC = Path(__file__).parent / "static"
_llm = None


def llm():
    global _llm
    if _llm is None:
        _llm = OpenAICompatible()
    return _llm


class Question(BaseModel):
    question: str


@app.get("/")
def widget():
    return FileResponse(STATIC / "index.html")


@app.get("/health")
def health():
    try:
        n = db.read("MATCH (b:Bulletin) RETURN count(b) AS n")[0]["n"]
        return {"status": "ok", "neo4j": True, "bulletins": n}
    except Exception as e:
        return {"status": "degraded", "neo4j": False, "erreur": str(e)[:200]}


@app.post("/chat")
def chat(q: Question):
    return text2cypher.as_dict(text2cypher.ask(q.question, llm()))


@app.get("/bulletins/{bulletin_id}/controle")
def controle(bulletin_id: str):
    res = checks.controler(bulletin_id)
    if "erreur" in res:
        raise HTTPException(404, res["erreur"])
    return res


@app.get("/anomalies")
def anomalies(type: str | None = None):
    res = checks.scanner()
    if type:
        res = [r for r in res if any(a["type"] == type for a in r["anomalies"])]
    return {"nb": len(res), "bulletins": res}
