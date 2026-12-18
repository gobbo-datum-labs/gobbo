"""
Canonical Python HTTP client for **STAMP ingestion** and **E-STAMP** APIs
(`/api/stamps/*` on the Gobbo STAMP API, default host
``https://gobbodatumlabs.com``, or any host that implements the same routes).

Copyright 2026 Gobbo Datum Labs. **Gobbo 9D Voxel Datum** · **STAMP Technology**.
Inventor: Adam Gobbo. SPDX-License-Identifier: Apache-2.0. See NOTICE and ATTRIBUTION.md.

Install the optional **http** extra::

    pip install "gobbo[http]"

For **Pydantic-validated** response models (push / by-voxel / popular), use::

    pip install "gobbo[http-strict]"

and import ``gobbo.stamp_http_models``. The OpenAPI contract lives in the
``gobbo-stamp-sdk`` npm package (``openapi/stamp-api.openapi.json``) for codegen
and cross-language tooling.

All request methods call ``raise_for_status()`` so **4xx/5xx never return plain
dicts** unless you catch ``requests.HTTPError``.
"""

from __future__ import annotations

import uuid
from typing import Any, Dict, Optional, Sequence

try:
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
except ImportError:  # pragma: no cover
    requests = None  # type: ignore
    HTTPAdapter = None  # type: ignore
    Retry = None  # type: ignore


#: The Gobbo STAMP API run by Gobbo Datum Labs. Pass ``base_url`` to use any
#: other host that implements the same ``/api/stamps/*`` routes.
DEFAULT_BASE_URL = "https://gobbodatumlabs.com"


class GobboClient:
    """Client for the ``/api/stamps/*`` routes (push, public reads, authenticated E-STAMP)."""

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        bearer_token: Optional[str] = None,
        api_key: Optional[str] = None,
        *,
        connect_timeout: float = 10.0,
        read_timeout: float = 30.0,
        session: Any = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.bearer_token = bearer_token
        self.api_key = api_key
        self._timeout = (float(connect_timeout), float(read_timeout))
        self._session = session
        self._owns_session = session is None

    def __repr__(self) -> str:
        """Redacted: never print bearer or api_key (P0.3, parity with TS toJSON / inspect)."""
        has_bearer = bool(self.bearer_token and str(self.bearer_token).strip())
        has_key = bool(self.api_key and str(self.api_key).strip())
        return (
            f"GobboClient(base_url={self.base_url!r}, "
            f"has_bearer_token={has_bearer}, has_api_key={has_key})"
        )

    def close(self) -> None:
        """Close the underlying Session when this client owns it."""
        if self._owns_session and self._session is not None:
            self._session.close()
            self._session = None

    def _require_requests(self) -> Any:
        if requests is None:
            raise ImportError(
                'Install requests (pip install "gobbo[http]") for HTTP calls'
            )
        return requests

    def _get_session(self) -> Any:
        if self._session is not None:
            return self._session
        rs = self._require_requests()
        s = rs.Session()
        if Retry is not None and HTTPAdapter is not None:
            retry = Retry(
                total=3,
                backoff_factor=0.5,
                status_forcelist=[429, 500, 502, 503, 504],
                allowed_methods=frozenset(
                    ["HEAD", "GET", "OPTIONS", "POST", "PUT", "DELETE", "PATCH"]
                ),
            )
            adapter = HTTPAdapter(max_retries=retry)
            s.mount("https://", adapter)
            s.mount("http://", adapter)
        self._session = s
        return s

    def _headers(self, json_body: bool = True) -> Dict[str, str]:
        h: Dict[str, str] = {}
        if json_body:
            h["Content-Type"] = "application/json"
        if self.bearer_token and str(self.bearer_token).strip():
            h["Authorization"] = f"Bearer {str(self.bearer_token).strip()}"
        if self.api_key and str(self.api_key).strip():
            h["x-api-key"] = str(self.api_key).strip()
        return h

    def create_stamp_batch(
        self,
        body: Dict[str, Any],
        *,
        idempotency_key: Optional[str] = None,
        omit_idempotency_key: bool = False,
    ) -> Any:
        """POST ``/api/stamps/push``. Sends ``Idempotency-Key`` (UUID) by default for safe retries."""
        sess = self._get_session()
        hdr = dict(self._headers(True))
        if not omit_idempotency_key:
            hdr["Idempotency-Key"] = idempotency_key or str(uuid.uuid4())
        r = sess.post(
            f"{self.base_url}/api/stamps/push",
            json=body,
            headers=hdr,
            timeout=self._timeout,
        )
        r.raise_for_status()
        return r.json()

    def get_stamps_by_voxel(
        self,
        *,
        path_int: Optional[str] = None,
        path_oct: Optional[str] = None,
        depth: Optional[int] = None,
        t0: Optional[str] = None,
        t1: Optional[str] = None,
        metric: Optional[str] = None,
        fact_kind: Optional[str] = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> Any:
        sess = self._get_session()
        params: Dict[str, Any] = {}
        if path_int is not None and str(path_int).strip():
            params["path_int"] = str(path_int).strip()
        if path_oct is not None and str(path_oct).strip():
            params["path_oct"] = str(path_oct).strip()
        if depth is not None:
            params["depth"] = depth
        if t0:
            params["t0"] = t0
        if t1:
            params["t1"] = t1
        if metric:
            params["metric"] = metric
        if fact_kind:
            params["fact_kind"] = fact_kind
        if limit is not None:
            params["limit"] = limit
        if offset is not None:
            params["offset"] = offset
        r = sess.get(
            f"{self.base_url}/api/stamps/by-voxel",
            params=params,
            headers=self._headers(json_body=False),
            timeout=self._timeout,
        )
        r.raise_for_status()
        return r.json()

    def get_public_stamps(
        self,
        voxels: Sequence[str],
        *,
        kind: str = "observed",
        t0_ms: Optional[int] = None,
        t1_ms: Optional[int] = None,
        metric: Optional[str] = None,
        series: bool = False,
        limit: Optional[int] = None,
    ) -> Any:
        """GET ``/api/stamps/public``: public STAMPs in and around Gobbo Voxels.

        ``voxels`` is one to eight ``pathOct`` addresses of one depth (18 to
        26). The answer holds every public STAMP whose Gobbo Voxel is one of
        them, lies inside one, or contains one. ``kind`` is ``observed`` or
        ``forecast`` (E-STAMPs). With no times the host answers with the last
        six hours (observed) or the next 24 hours (forecast). ``series=True``
        returns every STAMP in the window instead of one per subject, metric
        and Gobbo Voxel. No key is needed.
        """
        paths = [str(v).strip() for v in voxels if str(v).strip()]
        if not paths:
            raise ValueError("voxels must name at least one Gobbo Voxel (pathOct)")
        params: Dict[str, Any] = {"voxels": ",".join(paths), "kind": kind}
        if t0_ms is not None:
            params["t0"] = int(t0_ms)
        if t1_ms is not None:
            params["t1"] = int(t1_ms)
        if metric:
            params["metric"] = metric
        if series:
            params["series"] = "1"
        if limit is not None:
            params["limit"] = int(limit)
        r = self._get_session().get(
            f"{self.base_url}/api/stamps/public",
            params=params,
            headers=self._headers(json_body=False),
            timeout=self._timeout,
        )
        r.raise_for_status()
        return r.json()

    def get_convergence(
        self,
        path_int: str,
        *,
        depth: Optional[int] = None,
        t0: Optional[str] = None,
        t1: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> Any:
        sess = self._get_session()
        params: Dict[str, Any] = {"path_int": path_int}
        if depth is not None:
            params["depth"] = depth
        if t0:
            params["t0"] = t0
        if t1:
            params["t1"] = t1
        if limit is not None:
            params["limit"] = limit
        r = sess.get(
            f"{self.base_url}/api/stamps/convergence",
            params=params,
            headers=self._headers(json_body=False),
            timeout=self._timeout,
        )
        r.raise_for_status()
        return r.json()

    def get_stamp_diff(self, path_int: str, *, depth: Optional[int] = None) -> Any:
        sess = self._get_session()
        params: Dict[str, Any] = {"path_int": path_int}
        if depth is not None:
            params["depth"] = depth
        r = sess.get(
            f"{self.base_url}/api/stamps/diff",
            params=params,
            headers=self._headers(json_body=False),
            timeout=self._timeout,
        )
        r.raise_for_status()
        return r.json()

    def get_popular(
        self,
        *,
        path_oct: Optional[str] = None,
        path_int: Optional[str] = None,
        depth: Optional[int] = None,
    ) -> Any:
        sess = self._get_session()
        params: Dict[str, Any] = {}
        if path_oct is not None and str(path_oct).strip():
            params["path_oct"] = str(path_oct).strip()
        if path_int is not None and str(path_int).strip():
            params["path_int"] = str(path_int).strip()
        if depth is not None:
            params["depth"] = depth
        r = sess.get(
            f"{self.base_url}/api/stamps/popular",
            params=params,
            headers=self._headers(json_body=False),
            timeout=self._timeout,
        )
        r.raise_for_status()
        return r.json()

    def post_expected_linear(self, body: Dict[str, Any]) -> Any:
        sess = self._get_session()
        r = sess.post(
            f"{self.base_url}/api/stamps/expected-linear",
            json=body,
            headers=self._headers(True),
            timeout=self._timeout,
        )
        r.raise_for_status()
        return r.json()

    def generate_estamps(self, stamp_a_id: str, stamp_b_id: str) -> Any:
        return self.generate_estamps_ex(stamp_a_id, stamp_b_id)

    def generate_estamps_ex(
        self,
        stamp_a_id: str,
        stamp_b_id: str,
        *,
        max_voxels: Optional[int] = None,
        segment_length_ref_m: Optional[float] = None,
        async_job: bool = False,
    ) -> Any:
        sess = self._get_session()
        payload: Dict[str, Any] = {
            "stampAId": stamp_a_id,
            "stampBId": stamp_b_id,
            "async": async_job,
        }
        if max_voxels is not None:
            payload["maxVoxels"] = max_voxels
        if segment_length_ref_m is not None:
            payload["segmentLengthRefM"] = segment_length_ref_m
        r = sess.post(
            f"{self.base_url}/api/stamps/estamp/generate",
            json=payload,
            headers=self._headers(True),
            timeout=(self._timeout[0], max(self._timeout[1], 120.0)),
        )
        r.raise_for_status()
        return r.json()

    def get_estamp_job(self, job_id: str) -> Any:
        sess = self._get_session()
        r = sess.get(
            f"{self.base_url}/api/stamps/estamp/job",
            params={"id": job_id},
            headers=self._headers(False),
            timeout=self._timeout,
        )
        r.raise_for_status()
        return r.json()

    def refine_estamps(self, observed_stamp_id: str, expected_stamp_id: str) -> Any:
        sess = self._get_session()
        r = sess.post(
            f"{self.base_url}/api/stamps/estamp/refine",
            json={
                "observedStampId": observed_stamp_id,
                "expectedStampId": expected_stamp_id,
            },
            headers=self._headers(True),
            timeout=self._timeout,
        )
        r.raise_for_status()
        return r.json()

    def get_refinement_history(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        observed_stamp_id: Optional[str] = None,
        expected_stamp_id: Optional[str] = None,
    ) -> Any:
        sess = self._get_session()
        params: Dict[str, Any] = {"limit": limit, "offset": offset}
        if observed_stamp_id:
            params["observed_stamp_id"] = observed_stamp_id
        if expected_stamp_id:
            params["expected_stamp_id"] = expected_stamp_id
        r = sess.get(
            f"{self.base_url}/api/stamps/estamp/refinement-history",
            params=params,
            headers=self._headers(False),
            timeout=self._timeout,
        )
        r.raise_for_status()
        return r.json()

    def get_spatial_estamp_candidates(
        self,
        stamp_id: str,
        *,
        radius_m: int = 50_000,
        limit: int = 40,
        metric: Optional[str] = None,
        fact_kind: Optional[str] = None,
    ) -> Any:
        sess = self._get_session()
        params: Dict[str, Any] = {
            "stamp_id": stamp_id,
            "radius_m": radius_m,
            "limit": limit,
        }
        if metric:
            params["metric"] = metric
        if fact_kind:
            params["fact_kind"] = fact_kind
        r = sess.get(
            f"{self.base_url}/api/stamps/estamp/candidates-spatial",
            params=params,
            headers=self._headers(False),
            timeout=self._timeout,
        )
        r.raise_for_status()
        return r.json()

    def get_refinement_summary(self, since_iso: Optional[str] = None) -> Any:
        sess = self._get_session()
        params: Dict[str, Any] = {}
        if since_iso:
            params["since"] = since_iso
        r = sess.get(
            f"{self.base_url}/api/stamps/estamp/refinement-summary",
            params=params,
            headers=self._headers(False),
            timeout=self._timeout,
        )
        r.raise_for_status()
        return r.json()

    def get_estamp_candidates(self, stamp_id: str, limit: int = 30) -> Any:
        sess = self._get_session()
        r = sess.get(
            f"{self.base_url}/api/stamps/estamp/candidates",
            params={"stamp_id": stamp_id, "limit": limit},
            headers=self._headers(False),
            timeout=self._timeout,
        )
        r.raise_for_status()
        return r.json()
