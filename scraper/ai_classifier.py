"""
=============================================================================
AI CLASSIFIER — Phase 3 Automatic Population
=============================================================================
Takes raw scraped content from any source type and uses AI to:
  1. Understand the content semantically (not just regex patterns)
  2. Classify every element using Phase 1 criteria (A1-A4, B1-B4, C1-C4)
  3. Assess AR relevance using Phase 1 AR criteria (AR1-AR4)
  4. Output a fully populated RepairGuide JSON-LD (Phase 2 schema)

Supports:
  - Google Gemini 2.5 Pro

Why AI instead of regex?
  - Understands natural language step formulations
  - Handles multilingual content (German, French, etc.)
  - Correctly classifies ambiguous elements by context
  - Identifies implicit AR opportunities
  - Explains its reasoning (useful for thesis defense)
=============================================================================
"""

import json
import re
import time
from datetime import datetime
from .ai_prompt import build_classification_prompt, SYSTEM_PROMPT


# ─────────────────────────────────────────────────────────────────────────────
# JSON CLEANING
# ─────────────────────────────────────────────────────────────────────────────

def _clean_json(text: str) -> str:
    """Extract and clean JSON from AI response."""
    text = text.strip()
    # Strip markdown code fences
    m = re.search(r"```(?:json)?\s*\n?([\s\S]*?)\n?```", text)
    if m:
        text = m.group(1).strip()
    # Find outermost JSON object
    if not text.startswith("{"):
        start = text.find("{")
        end   = text.rfind("}")
        if start != -1 and end != -1:
            text = text[start:end+1]
    return text.strip()


# ─────────────────────────────────────────────────────────────────────────────
# CLASSIFICATION ENFORCEMENT (derived from 664-element manual analysis)
# ─────────────────────────────────────────────────────────────────────────────

# repair:type values that are always Necessary (from Excel Element_Classification)
_ALWAYS_NECESSARY_TYPES = {
    "problem", "errorcode", "error code", "error mean", "errormean",
    "diagnostic_interpretation", "prerequisite_step", "prerequisite",
    "safety", "warning",
}

# repair:type values that are always Helpful
_ALWAYS_HELPFUL_TYPES = {
    "tip", "comment_tip", "clarification", "context", "troubleshooting",
    "maintenance_note", "difficulty", "rate", "repair_time", "time_estimate",
    "introduction", "result", "conclusion",
}

def _enforce_classification(result: dict) -> dict:
    """
    Correct any misclassifications in AI output based on the rules derived
    from the 664-element manual analysis (Excel Repair_Source_Analysis_Template).

    Rules enforced:
    - All schema:step entries → Necessary / A4  (steps are always required)
    - troubleshooting items:  type determines classification (see lookup tables)
    - safetyWarnings always stay Necessary
    - Tools without alternative → Necessary A3 ; with alternative → Helpful B4
    """
    # 1. Every step is Necessary
    for step in result.get("schema:step", []):
        if step.get("repair:classification") != "Necessary":
            step["repair:classification"] = "Necessary"
            step["repair:criteriaCode"]   = "A4"

    # 2. Troubleshooting items: enforce by repair:type
    for item in result.get("repair:troubleshooting", []):
        rtype = item.get("repair:type", "").lower().replace(" ", "_")
        if rtype in _ALWAYS_NECESSARY_TYPES:
            item["repair:classification"] = "Necessary"
            if not item.get("repair:criteriaCode"):
                item["repair:criteriaCode"] = "A1"
        elif rtype in _ALWAYS_HELPFUL_TYPES:
            item["repair:classification"] = "Helpful"
            if not item.get("repair:criteriaCode"):
                item["repair:criteriaCode"] = "B3"

    # 3. Tools
    for tool in result.get("schema:tool", []):
        has_alt = tool.get("repair:hasAlternative", False)
        tool["repair:classification"] = "Helpful" if has_alt else "Necessary"

    return result


def _post_process(result: dict, source_url: str, source_id: str, source_type: str) -> dict:
    """
    Ensure RepairGuide JSON-LD has all required fields after AI response.
    Fills in any missing metadata and validates counts.
    """
    # Apply classification rules derived from manual analysis
    result = _enforce_classification(result)

    # Ensure metadata fields
    result.setdefault("repair:metadata", {})
    result["repair:metadata"]["repair:scrapedAt"]   = datetime.utcnow().isoformat() + "Z"
    result["repair:metadata"]["repair:sourceUrl"]   = source_url
    result["repair:metadata"]["repair:toolVersion"] = "thesis-phase3-v2.0-ai"
    result.setdefault("repair:sourceId",   source_id)
    result.setdefault("repair:sourceType", source_type)

    # Recalculate element summary from actual data
    steps    = result.get("schema:step", [])
    trouble  = result.get("repair:troubleshooting", [])
    tools    = result.get("schema:tool", [])
    warnings = result.get("repair:safetyWarnings", [])

    all_elements = steps + trouble + tools
    n = len(all_elements)

    necessary = sum(1 for e in all_elements if e.get("repair:classification") == "Necessary")
    helpful   = sum(1 for e in all_elements if e.get("repair:classification") == "Helpful")
    not_needed= sum(1 for e in all_elements if e.get("repair:classification") == "Not Needed")

    ar_high   = sum(1 for s in steps if s.get("repair:arRelevance") == "HIGH")
    ar_medium = sum(1 for s in steps if s.get("repair:arRelevance") == "MEDIUM")
    ar_low    = sum(1 for s in steps if s.get("repair:arRelevance") == "LOW")

    result["repair:elementSummary"] = {
        "repair:totalElements":  n,
        "repair:necessaryCount": necessary,
        "repair:helpfulCount":   helpful,
        "repair:notNeededCount": not_needed,
        "repair:necessaryPct":   round(100 * necessary / n, 1) if n else 0,
        "repair:helpfulPct":     round(100 * helpful   / n, 1) if n else 0,
        "repair:notNeededPct":   round(100 * not_needed/ n, 1) if n else 0,
        "repair:highARCount":    ar_high,
        "repair:mediumARCount":  ar_medium,
        "repair:lowARCount":     ar_low,
        "repair:stepsCount":     len(steps),
        "repair:toolsCount":     len(tools),
        "repair:warningsCount":  len(warnings),
    }
    return result


# ─────────────────────────────────────────────────────────────────────────────
# GEMINI BACKEND
# ─────────────────────────────────────────────────────────────────────────────

def _classify_with_gemini(prompt: str, api_key: str, model: str = "gemini-2.5-pro") -> dict:
    """Send prompt to Google Gemini and parse RepairGuide JSON."""
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        raise ImportError("Install: pip install google-genai")

    client = genai.Client(api_key=api_key)

    config = types.GenerateContentConfig(
        system_instruction = SYSTEM_PROMPT,
        temperature        = 1.0,   # required for thinking models
        max_output_tokens  = 32000,
        response_mime_type = "application/json",
        thinking_config    = types.ThinkingConfig(thinking_budget=2048),
    )

    max_retries = 3
    wait        = 3

    last_error = None
    for attempt in range(max_retries):
        try:
            response = client.models.generate_content(
                model    = model,
                contents = prompt,
                config   = config,
            )
            cleaned = _clean_json(response.text)
            return json.loads(cleaned)
        except json.JSONDecodeError as e:
            last_error = e
            if attempt == max_retries - 1:
                raise
            time.sleep(wait); wait *= 2
        except Exception as e:
            last_error = e
            if "429" in str(e) or "quota" in str(e).lower():
                if attempt == max_retries - 1:
                    raise RuntimeError(f"Gemini rate limit exceeded after {max_retries} retries: {e}") from e
                time.sleep(wait * 5); wait *= 2
            elif attempt == max_retries - 1:
                raise
            else:
                time.sleep(wait)
    raise RuntimeError(f"Gemini classification failed after {max_retries} retries: {last_error}")


# ─────────────────────────────────────────────────────────────────────────────
# PUBLIC INTERFACE
# ─────────────────────────────────────────────────────────────────────────────

def classify_repair_content(
    raw_content:  str,
    source_type:  str,
    source_url:   str,
    source_id:    str  = "",
    ai_provider:  str  = "gemini",
    api_key:      str  = "",
    model:        str  = "",
) -> dict:
    """
    Main entry point: takes raw scraped text, returns RepairGuide JSON-LD.

    This is the core of Phase 3 — automatic population of the RepairGuide
    schema using AI to apply the Phase 1 classification criteria.

    Args:
        raw_content  : Raw text extracted by source-specific scrapers
        source_type  : "ifixit" | "manufacturer" | "reddit" | "youtube" | "pdf"
        source_url   : Original URL (for metadata)
        source_id    : Thesis source ID (e.g. "S01")
        ai_provider  : "gemini" or "claude"
        api_key      : API key for the chosen provider
        model        : Model name (uses sensible defaults if empty)

    Returns:
        RepairGuide JSON-LD dict (Phase 2 schema, populated by AI)
    """
    if not api_key:
        raise ValueError("API key required for AI classification.")

    prompt = build_classification_prompt(
        raw_content = raw_content,
        source_type = source_type,
        source_url  = source_url,
        source_id   = source_id,
    )

    result = _classify_with_gemini(prompt, api_key, model or "gemini-2.5-pro")

    result = _post_process(result, source_url, source_id, source_type)
    return result
