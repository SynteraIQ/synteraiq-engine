#!/usr/bin/env python3
"""
Compare vector vs graph-augmented knowledge Q&A for the same questions.

Usage:
  export SYNTERAIQ_API_BASE="https://your-api"   # or http://localhost:8000
  export SYNTERAIQ_TOKEN="Bearer <jwt>"
  python scripts/compare_knowledge_retrieval_modes.py \\
    --document-id <uuid> \\
    --questions "What is the main topic?" "Who is responsible?"

Requires a user JWT with access to the document. Writes JSON lines to stdout.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List


def post_json(url: str, token: str, body: Dict[str, Any]) -> Dict[str, Any]:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": token if token.startswith("Bearer ") else f"Bearer {token}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code}: {err}") from e


def main() -> int:
    p = argparse.ArgumentParser(description="Compare retrieval_mode vector vs graph")
    p.add_argument("--document-id", required=True, help="Knowledge document UUID")
    p.add_argument(
        "--questions",
        nargs="+",
        required=True,
        help="Questions to run under both modes",
    )
    p.add_argument(
        "--base-url",
        default=os.getenv("SYNTERAIQ_API_BASE", "http://127.0.0.1:8000").rstrip("/"),
    )
    args = p.parse_args()
    token = os.getenv("SYNTERAIQ_TOKEN", "")
    if not token:
        print("Set SYNTERAIQ_TOKEN to a JWT", file=sys.stderr)
        return 1

    url = f"{args.base_url}/knowledge/qa/ask-documents"
    doc_id = args.document_id

    for q in args.questions:
        for mode in ("vector", "graph"):
            t0 = time.perf_counter()
            try:
                payload = post_json(
                    url,
                    token,
                    {
                        "question": q,
                        "document_ids": [doc_id],
                        "manual_ids": [],
                        "max_results": 5,
                        "retrieval_mode": mode,
                    },
                )
                elapsed_ms = int((time.perf_counter() - t0) * 1000)
                row = {
                    "question": q,
                    "retrieval_mode": mode,
                    "client_elapsed_ms": elapsed_ms,
                    "answer": payload.get("answer"),
                    "confidence": payload.get("confidence"),
                    "context_chunks_used": payload.get("context_chunks_used"),
                    "total_chunks_retrieved": payload.get("total_chunks_retrieved"),
                    "retrieval_metadata": payload.get("retrieval_metadata"),
                    "citation_chunk_ids": [
                        c.get("chunk_id") for c in (payload.get("citations") or [])
                    ],
                }
            except Exception as exc:
                row = {
                    "question": q,
                    "retrieval_mode": mode,
                    "error": str(exc),
                }
            print(json.dumps(row, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
