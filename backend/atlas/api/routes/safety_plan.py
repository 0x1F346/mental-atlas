"""The bad-day plan: read it, and let the owner save it (plan v2 sections 7 and 8.8).

No model and no provider is involved in either route.
"""

import datetime

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select

from atlas.api.deps import AuthDep, DbDep
from atlas.companion.plan import PlanSections, read_plan
from atlas.db.models import SafetyPlan
from atlas.logging import get_logger

router = APIRouter(tags=["safety"])
log = get_logger("atlas.api.safety_plan")


class SafetyPlanOut(BaseModel):
    sections: PlanSections
    # None until the owner has saved a plan.
    updated_at: datetime.datetime | None


@router.get("/safety-plan")
def get_safety_plan(db: DbDep) -> SafetyPlanOut:
    return SafetyPlanOut(
        sections=read_plan(db), updated_at=db.scalar(select(SafetyPlan.updated_at))
    )


@router.put("/safety-plan")
def put_safety_plan(body: PlanSections, db: DbDep, auth: AuthDep) -> SafetyPlanOut:
    plan = db.scalar(select(SafetyPlan))
    if plan is None:
        plan = SafetyPlan(user_id=auth.user_id)
        db.add(plan)
    plan.sections = body.model_dump()
    plan.updated_at = db.scalar(select(func.now()))
    db.flush()
    # Counts only: never a name or a number.
    log.info(
        "safety_plan.saved",
        people=len(body.people),
        professionals=len(body.professionals),
        crisis_lines=len(body.crisis_lines),
    )
    return SafetyPlanOut(sections=body, updated_at=plan.updated_at)
