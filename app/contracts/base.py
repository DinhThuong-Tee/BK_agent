from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class ContractModel(BaseModel):
    """Strict JSON-compatible domain contract; not yet wired into runtime APIs."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)
