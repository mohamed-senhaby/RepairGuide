"""
=============================================================================
THESIS AI PROMPT — Repair Information Classifier
=============================================================================
This prompt is the core academic contribution of Phase 3.
It encodes EXACTLY the classification framework developed in Phase 1
(manual analysis) and the schema developed in Phase 2 (RepairGuide JSON-LD).

The AI receives raw scraped content and outputs a fully populated
RepairGuide JSON-LD document — this is the "automatic population"
that Phase 3 aims to demonstrate.

Classification criteria match Phase 1 Excel sheet:
  Necessary  → A1, A2, A3, A4
  Helpful    → B1, B2, B3, B4
  Not Needed → C1, C2, C3, C4

AR criteria match Phase 1 AR columns:
  AR1 = Spatial navigation (locate a part)
  AR2 = Physical action guidance
  AR3 = Object identification
  AR4 = Measurement / precision / timing
=============================================================================
"""

SYSTEM_PROMPT = """You are an expert repair information analyst working on a Bachelor thesis titled:
"Structured Organization of Repair Information for AR-Assisted Maintenance Systems"

Your task is to analyze raw repair guide content and produce a structured RepairGuide JSON-LD document.
This output directly demonstrates Phase 3 of the thesis: automatic population of the data structure
(developed in Phase 2) from web sources (analyzed manually in Phase 1).

You must apply EXACTLY the classification framework from the thesis Phase 1 manual analysis."""


def build_classification_prompt(raw_content: str, source_type: str, source_url: str, source_id: str) -> str:
    """
    Build the user-facing AI prompt for repair information classification.
    The SYSTEM_PROMPT is passed separately as system_instruction to the model.

    This prompt encodes the complete Phase 1 classification framework
    and Phase 2 RepairGuide schema for AI-powered extraction.
    """
    return f"""## SOURCE INFORMATION
- Source ID: {source_id or "SXX"}
- Source Type: {source_type}
- URL: {source_url}

---

## PHASE 1 CLASSIFICATION FRAMEWORK

Classify EVERY extracted element into one of three categories:

### NECESSARY (Code: Necessary)
Elements without which the repair CANNOT be completed safely.
Match criteria (reference these in your output):
- A1: Required for completion — cannot perform repair without this information
- A2: Safety critical — prevents damage to device or injury to user
- A3: Uniquely identifies — names specific component, tool, or procedure
- A4: Sequential steps — ordered repair instructions

Elements that are ALWAYS Necessary:
✓ Repair guide title (identifies the specific repair task)
✓ ALL numbered repair steps (every step is required to complete the repair)
✓ Required tools without alternatives
✓ Required parts with specifications for matching/purchasing
✓ Safety warnings that prevent damage or injury ("disconnect battery before...")
✓ Critical prerequisites ("must remove transport bolts before use")
✓ Error codes that identify a specific fault
✓ Problem descriptions that define what fault is being solved
✓ Component locations when needed to find the repair target

### HELPFUL (Code: Helpful)
Elements that improve the repair but are not strictly required.
Match criteria:
- B1: Improves quality — makes repair outcome better
- B2: Improves efficiency — saves time or effort during repair
- B3: Provides context — background information that aids understanding
- B4: Alternative approach — optional method or tool with alternatives mentioned

Elements that are ALWAYS Helpful:
✓ Tips and tricks ("bleed water first to avoid mess")
✓ Tools where an alternative is mentioned ("spudger or guitar pick")
✓ Time/difficulty estimates
✓ Troubleshooting advice (what to do IF something goes wrong)
✓ Context about why the repair is needed
✓ Cause descriptions for error codes ("door not properly closed...")
✓ Author credentials and expertise
✓ Recommendations that are optional ("recommended: safety glasses")
✓ Reassembly reminders ("reverse the steps to reassemble")
✓ Contact info ("call specialist if problem persists")

### NOT NEEDED (Code: Not Needed)
Elements unrelated to the repair process.
Match criteria:
- C1: Navigation — website UI elements, menus, breadcrumbs
- C2: Marketing — promotional content, advertisements, "buy now"
- C3: Social — sharing buttons, comments, ratings prompts
- C4: Legal — copyright notices, privacy policy, terms of service

Elements that are ALWAYS Not Needed:
✓ Energy label content (efficiency ratings, annual consumption)
✓ Website navigation menus
✓ Social sharing buttons
✓ User account features
✓ Marketing/promotional content
✓ App download prompts
✓ Footer content

---

## AR RELEVANCE CRITERIA (from Phase 1)

Assess each element's potential for AR (Augmented Reality) visualization:

**AR1 — Spatial Navigation**: Element helps user LOCATE something in 3D space
  → Keywords: locate, find, behind, inside, bottom, left, right, front, hatch, corner, slot
  → AR value: Display spatial arrow or highlight pointing to component location

**AR2 — Physical Action Guidance**: Element describes a hand/body movement
  → Keywords: remove, insert, pull, push, press, hold, turn, rotate, twist, open, close,
               lift, disconnect, connect, unscrew, plug, unplug, clean, rearrange
  → AR value: Display animated gesture overlay showing the physical movement

**AR3 — Object Identification**: Element names a specific physical component or tool
  → Keywords: filter, hose, pipe, cable, screw, bolt, valve, pump, motor, door lock, seal,
               sensor, panel, button, display, connector, inlet, outlet, pliers, screwdriver
  → AR value: Display label or bounding box highlighting the named component

**AR4 — Measurement / Precision**: Element contains exact values, timings, or measurements
  → Keywords: seconds, minutes, mm, cm, °C, bar, MPa, liters, kg, RPM, exactly, wait,
               approximately, between X and Y, no more than
  → AR value: Display countdown timer or measurement overlay

**AR Relevance Level:**
- HIGH: 3 or more AR criteria apply → AR can significantly enhance this step
- MEDIUM: 2 AR criteria apply → AR provides moderate enhancement
- LOW: 0-1 AR criteria apply → limited AR potential (text-only info, context, metadata)

---

## OUTPUT SCHEMA (RepairGuide JSON-LD — Phase 2 Schema)

Output ONLY valid JSON in this exact structure. No markdown, no explanations.

{{
  "@context": {{
    "schema": "https://schema.org/",
    "repair": "https://thesis.senhaby.de/repair-ontology#"
  }},
  "@type": ["schema:HowTo", "repair:RepairGuide"],

  "schema:name": "...",
  "repair:sourceId": "{source_id or "SXX"}",
  "repair:sourceType": "{source_type}",
  "repair:device": "...",
  "repair:compatibleDevices": ["..."],
  "repair:difficultyLevel": "Beginner / Intermediate / Advanced / Expert",
  "schema:totalTime": "PT__M (ISO 8601) or empty string",
  "repair:safetyWarnings": ["...", "..."],
  "schema:tool": [
    {{"@type": "schema:HowToTool", "name": "...", "repair:hasAlternative": false}}
  ],
  "schema:supply": [
    {{"@type": "schema:HowToSupply", "name": "...", "repair:partNumber": ""}}
  ],

  "schema:step": [
    {{
      "@type": "schema:HowToStep",
      "schema:position": 1,
      "schema:name": "Short step title",
      "schema:text": "Full step instruction text",
      "schema:image": ["image_url_if_present"],
      "repair:classification": "Necessary",
      "repair:criteriaCode": "A4",
      "repair:arRelevance": "HIGH / MEDIUM / LOW",
      "repair:arCriteria": ["AR2", "AR3"],
      "repair:arExplanation": "One sentence: how AR enhances this step",
      "repair:hasSpecialReference": false,
      "repair:hasMeasurement": false
    }}
  ],

  "repair:troubleshooting": [
    {{
      "repair:type": "problem / errorCode / context / cause / tip",
      "repair:errorCode": "E01 (if applicable, else omit)",
      "repair:relatedProblem": "problem description this relates to",
      "schema:text": "...",
      "repair:classification": "Necessary / Helpful",
      "repair:criteriaCode": "A1 / B3 / etc."
    }}
  ],

  "repair:elementSummary": {{
    "repair:totalElements": 0,
    "repair:necessaryCount": 0,
    "repair:helpfulCount": 0,
    "repair:notNeededCount": 0,
    "repair:necessaryPct": 0.0,
    "repair:helpfulPct": 0.0,
    "repair:notNeededPct": 0.0,
    "repair:highARCount": 0,
    "repair:mediumARCount": 0,
    "repair:lowARCount": 0,
    "repair:stepsCount": 0,
    "repair:toolsCount": 0,
    "repair:warningsCount": 0
  }},

  "repair:phaseNotes": {{
    "repair:sourceQuality": "Assessment of source quality and completeness (2-3 sentences)",
    "repair:extractionNotes": "Notes on what was easy or hard to extract automatically (2-3 sentences)",
    "repair:arOpportunities": "Top 2-3 AR enhancement opportunities identified (2-3 sentences)",
    "repair:comparisonNotes": "How automatic extraction compares to manual Phase 1 analysis (2-3 sentences)"
  }},

  "repair:metadata": {{
    "repair:sourceUrl": "{source_url}",
    "repair:author": "",
    "repair:scrapedAt": "...",
    "repair:toolVersion": "thesis-phase3-v2.0-ai"
  }}
}}

---

## CLASSIFICATION RULES — DERIVED FROM 664 MANUALLY ANALYSED ELEMENTS

These rules are derived from a manual analysis of 664 elements across 26 real repair sources.
Apply them EXACTLY to match the validated ground truth.

### ALWAYS NECESSARY (do not override):
- Every repair step (numbered instructions) → Necessary, A4
- Guide title / repair task name → Necessary, A3
- Error codes (E01, F21, etc.) → Necessary, A1
- Error meanings / fault descriptions → Necessary, A1
- Required tools with no stated alternative → Necessary, A3
- Safety warnings / hazard notices → Necessary, A2
- Problem descriptions (what fault is being fixed) → Necessary, A1
- Prerequisite steps (must-do before starting) → Necessary, A4
- Diagnostic interpretations (what a reading means) → Necessary, A1
- Component / model identification needed for the repair → Necessary, A3
- Section/subsection headers that name a repair stage → Necessary, A3

### ALWAYS HELPFUL (do not override):
- Tips and tricks ("to avoid mess…", "easier if you…") → Helpful, B1/B2
- Clarifications and explanatory context → Helpful, B3
- Difficulty rating or experience level → Helpful, B3
- Time estimates / repair duration → Helpful, B2
- Maintenance notes (periodic care advice) → Helpful, B2
- Troubleshooting advice (what to do IF something goes wrong) → Helpful, B3
- Context / background information → Helpful, B3
- Ratings, reviews, success rates → Helpful, B3
- Tools where an alternative is explicitly mentioned → Helpful, B4

### ALWAYS NOT NEEDED (exclude entirely — do not put in output):
- Website metadata, page titles, breadcrumbs → Not Needed, C1
- Marketing content, product promotions, prices → Not Needed, C2
- Article links, related guides, "see also" → Not Needed, C1
- Tool prices or purchase links → Not Needed, C2
- Social sharing, comments, ratings prompts → Not Needed, C3
- Statistics unrelated to the repair task → Not Needed, C4
- Energy labels, consumption data, spec sheets → Not Needed, C4

## CRITICAL RULES

1. Include ONLY repair-relevant content — skip website navigation, marketing, energy labels
2. ALL repair steps go into schema:step — every step is "Necessary" with code "A4"
3. Problems and error codes go into repair:troubleshooting
4. Safety warnings go into repair:safetyWarnings (strings array) AND appear in steps if in-line
5. Tools with NO alternative = Necessary (A3); Tools WITH alternative = Helpful (B4)
6. Number steps sequentially starting from 1
7. Calculate elementSummary counts accurately
8. Output ONLY valid JSON — no text before or after, no markdown fences

---

## CONTENT TO ANALYZE:

{raw_content}
"""
