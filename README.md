# TalentSignal_RankAI

**TalentSignal_RankAI** is a complete AI candidate ranking system built for the India Runs / Redrob Data & AI Challenge. It ranks candidates by understanding role fit beyond keyword matching, using a hybrid scoring engine over career history, skills, behavioral signals, platform activity, availability, and risk controls.

This repository is intentionally kept as a single project folder, exactly in normal GitHub repository format. The live project code and required submission artifacts are included without wrapping them inside extra `01_Project_Repository` or `02_Submission_Deliverables` folders.

## What is included

- `backend/` — FastAPI ranking API for production deployment.
- `frontend/` — professional static frontend that loads the verified ranked shortlist immediately.
- `src/` — ranking logic modules.
- `data/` — candidate data assets used by the ranking engine.
- `rank.py` — reproducible ranking command.
- `validate_submission.py` — validates the ranked output file.
- `submission.csv` — challenge-ready ranked output.
- `docs/TalentSignal_RankAI_Approach_Deck.pdf` — required approach deck PDF.
- `docs/TalentSignal_RankAI_Approach_Deck.pptx` — editable deck source.
- `frontend/data/production_shortlist.json` — bundled production shortlist used by the live frontend so the site does not get stuck while Render wakes the backend.
- `frontend/data/submission.csv` — frontend-downloadable ranked output.

## Reproduce the ranked output

```bash
python rank.py --candidates data/candidates.jsonl.gz --out submission.csv
python validate_submission.py submission.csv
```

## Deployment architecture

- Backend: Render Web Service using Docker.
- Frontend: Render Static Site.
- Database: not required.
- Google OAuth: not required.
- Streamlit: not used in the final project.

## Render backend

```text
Service Type: Web Service
Runtime: Docker
Root Directory: .
Dockerfile Path: Dockerfile
Environment:
CORS_ORIGINS = https://talentsignal-rankai.onrender.com
```

For first testing, `CORS_ORIGINS=*` can be used temporarily, then replaced with the frontend URL.

## Render frontend

```text
Service Type: Static Site
Root Directory: frontend
Build Command: leave blank
Publish Directory: .
Environment Variables: none
```

The frontend loads the verified production shortlist from `frontend/data/production_shortlist.json` immediately, then syncs with the FastAPI backend quietly when available.

## Submission items

Submit these separately in the challenge portal when required:

1. GitHub repository link.
2. `docs/TalentSignal_RankAI_Approach_Deck.pdf`.
3. `submission.csv`.

© 2026 Ayush Anand · TalentSignal_RankAI™ · All rights reserved.
