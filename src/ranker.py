# Copyright (c) 2026 Ayush Anand. All rights reserved.
"""TalentSignal_RankAI candidate ranking engine.

A fast, CPU-only, offline ranker for the Redrob Intelligent Candidate Discovery
& Ranking Challenge. The ranker intentionally avoids hosted LLM/API calls and
uses transparent feature scoring so that every top-100 reason can be defended.
"""
from __future__ import annotations

import csv
import gzip
import json
import math
import heapq
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

PROJECT_NAME = "TalentSignal_RankAI"
REFERENCE_DATE = datetime(2026, 6, 1, tzinfo=timezone.utc)

PRIMARY_AI_TITLES = (
    "ai engineer", "ml engineer", "machine learning engineer", "applied scientist",
    "nlp engineer", "search engineer", "ranking engineer", "recommendation engineer",
    "recommender", "data scientist", "research engineer", "principal ml", "senior ml",
    "staff ml", "ai/ml", "machine learning", "mlops engineer"
)
ADJACENT_TITLES = (
    "backend engineer", "data engineer", "analytics engineer", "platform engineer",
    "software engineer", "data architect", "solution architect", "tech lead"
)
NON_FIT_TITLES = (
    "marketing", "hr manager", "graphic designer", "content writer", "accountant",
    "civil engineer", "mechanical engineer", "operations manager", "customer support",
    "sales", "business analyst", "project manager", "finance", "teacher"
)
CONSULTING_COMPANIES = {
    "tcs", "tata consultancy services", "infosys", "wipro", "accenture", "cognizant",
    "capgemini", "hcl", "tech mahindra", "mindtree", "ltimindtree", "l&t infotech"
}
TARGET_LOCATIONS = (
    "pune", "noida", "delhi", "gurgaon", "gurugram", "ncr", "mumbai", "hyderabad",
    "bengaluru", "bangalore", "india"
)

KEYWORDS = {
    "retrieval_rank": [
        "retrieval", "ranking", "ranker", "search", "semantic search", "hybrid search", "bm25",
        "information retrieval", "recommendation", "recommender", "matching", "candidate matching",
        "vector search", "embeddings", "embedding", "sentence-transformers", "bge", "e5", "reranking",
        "re-rank", "re-ranker", "faiss", "pinecone", "weaviate", "qdrant", "milvus",
        "elasticsearch", "opensearch", "rag"
    ],
    "ml_nlp": [
        "nlp", "transformer", "bert", "llm", "large language", "fine-tuning", "finetuning",
        "lora", "qlora", "peft", "xgboost", "learning to rank", "ltr", "machine learning",
        "deep learning", "pytorch", "tensorflow", "scikit-learn", "sklearn"
    ],
    "eval_experiment": [
        "ndcg", "mrr", "map", "precision@", "recall@", "a/b", "ab test", "online experiment",
        "offline benchmark", "evaluation framework", "ranking evaluation", "relevance", "ground truth"
    ],
    "production": [
        "production", "deployed", "served", "scale", "latency", "inference", "monitoring",
        "mlops", "index refresh", "drift", "regression", "feature pipeline", "api", "docker",
        "kubernetes", "airflow", "spark", "bentoml", "fastapi"
    ],
    "python_data": ["python", "sql", "pandas", "numpy", "spark", "airflow", "aws", "gcp", "azure"]
}
AI_CORE_SKILLS = set(
    s.lower() for s in [
        "NLP", "Machine Learning", "Deep Learning", "LLM", "RAG", "Embeddings", "Vector Search",
        "Pinecone", "Qdrant", "Weaviate", "Milvus", "FAISS", "Elasticsearch", "OpenSearch",
        "Fine-tuning LLMs", "LoRA", "QLoRA", "PEFT", "Transformers", "BERT", "PyTorch",
        "TensorFlow", "Recommendation Systems", "Ranking", "Search", "Information Retrieval",
        "Learning to Rank", "XGBoost", "MLOps"
    ]
)


def _text(candidate: Dict[str, Any]) -> str:
    parts: List[str] = []
    profile = candidate.get("profile", {}) or {}
    for key in ("headline", "summary", "current_title", "current_company", "current_industry", "location", "country"):
        parts.append(str(profile.get(key, "")))
    for role in candidate.get("career_history", []) or []:
        parts.append(str(role.get("title", "")))
        parts.append(str(role.get("company", "")))
        parts.append(str(role.get("industry", "")))
        parts.append(str(role.get("description", "")))
    for s in candidate.get("skills", []) or []:
        parts.append(str(s.get("name", "")))
    for c in candidate.get("certifications", []) or []:
        parts.append(str(c.get("name", "")))
        parts.append(str(c.get("issuer", "")))
    return " ".join(parts).lower()


def _has_phrase(text: str, phrase: str) -> bool:
    # Fast substring match: the dataset is synthetic and lowercased feature text is already compact.
    # Avoiding per-candidate regex keeps full 100K ranking comfortably within the CPU budget.
    return phrase.lower() in text


def _count_hits(text: str, phrases: Iterable[str]) -> int:
    return sum(1 for p in phrases if _has_phrase(text, p))


def _clip(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def _safe_float(x: Any, default: float = 0.0) -> float:
    try:
        if x is None:
            return default
        return float(x)
    except Exception:
        return default


def _days_since(date_s: str | None) -> float:
    if not date_s:
        return 365.0
    try:
        dt = datetime.fromisoformat(str(date_s).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, (REFERENCE_DATE - dt).days)
    except Exception:
        return 365.0


def iter_candidates(path: str | Path) -> Iterable[Dict[str, Any]]:
    path = Path(path)
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)


@dataclass
class ScoreBreakdown:
    final: float
    technical: float
    career: float
    evidence: float
    behavior: float
    logistics: float
    risk_penalty: float
    flags: List[str]


def _title_score(title: str) -> float:
    t = title.lower()
    if any(x in t for x in PRIMARY_AI_TITLES):
        return 1.0
    if any(x in t for x in ADJACENT_TITLES):
        return 0.55
    if any(x in t for x in NON_FIT_TITLES):
        return 0.05
    return 0.25


def _skill_stats(candidate: Dict[str, Any]) -> Tuple[int, int, float, float]:
    ai_skill_count = 0
    expert_zero_duration = 0
    endorsed_signal = 0.0
    duration_signal = 0.0
    for skill in candidate.get("skills", []) or []:
        name = str(skill.get("name", "")).lower()
        prof = str(skill.get("proficiency", "")).lower()
        duration = _safe_float(skill.get("duration_months"), 0.0)
        endorsements = _safe_float(skill.get("endorsements"), 0.0)
        if any(k in name for k in AI_CORE_SKILLS) or any(k in name for k in ["retrieval", "ranking", "search", "embedding", "nlp", "llm", "mlops"]):
            ai_skill_count += 1
            endorsed_signal += min(1.0, endorsements / 40.0)
            duration_signal += min(1.0, duration / 36.0)
            if prof == "expert" and duration <= 1:
                expert_zero_duration += 1
    if ai_skill_count:
        endorsed_signal /= ai_skill_count
        duration_signal /= ai_skill_count
    return ai_skill_count, expert_zero_duration, endorsed_signal, duration_signal


def score_candidate(candidate: Dict[str, Any]) -> ScoreBreakdown:
    text = _text(candidate)
    profile = candidate.get("profile", {}) or {}
    signals = candidate.get("redrob_signals", {}) or {}
    years = _safe_float(profile.get("years_of_experience"), 0.0)
    title = str(profile.get("current_title", ""))

    retrieval_hits = _count_hits(text, KEYWORDS["retrieval_rank"])
    ml_hits = _count_hits(text, KEYWORDS["ml_nlp"])
    eval_hits = _count_hits(text, KEYWORDS["eval_experiment"])
    prod_hits = _count_hits(text, KEYWORDS["production"])
    py_hits = _count_hits(text, KEYWORDS["python_data"])
    ai_skill_count, expert_zero_duration, endorsed_signal, duration_signal = _skill_stats(candidate)

    retrieval_score = _clip(retrieval_hits / 7.0)
    ml_score = _clip(ml_hits / 8.0)
    eval_score = _clip(eval_hits / 3.0)
    prod_score = _clip(prod_hits / 6.0)
    python_score = _clip(py_hits / 4.0)
    skill_trust = 0.55 + 0.25 * endorsed_signal + 0.20 * duration_signal
    technical = _clip((0.36 * retrieval_score + 0.23 * ml_score + 0.16 * eval_score + 0.15 * prod_score + 0.10 * python_score) * skill_trust)

    current_title_score = _title_score(title)
    history_title_scores = [_title_score(str(r.get("title", ""))) for r in candidate.get("career_history", []) or []]
    best_history = max(history_title_scores) if history_title_scores else current_title_score
    # Ideal range: JD says 5-9 roughly, but accepts strong outsiders.
    if 5 <= years <= 9:
        exp_score = 1.0
    elif 4 <= years < 5 or 9 < years <= 11:
        exp_score = 0.78
    elif 3 <= years < 4 or 11 < years <= 13:
        exp_score = 0.48
    else:
        exp_score = 0.22
    career = _clip(0.52 * current_title_score + 0.25 * best_history + 0.23 * exp_score)

    productish = 0.0
    consulting_roles = 0
    total_roles = 0
    for role in candidate.get("career_history", []) or []:
        total_roles += 1
        company = str(role.get("company", "")).lower()
        industry = str(role.get("industry", "")).lower()
        size = str(role.get("company_size", ""))
        desc = str(role.get("description", "")).lower()
        if company in CONSULTING_COMPANIES or "services" in industry:
            consulting_roles += 1
        if any(w in industry for w in ["software", "internet", "product", "saas", "fintech", "marketplace", "hr", "e-commerce"]):
            productish += 0.35
        if any(w in desc for w in ["real users", "production", "platform", "search", "recommendation", "ranking", "marketplace", "recruiter"]):
            productish += 0.25
        if size in {"201-500", "501-1000", "1001-5000"}:
            productish += 0.08
    product_score = _clip(productish)
    pure_consulting = (total_roles > 0 and consulting_roles == total_roles)
    if pure_consulting:
        product_score *= 0.55
    evidence = _clip(0.50 * product_score + 0.22 * retrieval_score + 0.15 * eval_score + 0.13 * prod_score)

    # Behavioral availability modifier.
    days = _days_since(signals.get("last_active_date"))
    recency = 1.0 if days <= 14 else 0.85 if days <= 30 else 0.60 if days <= 90 else 0.30
    response = _safe_float(signals.get("recruiter_response_rate"), 0.0)
    interview = _safe_float(signals.get("interview_completion_rate"), 0.0)
    profile_complete = _safe_float(signals.get("profile_completeness_score"), 0.0) / 100.0
    github = signals.get("github_activity_score", -1)
    github_score = 0.35 if _safe_float(github, -1) < 0 else _clip(_safe_float(github, 0) / 100.0)
    saved = _clip(math.log1p(_safe_float(signals.get("saved_by_recruiters_30d"), 0.0)) / math.log(21))
    behavior = _clip(
        0.24 * recency + 0.20 * response + 0.17 * interview + 0.12 * profile_complete +
        0.10 * github_score + 0.09 * saved + 0.08 * (1.0 if signals.get("open_to_work_flag") else 0.0)
    )

    loc = f"{profile.get('location','')} {profile.get('country','')}".lower()
    location_score = 1.0 if any(x in loc for x in TARGET_LOCATIONS) else 0.62 if signals.get("willing_to_relocate") else 0.28
    notice = _safe_float(signals.get("notice_period_days"), 90.0)
    notice_score = 1.0 if notice <= 30 else 0.70 if notice <= 60 else 0.45 if notice <= 90 else 0.25
    work_mode = str(signals.get("preferred_work_mode", "")).lower()
    work_score = 1.0 if work_mode in {"hybrid", "flexible", "onsite"} else 0.70
    logistics = _clip(0.45 * location_score + 0.37 * notice_score + 0.18 * work_score)

    flags: List[str] = []
    risk_penalty = 0.0
    if any(x in title.lower() for x in NON_FIT_TITLES) and ai_skill_count >= 7:
        risk_penalty += 0.28
        flags.append("keyword-stuffing risk: non-AI current title with many AI keywords")
    if expert_zero_duration >= 2:
        risk_penalty += 0.22
        flags.append("skill-duration inconsistency risk")
    if pure_consulting and product_score < 0.35:
        risk_penalty += 0.10
        flags.append("mostly services/consulting career")
    if years < 3 and ai_skill_count >= 8:
        risk_penalty += 0.10
        flags.append("experience-skill inflation risk")
    if behavior < 0.30:
        risk_penalty += 0.08
        flags.append("low platform availability signal")
    risk_penalty = _clip(risk_penalty, 0, 0.55)

    final = (
        0.34 * technical +
        0.24 * career +
        0.18 * evidence +
        0.14 * behavior +
        0.10 * logistics
    ) * (1.0 - risk_penalty)
    return ScoreBreakdown(
        final=round(final, 6), technical=technical, career=career, evidence=evidence,
        behavior=behavior, logistics=logistics, risk_penalty=risk_penalty, flags=flags
    )


def _top_skills(candidate: Dict[str, Any], max_items: int = 3) -> List[str]:
    scored = []
    for s in candidate.get("skills", []) or []:
        name = str(s.get("name", ""))
        n = name.lower()
        if any(k in n for k in ["retrieval", "ranking", "search", "embedding", "nlp", "llm", "python", "pytorch", "tensorflow", "faiss", "qdrant", "milvus", "pinecone", "elasticsearch", "xgboost", "mlops"]):
            scored.append((int(s.get("endorsements", 0) or 0) + int(s.get("duration_months", 0) or 0), name))
    scored.sort(reverse=True)
    return [name for _, name in scored[:max_items]]


def build_reason(candidate: Dict[str, Any], score: ScoreBreakdown) -> str:
    profile = candidate.get("profile", {}) or {}
    signals = candidate.get("redrob_signals", {}) or {}
    title = profile.get("current_title", "candidate")
    years = _safe_float(profile.get("years_of_experience"), 0.0)
    loc = profile.get("location", "unknown location")
    top_skills = _top_skills(candidate)
    skills_txt = ", ".join(top_skills) if top_skills else "limited explicit retrieval/ML skill evidence"
    response = _safe_float(signals.get("recruiter_response_rate"), 0.0)
    notice = _safe_float(signals.get("notice_period_days"), 0.0)
    open_flag = "open to work" if signals.get("open_to_work_flag") else "not explicitly open to work"
    concern = ""
    if score.flags:
        concern = f" Concern: {score.flags[0]}."
    elif score.logistics < 0.45:
        concern = " Concern: location/notice fit is weaker than the top profiles."
    elif score.technical < 0.45:
        concern = " Concern: retrieval/ranking evidence is more adjacent than direct."
    return (
        f"{title} with {years:.1f} years in {loc}; profile evidence includes {skills_txt}, "
        f"which maps to the JD's retrieval/ranking and production-ML needs. "
        f"Behavioral fit: {open_flag}, {notice:.0f}-day notice, recruiter response rate {response:.2f}.{concern}"
    )


def rank_candidates(candidates_path: str | Path, top_n: int = 100) -> List[Dict[str, Any]]:
    """Return top-N rows using a bounded heap, so the full 100K pool is never held in RAM."""
    heap: List[Tuple[float, str, Dict[str, Any], ScoreBreakdown]] = []
    for cand in iter_candidates(candidates_path):
        sb = score_candidate(cand)
        cid = cand.get("candidate_id", "")
        item = (sb.final, cid, cand, sb)
        if len(heap) < top_n:
            heapq.heappush(heap, item)
        else:
            # Keep better scores; if score ties, lower candidate_id is preferred.
            worst_score, worst_cid, *_ = heap[0]
            if sb.final > worst_score or (sb.final == worst_score and cid < worst_cid):
                heapq.heapreplace(heap, item)

    ranked = sorted(heap, key=lambda x: (-x[0], x[1]))
    rows = []
    last = None
    for rank, (raw_score, cid, cand, sb) in enumerate(ranked[:top_n], start=1):
        out_score = round(max(0.0, raw_score - rank * 0.000001), 6)
        if last is not None and out_score > last:
            out_score = round(last - 0.000001, 6)
        last = out_score
        rows.append({
            "candidate_id": cid,
            "rank": rank,
            "score": f"{out_score:.6f}",
            "reasoning": build_reason(cand, sb),
            "_debug": {
                "technical": round(sb.technical, 4), "career": round(sb.career, 4),
                "evidence": round(sb.evidence, 4), "behavior": round(sb.behavior, 4),
                "logistics": round(sb.logistics, 4), "risk_penalty": round(sb.risk_penalty, 4),
                "flags": sb.flags,
            }
        })
    return rows


def write_submission(rows: List[Dict[str, Any]], out_path: str | Path) -> None:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["candidate_id", "rank", "score", "reasoning"])
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r[k] for k in ["candidate_id", "rank", "score", "reasoning"]})


def write_debug(rows: List[Dict[str, Any]], out_path: str | Path) -> None:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
