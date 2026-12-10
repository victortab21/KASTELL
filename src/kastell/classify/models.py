"""Pydantic models: the exact shape we require from the LLM's JSON output.

If the LLM returns something else (a missing field, a category outside the list,
a confidence of 7), validation fails and we retry instead of storing garbage.
"""

from typing import Literal

from pydantic import BaseModel, Field

from kastell.classify.categories import CATEGORIES

# Literal[...] built from the dict keys: only these exact strings are valid.
Category = Literal[tuple(CATEGORIES)]  # type: ignore[valid-type]


class DomainLabel(BaseModel):
    domain: str
    service: str = Field(description="Product or service name, e.g. 'YouTube'")
    company: str = Field(description="Owning company, e.g. 'Google'")
    category: Category
    confidence: float = Field(ge=0, le=1)


class LabelBatch(BaseModel):
    """The LLM answers with {"results": [ {...}, {...} ]}."""

    results: list[DomainLabel]
