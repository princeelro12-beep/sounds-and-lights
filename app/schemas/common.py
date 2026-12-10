"""Shared response primitives."""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, PlainSerializer

Money = Annotated[
    Decimal,
    PlainSerializer(lambda v: float(v) if v is not None else None, return_type=float),
]


class BaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
