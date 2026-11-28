"""Pydantic request schemas mirroring src/lib/schemas.ts (zod) exactly.
strict mode so JSON strings/bools are rejected like zod; field names use the
camelCase JSON keys directly. Extra keys are ignored (zod strips)."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from core.budget import (
    BUILD_BUDGET_MAX_M,
    BUILD_BUDGET_MIN_M,
    UPGRADE_BUDGET_MAX_M,
    UPGRADE_BUDGET_MIN_M,
    M,
)

Res = Literal["1080p", "1440p"]

# Any workload id (benchmarked game, curated tiered game, tier-*, steam-<id>).
# The pattern only checks the shape; existence is checked by the registry below
# so adding a game to games.json needs no code change.
WorkloadId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{2,40}$")]


def _dedupe(ids: list[str]) -> list[str]:
    """Drop repeated ids, first occurrence wins (a link with "warzone" three
    times must not triple its weight; it is still accepted)."""
    return list(dict.fromkeys(ids))


def _check_resolvable(gids: list[str]) -> None:
    from core.domain.workloads import resolve_game

    for gid in gids:
        if resolve_game(gid) is None:
            raise ValueError(f"unknown workload id: {gid}")


def _check_apps_resolvable(aids: list[str]) -> None:
    from core.domain.workloads import resolve_app

    for aid in aids:
        if resolve_app(aid) is None:
            raise ValueError(f"unknown app id: {aid}")


class BuildRequest(BaseModel):
    model_config = ConfigDict(strict=True)

    budgetToman: int = Field(ge=BUILD_BUDGET_MIN_M * M, le=BUILD_BUDGET_MAX_M * M)
    games: list[WorkloadId] = Field(default_factory=list, max_length=3)
    apps: list[WorkloadId] = Field(default_factory=list, max_length=3)
    resolution: Res
    ram32: bool
    ramGb: Literal[16, 32, 64] | None = None
    targetFps: int | None = Field(default=None, ge=30, le=360)
    # what the system is for (home form step 1). "daily" = no graphics card,
    # the only case where games and apps may both be empty. None = old clients.
    usage: Literal["gaming", "work", "daily"] | None = None

    _dedupe_ids = field_validator("games", "apps")(_dedupe)

    @model_validator(mode="after")
    def _workloads_resolvable(self):
        if self.usage == "daily":
            if self.games or self.apps:
                raise ValueError("daily usage takes no games or apps")
            return self
        # at least one workload, every id known (games via the registry,
        # apps via apps.json) — otherwise 400 invalid
        if len(self.games) + len(self.apps) < 1:
            raise ValueError("no workload selected")
        _check_resolvable(self.games)
        _check_apps_resolvable(self.apps)
        return self


# A catalog product id ("gpu--generic--rtx-4060--reference"); existence,
# category and compatibility are checked by core.domain.custom (-> 400).
ProductId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")]


class BuildParts(BaseModel):
    """One product id per category of a build. `gpu` is absent only in daily
    mode; `cooler` only when the CPU box has a cooler. Unknown keys -> 400."""
    model_config = ConfigDict(strict=True, extra="forbid")

    cpu: ProductId
    motherboard: ProductId
    ram: ProductId
    ssd: ProductId
    psu: ProductId
    case: ProductId
    gpu: ProductId | None = None
    cooler: ProductId | None = None


class CustomBuildRequest(BaseModel):
    """POST /api/build/custom: a build request + the chosen parts."""
    model_config = ConfigDict(strict=True)

    request: BuildRequest
    parts: BuildParts


class AlternativesRequest(CustomBuildRequest):
    """POST /api/build/alternatives: which parts can replace `category`."""
    category: Literal["gpu", "cpu", "ram", "ssd", "psu", "case", "cooler"]


class UpgradeRequest(BaseModel):
    model_config = ConfigDict(strict=True)

    cpuId: str
    gpuChipId: str
    ramType: Literal["DDR4", "DDR5"]
    ramGb: Literal[8, 16, 32]
    psuW: int | None = Field(default=None, ge=300, le=1600)
    caseMaxGpuMm: int | None = Field(default=None, ge=150, le=500)
    budgetToman: int = Field(ge=UPGRADE_BUDGET_MIN_M * M, le=UPGRADE_BUDGET_MAX_M * M)
    games: list[WorkloadId] = Field(default_factory=list, max_length=3)
    apps: list[WorkloadId] = Field(default_factory=list, max_length=3)
    resolution: Res

    _dedupe_ids = field_validator("games", "apps")(_dedupe)

    @model_validator(mode="after")
    def _workloads_resolvable(self):
        if len(self.games) + len(self.apps) < 1:
            raise ValueError("no workload selected")
        _check_resolvable(self.games)
        _check_apps_resolvable(self.apps)
        _check_current_parts(self.cpuId, self.gpuChipId)
        return self


def _check_current_parts(cpu_id: str, gpu_chip_id: str) -> None:
    """The user's current CPU / GPU must be a known id (the /api/meta lists come
    from the same files) — never silently replaced by the first entry."""
    from core.datafiles import read_data

    if not any(c["id"] == cpu_id for c in read_data("cpus.json")):
        raise ValueError(f"unknown cpuId: {cpu_id}")
    if not any(c["id"] == gpu_chip_id for c in read_data("gpu-chips.json")):
        raise ValueError(f"unknown gpuChipId: {gpu_chip_id}")


class IntentText(BaseModel):
    model_config = ConfigDict(strict=True)

    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class ExplainRequest(BaseModel):
    model_config = ConfigDict(strict=True)

    kind: Literal["build", "upgrade"]
    # signed token from /api/build or /api/upgrade (see core/explain_token.py)
    token: str = Field(min_length=1, max_length=20_000)


class AdminMatchBody(BaseModel):
    model_config = ConfigDict(strict=True)

    offerId: str = Field(min_length=1)
    productId: str | None
    ignore: bool | None = None
