# Copyright (c) 2026 Ayush Anand. All rights reserved.
"""Production API for TalentSignal_RankAI.

This service exposes the completed candidate ranking system through a stable
FastAPI interface. It does not depend on Streamlit, external LLM APIs, MongoDB,
or runtime internet access. The ranking output is reproducible from the bundled
candidate pool and the transparent hybrid scoring engine in src/ranker.py.
"""
from __future__ import annotations

import csv
import gzip
import json
import os
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from src.ranker import rank_candidates, score_candidate, build_reason, iter_candidates

ROOT = Path(__file__).resolve().parents[1]
PROJECT_NAME = "TalentSignal_RankAI"
CANDIDATE_PATH = ROOT / "data" / "candidates.jsonl.gz"
SUBMISSION_PATH = ROOT / "artifacts" / "submission.csv"
DEBUG_PATH = ROOT / "artifacts" / "ranking_debug.jsonl"

app = FastAPI(
    title=f"{PROJECT_NAME} API",
    version="1.0.0",
    description="Production candidate ranking API for recruiter-trustworthy AI shortlisting.",
)

origins_raw = os.getenv("CORS_ORIGINS", "*")
origins = [o.strip() for o in origins_raw.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

class CandidatePayload(BaseModel):
    candidate: Dict[str, Any] = Field(..., description="Single candidate object following the challenge candidate schema")


def _read_csv(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


@lru_cache(maxsize=1)
def submission_rows() -> List[Dict[str, str]]:
    if not SUBMISSION_PATH.exists():
        rows = rank_candidates(CANDIDATE_PATH, top_n=100)
        from src.ranker import write_submission, write_debug
        write_submission(rows, SUBMISSION_PATH)
        write_debug(rows, DEBUG_PATH)
    return _read_csv(SUBMISSION_PATH)


@lru_cache(maxsize=1)
def debug_rows() -> List[Dict[str, Any]]:
    if not DEBUG_PATH.exists():
        rank_candidates(CANDIDATE_PATH, top_n=100)
    rows: List[Dict[str, Any]] = []
    if DEBUG_PATH.exists():
        with DEBUG_PATH.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
    return rows


@lru_cache(maxsize=1)
def top_candidate_index() -> Dict[str, Dict[str, Any]]:
    ids = {r["candidate_id"] for r in submission_rows()}
    out: Dict[str, Dict[str, Any]] = {}
    for cand in iter_candidates(CANDIDATE_PATH):
        cid = cand.get("candidate_id")
        if cid in ids:
            out[cid] = cand
            if len(out) >= len(ids):
                break
    return out


def _analytics() -> Dict[str, Any]:
    rows = submission_rows()
    scores = [float(r["score"]) for r in rows]
    dbg = debug_rows()
    avg = lambda key: round(sum(float((r.get("_debug") or {}).get(key, 0)) for r in dbg) / max(1, len(dbg)), 4)
    flags: Dict[str, int] = {}
    for r in dbg:
        for flag in (r.get("_debug") or {}).get("flags", []):
            flags[flag] = flags.get(flag, 0) + 1
    return {
        "ranked_candidates": len(rows),
        "score_max": round(max(scores), 6) if scores else 0,
        "score_min": round(min(scores), 6) if scores else 0,
        "score_avg": round(sum(scores) / max(1, len(scores)), 6),
        "component_averages": {
            "technical": avg("technical"),
            "career": avg("career"),
            "evidence": avg("evidence"),
            "behavior": avg("behavior"),
            "logistics": avg("logistics"),
            "risk_penalty": avg("risk_penalty"),
        },
        "risk_flags": flags,
        "ranking_weights": {
            "technical_depth": 0.34,
            "career_fit": 0.24,
            "evidence_quality": 0.18,
            "behavioral_availability": 0.14,
            "logistics_fit": 0.10,
            "risk_penalty": "multiplicative penalty up to 55%",
        },
    }


@app.get("/")
def root() -> Dict[str, Any]:
    return {
        "project": PROJECT_NAME,
        "status": "live",
        "message": "TalentSignal_RankAI ranking API is running.",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health")
def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "project": PROJECT_NAME,
        "submission_ready": SUBMISSION_PATH.exists(),
        "candidate_pool_available": CANDIDATE_PATH.exists(),
    }


@app.get("/api/summary")
def summary() -> Dict[str, Any]:
    return {
        "project": PROJECT_NAME,
        "problem": "AI candidate discovery and trustworthy recruiter shortlist ranking",
        "architecture": "Hybrid evidence scoring over career history, skills, behavior, platform signals, logistics, and risk penalties.",
        "analytics": _analytics(),
    }


@app.get("/api/shortlist")
def shortlist(limit: int = Query(25, ge=1, le=100)) -> Dict[str, Any]:
    rows = submission_rows()[:limit]
    debug_by_id = {r.get("candidate_id"): r.get("_debug", {}) for r in debug_rows()}
    candidates = top_candidate_index()
    enriched = []
    for r in rows:
        cand = candidates.get(r["candidate_id"], {})
        profile = cand.get("profile", {}) or {}
        enriched.append({
            **r,
            "profile": {
                "current_title": profile.get("current_title", ""),
                "location": profile.get("location", ""),
                "years_of_experience": profile.get("years_of_experience", ""),
                "current_company": profile.get("current_company", ""),
            },
            "debug": debug_by_id.get(r["candidate_id"], {}),
        })
    return {"items": enriched, "count": len(enriched)}


@app.get("/api/candidate/{candidate_id}")
def candidate_detail(candidate_id: str) -> Dict[str, Any]:
    cand = top_candidate_index().get(candidate_id)
    if not cand:
        raise HTTPException(status_code=404, detail="Candidate not present in current top-100 shortlist")
    sb = score_candidate(cand)
    return {
        "candidate": cand,
        "score_breakdown": sb.__dict__,
        "reasoning": build_reason(cand, sb),
    }


@app.post("/api/score-candidate")
def score_single(payload: CandidatePayload) -> Dict[str, Any]:
    sb = score_candidate(payload.candidate)
    return {
        "candidate_id": payload.candidate.get("candidate_id", "uploaded_candidate"),
        "score": sb.final,
        "breakdown": sb.__dict__,
        "reasoning": build_reason(payload.candidate, sb),
    }


@app.post("/api/rank-upload")
async def rank_upload(file: UploadFile = File(...), top_n: int = Query(100, ge=1, le=100)) -> Dict[str, Any]:
    name = file.filename or "uploaded.jsonl"
    suffix = ".jsonl.gz" if name.endswith(".gz") else ".jsonl"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(await file.read())
        tmp_path = Path(tmp.name)
    try:
        rows = rank_candidates(tmp_path, top_n=top_n)
        return {"count": len(rows), "items": [{k: r[k] for k in ["candidate_id", "rank", "score", "reasoning"]} for r in rows]}
    finally:
        tmp_path.unlink(missing_ok=True)


@app.get("/api/submission.csv")
def download_submission() -> FileResponse:
    submission_rows()
    return FileResponse(SUBMISSION_PATH, media_type="text/csv", filename="submission.csv")


@app.exception_handler(Exception)
async def safe_error_handler(_, exc: Exception):
    # Keep the live app stable and return JSON errors instead of blank crashes.
    return JSONResponse(status_code=500, content={"error": str(exc), "project": PROJECT_NAME})
