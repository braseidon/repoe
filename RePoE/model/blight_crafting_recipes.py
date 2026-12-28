from __future__ import annotations

from typing import Dict, List, Optional

from pydantic import BaseModel, ConfigDict, RootModel


class Passive(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    id: str
    graph_id: int
    name: str


class BlightCraftingRecipesSchemaValue(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    type: str
    oils: List[str]
    mod: Optional[str] = None
    passive: Optional[Passive] = None


class Model(RootModel[Dict[str, BlightCraftingRecipesSchemaValue]]):
    root: Dict[str, BlightCraftingRecipesSchemaValue]
