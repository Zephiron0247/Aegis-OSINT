"""
backend/main.py
The conductor. Runs plan -> search -> verify -> synthesize.

KEY CHANGES:
- Extracts company_name and threads it through to verifier (kills cross-company confusion)
- Uses batch synthesizer (2 LLM calls instead of 6, saves ~60% tokens)
- Catches groq.RateLimitError specifically and returns a graceful partial report
  instead of a bare 500
"""

from dotenv import load_dotenv
load_dotenv()

import groq as groq_lib
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.planner import plan_investigation
from backend.tools.search import web_search
from backend.verifier import verify_sub_question
from scoring.trace import Tracer
from scoring.synthesizer import (
    synthesize_overview,
    synthesize_all_key_findings,
    compute_overall_confidence,
)
from scoring.report_builder import group_claims_by_pillar, extract_risk_flags, consolidate_pillar_claims
from scoring.models import (
    InvestigationRequest, InvestigationReport, PillarSummary, Pillar, MethodologyResponse
)
from backend.company_profile import fetch_company_profile

app = FastAPI(title="OSINT Investigative Agent")

app.mount("/static", StaticFiles(directory="frontend"), name="static")

@app.get("/")
def root():
    return FileResponse("frontend/index.html")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/investigate", response_model=InvestigationReport)
def investigate(request: InvestigationRequest):
    tracer = Tracer()
    query = request.query

    # Extract the canonical company name up front — used everywhere downstream
    company_name = query

    tracer.log("plan", f"Identifying research target: '{company_name}'")
    tracer.log("plan", f"Breaking down investigation into 5 research pillars...")
    tracer.log("plan", "Pulling basic company profile (website, HQ, contact).")
    company_profile = fetch_company_profile(query)
    
    try:
        sub_questions = plan_investigation(query)
    except groq_lib.RateLimitError:
        return _rate_limit_response(query, company_name, tracer)

    tracer.log("plan", f"Generated {len(sub_questions)} targeted sub-questions.")

    all_claims = []
    for sq in sub_questions:
        pillar_str = sq.get("pillar", "")
        question = sq.get("question", "")

        try:
            pillar = Pillar(pillar_str)
        except ValueError:
            tracer.log("plan", f"Skipping unknown pillar: {pillar_str}")
            continue

        try:
            tracer.log("search", f"[{pillar.value}] Searching the web...")
            results = web_search(question, max_results=5)
            tracer.log("search", f"Found {len(results)} sources for '{pillar.value}'.")

            tracer.log("verify", f"[{pillar.value}] Extracting and cross-checking claims...")
            claims = verify_sub_question(
                question, results, pillar, company_name=company_name
            )
            tracer.log(
                "verify",
                f"Verified {len(claims)} relevant claim(s) for '{pillar.value}'.",
            )
            all_claims.extend(claims)

        except groq_lib.RateLimitError:
            tracer.log("verify", f"Rate limit reached — skipping remaining LLM calls.")
            break
        except Exception as e:
            tracer.log(
                "verify",
                f"Could not process '{pillar.value}' — skipping this angle.",
            )

    tracer.log("synthesize", "Grouping findings by category.")
    grouped = group_claims_by_pillar(all_claims)
    risk_flags = extract_risk_flags(all_claims)

    tracer.log("synthesize", "Writing investigation overview...")
    try:
        overview = synthesize_overview(company_name, all_claims)
    except groq_lib.RateLimitError:
        overview = f"Rate limit reached during synthesis. {len(all_claims)} claims were collected — see findings below."

    tracer.log("synthesize", "Generating key findings for each pillar (single batch call)...")
    try:
        key_findings = synthesize_all_key_findings(grouped)
    except groq_lib.RateLimitError:
        key_findings = {p.value: "Rate limit reached — summary unavailable." for p in Pillar}

    pillar_summaries = []
    for pillar in Pillar:
        pillar_claims = consolidate_pillar_claims(grouped.get(pillar, []), max_claims=6)
        kf = key_findings.get(pillar.value, "No verifiable information found.")
        pillar_summaries.append(
            PillarSummary(
                pillar=pillar,
                key_finding=kf,
                summary=kf,  # kept for schema compat
                claims=pillar_claims,
            )
        )
        tracer.log("synthesize", f"Pillar complete: {pillar.value} — {len(pillar_claims)} claim(s).")

    overall_confidence = compute_overall_confidence(all_claims)
    tracer.log(
        "synthesize",
        f"Investigation complete. Overall confidence: {overall_confidence.value}. "
        f"Total claims: {len(all_claims)}.",
    )

    return InvestigationReport(
    query=query,
    company_profile=company_profile,
    overview=overview,
    pillar_summaries=pillar_summaries,
    risk_flags=risk_flags,
    trace=tracer.get_trace(),
    overall_confidence=overall_confidence,
    )


def _rate_limit_response(query: str, company_name: str, tracer: Tracer) -> InvestigationReport:
    """Returns a graceful partial report when Groq's daily token cap is hit."""
    tracer.log("error", "Groq daily token limit reached. Please wait and try again.")
    return InvestigationReport(
        query=query,
        overview=(
            f"The investigation for '{company_name}' could not complete because the "
            f"AI model's daily request limit has been reached. Please wait a few minutes "
            f"(or until midnight UTC for the daily reset) and try again."
        ),
        pillar_summaries=[
            PillarSummary(pillar=p, key_finding="Unavailable — rate limit reached.", summary="", claims=[])
            for p in Pillar
        ],
        risk_flags=[],
        trace=tracer.get_trace(),
        overall_confidence=__import__("scoring.models", fromlist=["ConfidenceLevel"]).ConfidenceLevel.LOW,
    )


@app.get("/methodology", response_model=MethodologyResponse)
def methodology():
    return MethodologyResponse(
        how_claims_are_extracted=(
            "The agent never answers from its own memory. For every research question, "
            "it first searches the live web, then extracts factual claims strictly from "
            "those search results. If a fact isn't present in a real source, it doesn't "
            "become a claim."
        ),
        how_sources_are_tiered=(
            "Every source is classified into one of three tiers based on its domain. "
            "Primary (P): official or regulatory sources — government domains, SEC filings, "
            "wire services, or the company's own website. "
            "Secondary (S): established, editorially-reviewed news outlets. "
            "Tertiary (T): everything else — blogs, forums, aggregators."
        ),
        how_confidence_is_scored=(
            "Each source earns points by tier: Primary=3, Secondary=2, Tertiary=1. "
            "Near-duplicate sources (the same story on multiple sites) are deduplicated "
            "and counted only once. High confidence = score 4+. Medium = 2-3. Low = below 2."
        ),
        confidence_level_meanings={
            "High": "Score 4+ — typically 2+ genuinely independent sources, or at least one official source.",
            "Medium": "Score 2-3 — one independent source, or two lower-tier sources.",
            "Low": "Score below 2 — only one weak or unverified source found.",
        },
    )


@app.get("/health")
def health():
    return {"status": "ok"}