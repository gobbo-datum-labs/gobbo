# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""
Pydantic v2 models for STAMP / E-STAMP JSON responses (optional dependency).

Copyright 2026 Gobbo Datum Labs. Gobbo 9D Voxel Datum · STAMP Technology.
Inventor: Adam Gobbo. Apache-2.0 — see NOTICE and ATTRIBUTION.md.

Install::

    pip install "gobbo[http-strict]"

Use with ``response.json()`` after ``raise_for_status()`` (the built-in
:class:`GobboClient` already calls ``raise_for_status()``). For responses that
may be **2xx with error-shaped JSON**, parse without raising first, then
validate with the appropriate union model.

Models use ``extra="allow"`` so new server fields do not break clients.
"""

from __future__ import annotations

from typing import Annotated, Any, List, Literal, Optional, Union

try:
    from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
except ImportError as e:  # pragma: no cover
    raise ImportError(
        'Install pydantic (pip install "gobbo[http-strict]") for stamp_http_models'
    ) from e


class StampApiError(BaseModel):
    model_config = ConfigDict(extra="allow")
    ok: Literal[False]
    error: str


class StampPushOk(BaseModel):
    model_config = ConfigDict(extra="allow")
    ok: Literal[True]
    saved: int
    jobId: str


class ByVoxelOk(BaseModel):
    model_config = ConfigDict(extra="allow")
    ok: Literal[True]
    path_int: str
    depth: int
    count: int
    path_oct: Optional[str] = None
    offset: Optional[int] = None
    stamps: Optional[List[Any]] = None


class PopularOk(BaseModel):
    model_config = ConfigDict(extra="allow")
    ok: Literal[True]
    depth: int
    count: int
    isPopular: bool
    pathOct: Optional[str] = None
    pathInt: Optional[str] = None


ByVoxelResponse = Annotated[Union[ByVoxelOk, StampApiError], Field(discriminator="ok")]
PopularResponse = Annotated[Union[PopularOk, StampApiError], Field(discriminator="ok")]
StampPushResponse = Annotated[Union[StampPushOk, StampApiError], Field(discriminator="ok")]

_by_voxel_ta: TypeAdapter[Any] = TypeAdapter(ByVoxelResponse)
_popular_ta: TypeAdapter[Any] = TypeAdapter(PopularResponse)
_push_ta: TypeAdapter[Any] = TypeAdapter(StampPushResponse)


def parse_by_voxel_response(data: object) -> Union[ByVoxelOk, StampApiError]:
    return _by_voxel_ta.validate_python(data)


def parse_popular_response(data: object) -> Union[PopularOk, StampApiError]:
    return _popular_ta.validate_python(data)


def parse_stamp_push_response(data: object) -> Union[StampPushOk, StampApiError]:
    return _push_ta.validate_python(data)
