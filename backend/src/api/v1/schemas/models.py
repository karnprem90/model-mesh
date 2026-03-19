"""
API Schemas — Models
=====================
"""

from decimal import Decimal

from pydantic import BaseModel, Field


class RegisterModelRequest(BaseModel):
    provider: str = Field(..., min_length=1, max_length=50)
    model_id: str = Field(..., min_length=1, max_length=255)
    display_name: str = Field(..., min_length=1, max_length=255)
    internal_alias: str | None = None
    quality_tier: str = Field(default="medium", pattern=r"^(high|medium|low)$")
    latency_tier: str = Field(default="medium", pattern=r"^(fast|medium|slow)$")
    context_window: int = Field(default=4096, ge=1)
    input_price_per_1k: Decimal = Field(default=Decimal("0.0"), ge=0)
    output_price_per_1k: Decimal = Field(default=Decimal("0.0"), ge=0)
    supports_streaming: bool = False
    supports_tools: bool = False
    supports_vision: bool = False
    capabilities: dict | None = None


class UpdateModelRequest(BaseModel):
    display_name: str | None = None
    internal_alias: str | None = None
    quality_tier: str | None = Field(default=None, pattern=r"^(high|medium|low)$")
    latency_tier: str | None = Field(default=None, pattern=r"^(fast|medium|slow)$")
    input_price_per_1k: Decimal | None = None
    output_price_per_1k: Decimal | None = None
    is_active: bool | None = None
    supports_streaming: bool | None = None
    supports_tools: bool | None = None
    supports_vision: bool | None = None


class ModelResponse(BaseModel):
    id: str
    provider: str
    model_id: str
    display_name: str
    internal_alias: str | None
    quality_tier: str
    latency_tier: str
    context_window: int
    input_price_per_1k: Decimal
    output_price_per_1k: Decimal
    is_active: bool
    supports_streaming: bool
    supports_tools: bool
    supports_vision: bool
    capabilities: dict | None
    created_at: str
    updated_at: str

    model_config = {"from_attributes": True}
