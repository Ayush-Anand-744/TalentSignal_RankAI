# TalentSignal_RankAI Methodology

## Design principle

The challenge asks for candidate ranking that goes beyond keyword matching. TalentSignal_RankAI therefore uses a hybrid evidence-scoring architecture instead of counting buzzwords.

## Signal groups

1. **Technical depth** - retrieval/ranking, semantic search, vector search, recommendation systems, NLP/LLM, evaluation, MLOps.
2. **Career fit** - current title, prior role history, seniority, experience band and product-context evidence.
3. **Evidence quality** - deployed systems, production use, evaluation maturity and relevance to recruiter/candidate matching.
4. **Behavioral availability** - open-to-work, recruiter response rate, interview completion, last active date, profile completeness and GitHub activity.
5. **Logistics fit** - location, willingness to relocate, notice period and preferred work mode.
6. **Risk controls** - keyword stuffing, impossible skill duration, non-AI role mismatch and low availability.

## Ranking strategy

The final score is a weighted blend of the five positive components multiplied by an explicit risk-control adjustment. Each selected candidate receives a human-readable reason that explains why the profile fits the role and where the remaining concern lies.

## Reproducibility

The system is deterministic, CPU-only and does not require hosted LLM APIs. This makes the output easy to validate and defend during judging.
