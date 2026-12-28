from __future__ import annotations

from typing import Dict

from pydantic import BaseModel, ConfigDict, RootModel


class BlightCraftingItemsSchemaValue(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    tier: int
    use_type: int
    name_short: str


class Model(RootModel[Dict[str, BlightCraftingItemsSchemaValue]]):
    root: Dict[str, BlightCraftingItemsSchemaValue]
