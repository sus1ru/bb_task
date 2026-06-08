from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import CurrentUser, SessionDep
from app.models.customer import Customer
from app.models.order import Order
from app.schemas.order import OrderCreate, OrderRead


router = APIRouter()


@router.post("", response_model=OrderRead, status_code=status.HTTP_201_CREATED)
async def create_order(_: CurrentUser, payload: OrderCreate, db: SessionDep) -> Order:
    customer = await db.scalar(select(Customer.id).where(Customer.id == payload.customer_id))
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")

    order = Order(**payload.model_dump())
    db.add(order)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Order number already exists") from exc
    return order


@router.get("", response_model=list[OrderRead])
async def list_orders(_: CurrentUser, db: SessionDep, limit: int = 100, offset: int = 0) -> list[Order]:
    result = await db.scalars(select(Order).order_by(Order.id).offset(offset).limit(min(limit, 500)))
    return list(result)

