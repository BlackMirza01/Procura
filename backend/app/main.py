from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import approvals, auth, cases
from app.config import get_settings
from app.db import init_db
from app.seed import seed_if_empty


@asynccontextmanager
async def lifespan(_app: FastAPI):
    get_settings()
    init_db()
    seed_if_empty()
    # warm the graph / sqlite checkpointer
    from app.graph.build import get_graph

    get_graph()
    yield


app = FastAPI(title="Procura", version="0.1.0", lifespan=lifespan)
settings = get_settings()
origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(cases.router, prefix="/api")
app.include_router(approvals.router, prefix="/api")


@app.get("/api/health")
def health():
    return {"ok": True, "service": "procura"}
