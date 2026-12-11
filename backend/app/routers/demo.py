from datetime import date, timedelta
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Department, Employee
from ..security import CurrentUser, get_current_user
from ..services.workdays import next_working_day
from ..services.sandboxes import create_session

router = APIRouter(prefix="/api/demo", tags=["demo"])


@router.post("/sessions")
def new_session():
    return create_session()


@router.get("/scenario")
def scenario(db: Session = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    if not db.info.get("sandbox_id"):
        raise HTTPException(403, "auth.demo_disabled")
    dept = db.scalar(select(Department).where(Department.code == "ENG"))
    manager = db.scalar(select(Employee).where(Employee.first_name == "Alexandra", Employee.last_name == "Stan"))
    departing = db.scalar(select(Employee).where(Employee.first_name == "Ana", Employee.last_name == "Dumitrescu"))
    receiver = db.scalar(select(Employee).where(Employee.first_name == "Vlad", Employee.last_name == "Georgescu"))
    day = next_working_day(date.today() + timedelta(days=14))
    return {"department_id": dept.id, "manager_id": manager.id, "departing_id": departing.id,
            "receiver_id": receiver.id, "start_date": day.isoformat(), "leave_date": day.isoformat(),
            "last_day": next_working_day(date.today() + timedelta(days=28)).isoformat()}
