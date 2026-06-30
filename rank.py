#!/usr/bin/env python3
# Copyright (c) 2026 Ayush Anand. All rights reserved.
"""CLI entrypoint for TalentSignal_RankAI."""
from __future__ import annotations

import argparse
from pathlib import Path

from src.ranker import rank_candidates, write_debug, write_submission


def main() -> None:
    parser = argparse.ArgumentParser(description="Rank top candidates for the Redrob AI Engineer challenge.")
    parser.add_argument("--candidates", default="data/candidates.jsonl.gz", help="Path to candidates.jsonl or candidates.jsonl.gz")
    parser.add_argument("--out", default="submission.csv", help="Output submission CSV path")
    parser.add_argument("--top-n", type=int, default=100, help="Number of candidates to emit; challenge requires 100")
    parser.add_argument("--debug-out", default="artifacts/ranking_debug.jsonl", help="Optional debug JSONL output path")
    args = parser.parse_args()

    rows = rank_candidates(args.candidates, top_n=args.top_n)
    write_submission(rows, args.out)
    write_debug(rows, args.debug_out)
    print(f"Wrote {len(rows)} ranked candidates to {Path(args.out).resolve()}")
    print(f"Debug breakdown written to {Path(args.debug_out).resolve()}")


if __name__ == "__main__":
    main()
