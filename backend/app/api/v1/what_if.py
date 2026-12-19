from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.database import get_db
from app.models.auth import User
from app.schemas.what_if import WhatIfComparisonOut, WhatIfEvaluateRequest
from app.services import what_if_service


router = APIRouter(prefix="/what-if", tags=["What-If Decision Intelligence"])


@router.post("/evaluate", response_model=WhatIfComparisonOut)
def evaluate_what_if_scenarios(
    payload: WhatIfEvaluateRequest,
    current_user: User = Depends(require_roles("Admin", "Facility Manager", "Technician")),
    db: Session = Depends(get_db),
):
    return what_if_service.evaluate_what_if_questions(db, payload, current_user.id)
