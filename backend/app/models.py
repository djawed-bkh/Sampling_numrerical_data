from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Method = Literal[
    "fips",
    "hfips",
    "random_covered",
    "random_unrestricted",
    "cfips",
    "fips_rejection",
    "random_rejection",
]
CONSTRAINED = frozenset({"cfips", "fips_rejection", "random_rejection"})


class Constraint(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    attribute: str
    operator: Literal["INCLUDE", "EXCLUDE", "GT", "GTE", "LT", "LTE"]
    value: float


class Run(BaseModel):
    model_config = ConfigDict(extra="forbid")
    methods: list[Method] = Field(min_length=1, max_length=7)
    attributes: list[str] = Field(min_length=1, max_length=12)
    sample_count: int = Field(default=100, ge=1, le=500)
    seed: int = Field(default=28, ge=-(2**31), le=2**31 - 1)
    constraints: list[Constraint] = Field(default_factory=list, max_length=24)
    normalize: bool = False
    max_attempts: int = Field(default=10_000, ge=1, le=100_000)
