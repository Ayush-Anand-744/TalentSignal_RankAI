# Deployment Guide — TalentSignal_RankAI

TalentSignal_RankAI uses a professional two-service deployment:

- FastAPI backend on Render Web Service using Docker.
- Static frontend on Render Static Site.

No MongoDB, Google OAuth, or Streamlit service is required.

## Backend

Create a Render Web Service:

```text
Name: talentsignal-rankai-backend
Runtime: Docker
Root Directory: .
Dockerfile Path: Dockerfile
```

Environment:

```text
CORS_ORIGINS = https://talentsignal-rankai.onrender.com
```

During initial testing only, you may temporarily use:

```text
CORS_ORIGINS = *
```

Backend test URL:

```text
https://talentsignal-rankai-backend.onrender.com/docs
```

## Frontend

Create a Render Static Site:

```text
Name: talentsignal-rankai
Root Directory: frontend
Build Command: leave blank
Publish Directory: .
Environment Variables: none
```

The frontend is static and already contains the validated production shortlist, so it loads immediately without waiting for the backend API.

## Final live links

```text
Frontend: https://talentsignal-rankai.onrender.com
Backend Docs: https://talentsignal-rankai-backend.onrender.com/docs
```

## Challenge submission files

Use:

```text
submission.csv
docs/TalentSignal_RankAI_Approach_Deck.pdf
GitHub repository link
```
