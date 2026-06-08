from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import CurrentUser, SessionDep
from app.models.customer import Customer
from app.schemas.customer import CustomerCreate, CustomerRead


router = APIRouter()


@router.post("", response_model=CustomerRead, status_code=status.HTTP_201_CREATED)
async def create_customer(_: CurrentUser, payload: CustomerCreate, db: SessionDep) -> Customer:
    customer = Customer(**payload.model_dump())
    db.add(customer)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Customer email already exists") from exc
    return customer


@router.get("", response_model=list[CustomerRead])
async def list_customers(_: CurrentUser, db: SessionDep, limit: int = 100, offset: int = 0) -> list[Customer]:
    result = await db.scalars(select(Customer).order_by(Customer.id).offset(offset).limit(min(limit, 500)))
    return list(result)

