"""Setup snapshot for operators and MCP clients."""

from fastapi import APIRouter, Depends

from openrecognition.api.deps import get_state, require_scope
from openrecognition.app_state import AppState
from openrecognition.models.schemas import SetupOut
from openrecognition.setup_status import build_setup_status

router = APIRouter(prefix="/v1", tags=["setup"])


@router.get("/setup", response_model=SetupOut)
def get_setup(
    state: AppState = Depends(get_state),
    auth=Depends(require_scope("read")),
):
    """What is configured, what still needs work, and which MCP tools can help."""
    return SetupOut(**build_setup_status(state, auth))
