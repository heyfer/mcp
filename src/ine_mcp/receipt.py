# -*- coding: utf-8 -*-
# ------------------------------------------------------------------------------ 
# Copyright (C) [2025] Instituto Nacional de Estadística 
# 
# Este archivo forma parte del proyecto INE MCP. 
# 
# Licenciado bajo la Licencia Pública de la Unión Europea (EUPL) v.1.2. 
# Puede obtener una copia de la licencia en la raiz de este proyecto o en: 
# https://eupl.eu/1.2/es/ 
# 
# A menos que se indique lo contrario, este software se distribuye 
# "TAL CUAL", SIN GARANTÍAS NI CONDICIONES DE NINGÚN TIPO. 
# Consulte la licencia para conocer los términos específicos. 
# ------------------------------------------------------------------------------ 
# Copyright (C) [2025] National Institute of Statistics 
# 
# This file is part of the INE MCP project. 
# 
# Licensed under the European Union Public License (EUPL) v.1.2. 
# You can obtain a copy of the license at the root of this project or at: 
# https://eupl.eu/1.2/es/ 
# 
# Unless otherwise indicated, this software is distributed 
# "AS IS", WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND. 
# See the license for specific terms. 
# ------------------------------------------------------------------------------ 
"""Verifiable receipts for the data returned by step 5.

A receipt lets anyone check, later and without this server, that a figure
really came from the INE API and whether INE has revised it since:

1. GET ``api_url`` (the exact request this server made).
2. Canonicalize the JSON body with RFC 8785 (JSON Canonicalization Scheme).
3. Compare the SHA-256 of those bytes with ``sha256``.

A different hash means INE has published a revision (or the period window
moved, when the request used ``nult``). Within a running server, the
``revision`` block also reports when the same request returned different
content than the last time it was made.
"""

import hashlib
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any, Optional, Sequence

import httpx
import rfc8785

RECEIPT_VERSION = "1"
HASH_METHOD = "sha256(RFC 8785 canonical JSON of the API response body)"
# Requests remembered for revision detection (least recently used are evicted).
MAX_LEDGER_ENTRIES = 5000


def api_url(base_url: str, endpoint: str, params: Sequence[tuple[str, str]]) -> str:
    """Exact URL of an INE API request, with the query string as sent."""
    return str(httpx.URL(f"{base_url}/{endpoint}", params=list(params)))


def content_sha256(body: Any) -> str:
    """SHA-256 (hex) of the RFC 8785 canonical form of a parsed JSON body."""
    return hashlib.sha256(rfc8785.dumps(body)).hexdigest()


def _iso(moment: datetime) -> str:
    """UTC timestamp in ISO 8601 with a trailing 'Z'."""
    return moment.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


class RevisionLedger:
    """Remembers the last hash seen for each request URL (bounded, LRU)."""

    def __init__(self, max_entries: int = MAX_LEDGER_ENTRIES) -> None:
        self._max = max_entries
        self._seen: "OrderedDict[str, tuple[str, str]]" = OrderedDict()

    def observe(self, url: str, sha256: str, retrieved_at: str) -> dict:
        """Records a response and returns the 'revision' block for its receipt."""
        previous: Optional[tuple[str, str]] = self._seen.get(url)
        self._seen[url] = (sha256, retrieved_at)
        self._seen.move_to_end(url)
        while len(self._seen) > self._max:
            self._seen.popitem(last=False)
        if previous is None:
            return {"status": "first_seen"}
        prev_sha, prev_at = previous
        return {
            "status": "unchanged" if prev_sha == sha256 else "changed",
            "previous_sha256": prev_sha,
            "previous_retrieved_at": prev_at,
        }

    def clear(self) -> None:
        """Forgets every recorded request."""
        self._seen.clear()


def build_receipt(
    url: str,
    body: Any,
    retrieved_at: datetime,
    ledger: Optional[RevisionLedger] = None,
) -> dict:
    """Builds the receipt of one API response.

    Args:
        url: Exact request URL (see ``api_url``).
        body: Parsed JSON body returned by the API, exactly as returned.
        retrieved_at: Moment the response was received.
        ledger: Where previous hashes are kept; None skips revision detection.
    """
    sha = content_sha256(body)
    at = _iso(retrieved_at)
    receipt = {
        "version": RECEIPT_VERSION,
        "api_url": url,
        "retrieved_at": at,
        "sha256": sha,
        "hash_method": HASH_METHOD,
    }
    if ledger is not None:
        receipt["revision"] = ledger.observe(url, sha, at)
    return receipt
