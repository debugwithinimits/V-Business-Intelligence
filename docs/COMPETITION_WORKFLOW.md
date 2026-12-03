# NEC Competition Staged Workflow

V Business Intelligence guides you through 4 reviewable stages so you stay in control and never export unverified slides:

## Stage 1 — Problem, Stakeholders & Local Research
- Understands the challenge prompt, identifies the underlying root cause, maps stakeholders, and retrieves relevant frameworks/citations from the local **Knowledge Vault**.
- **Edit & Approve** before proceeding.

## Stage 2 — Multiple Solutions & Selection
- Generates 3 distinct solution options, scores feasibility and impact (out of 10), and recommends the strongest option with rationale.
- **Edit & Approve** before proceeding.

## Stage 3 — Execution Roadmap, Deterministic Finance, Risks & KPIs
- Builds a phased execution roadmap, INR budget items, risk register, and KPIs.
- **Financial numbers are computed deterministically by `finance/engine.py`**, never invented by the language model.
- **Edit & Approve** before proceeding.

## Stage 4 — 11-Slide Pitch Deck Review & Explicit Export
Generates an editable 11-slide specification:
1. Problem
2. Market Opportunity
3. Target Customer
4. Proposed Solution
5. Business Model
6. Competitive Advantage
7. Financial Projections (verified engine numbers + scenario chart)
8. Implementation
9. Risks
10. Impact
11. Closing Pitch

Nothing is exported until you click **Generate Presentation** / **Export All Files**.
