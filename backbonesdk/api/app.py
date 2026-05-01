from fastapi import FastAPI

from backbonesdk.api.routes_runs import router as runs_router
from backbonesdk.api.routes_workflows import router as workflows_router

app = FastAPI(
    title="BackboneSDK",
    description="Local-first agentic SDK API.",
    version="0.1.0",
)

app.include_router(runs_router)
app.include_router(workflows_router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
