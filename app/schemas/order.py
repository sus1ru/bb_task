from decimal import Decimal

from pydantic import BaseModel, Field


class OrderCreate(BaseModel):
    customer_id: int
    order_number: str = Field(min_length=1, max_length=100)
    total_amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    status: str = Field(default="pending", max_length=50)


class OrderRead(OrderCreate):
    id: int

    model_config = {"from_attributes": True}

