from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(prefix="/runs", tags=["runs"])


class RunSummary(BaseModel):
    run_id: str
    status: str


@router.get("", response_model=list[RunSummary])
def list_runs() -> list[RunSummary]:
    """List all recorded runs. Storage implemented in Phase 9."""
    return []


@router.get("/{run_id}", response_model=RunSummary)
def get_run(run_id: str) -> RunSummary:
    """Retrieve a single run by ID. Storage implemented in Phase 9."""
    return RunSummary(run_id=run_id, status="not_found")
