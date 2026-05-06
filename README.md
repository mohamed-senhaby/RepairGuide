# RepairGuide — Bachelor Thesis Repository

**Author:** Mohamed Senhaby  
**Matriculation Number:** 3154171  
**University:** Universität Duisburg-Essen, Campus Duisburg  
**Faculty:** Fakultät für Ingenieurwissenschaften  
**Chair:** Lehrstuhl für Produktentstehungsprozesse und Datenmanagement  
**Degree:** Bachelor of Science Computer Engineering ISE  
**First Examiner:** Prof. Dr.-Ing. A. Nagarajah  
**Second Examiner:** Christine Kocks  
**Year:** 2026  

---

## Thesis Title

**German:** Automatisierte Filterung relevanter Reparaturinformationen aus unstrukturierten Datenquellen mittels Sprachmodellen

**English:** Automated filtering of relevant repair information from unstructured data sources using language models

---

## Abstract

This bachelor thesis addresses the structured organisation of publicly available repair information with the goal of developing a formally defined, AR-compatible, and automatically populatable data structure. The starting point is a systematic manual analysis of 26 repair sources from different origins — manufacturer websites, community platforms, and video portals — in which 664 information elements were classified according to their relevance and examined for their suitability for AR-assisted systems. On this basis, a JSON-LD schema is developed that extends the international standard Schema.org HowTo with repair-specific and AR-specific fields. The subsequent prototypical implementation of a web scraper in Python demonstrates that the developed structure can be populated not only manually but also automatically. Validation shows that the developed schema can fully represent repair data from different sources and formats, while at the same time providing the foundation for an AI-supported, AR-capable repair platform.

---

## Repository Structure

```
RepairGuide/
│
├── README.md                          # This file
├── app.py                             # Streamlit user interface
├── requirements.txt                   # Python dependencies
│
├── schema/
│   ├── repairguide_schema.json        # Complete RepairGuide JSON-LD schema specification
│   └── repairguide_example_S01.json   # Populated schema example based on source S01
│
├── scraper/
│   ├── extractor.py                   # Source-specific content extractors
│   ├── ai_classifier.py               # AI-based classification stage
│   ├── ai_prompt.py                   # System prompt for Gemini API
│   ├── translations.py                # German/English language support
│   └── __init__.py                    # Package initialiser
│
└── validation/
    ├── Repair_Source_Analysis_Template.xlsx   # Source analysis dataset and validation results
    └── analyized_Files/               # Per-source validation output files
```

---

## Repository Contents

### schema/
Contains the RepairGuide JSON-LD schema developed in Chapter 4 of the thesis.

- **repairguide_schema.json** — The complete formal schema specification, extending Schema.org HowTo with repair-specific and AR-specific fields. Includes all 13 top-level blocks: device information, source metadata, tools, safety warnings, error codes, problem descriptions, troubleshooting entries, context information, tips, prerequisite steps, main repair steps, HowToStep definition, and ARRelevance definition.

- **repairguide_example_S01.json** — A fully populated RepairGuide document based on source S01, the iFixit guide for cleaning a drain blockage on a Bosch Avantixx 7 washing machine. Demonstrates all element types including safety warnings, tools, prerequisite steps, main repair steps with AR relevance annotations, and tips.

### scraper/
Contains the Python web scraper implemented in Chapter 5 of the thesis. The scraper follows a two-stage pipeline architecture separating source-specific content extraction from AI-based semantic classification.

**Stage 1 — Source-specific extraction (extractor.py):**
- iFixit guides: BeautifulSoup/lxml DOM parsing
- Manufacturer HTML pages: generalised DOM-tree analysis with Playwright fallback
- YouTube videos: youtube-transcript-api transcript extraction
- PDF documents: PyMuPDF block-level text extraction

**Stage 2 — AI-based classification (ai_classifier.py):**
- Sends extracted content to Gemini 2.5 Pro via Google Generative AI API
- Applies the RepairGuide classification framework (criteria A1–C4, AR levels HIGH/MEDIUM/LOW)
- Returns a fully populated RepairGuide JSON-LD document

### validation/
Contains the complete source analysis dataset from Chapter 3, including:
- **Source_Overview** sheet: all 26 sources with URLs, source types, and repair types
- **Element_Classification** sheet: all 664 classified information elements with criterion codes and AR relevance levels
- Validation results comparing automated and manual classifications across all 26 sources

---

## How to Run the Scraper

### Prerequisites
- Python 3.10 or higher
- A Google Gemini API key (free tier available at https://aistudio.google.com)

### Installation

```bash
# Clone the repository
git clone https://github.com/MohamedSenhaby/RepairGuide.git
cd RepairGuide

# Install dependencies
pip install -r scraper/requirements.txt

# Install Playwright browser (required for anti-bot protected manufacturer pages)
playwright install chromium
```

### Running the application

```bash
streamlit run scraper/app.py
```

Then open your browser at **http://localhost:8501**

### Testing API Key

To quickly test the application without creating your own API key, you can use the following key:

```
AIzaSyBwc40jrZ4B6yPty-ac_zRIqiKnORGLwGo
```

> **Note:** This key is provided for testing purposes only. Usage may be limited or revoked at any time.

### Usage
1. Enter your **Gemini API key** in the sidebar (or use the test key above)
2. Select input mode: **URL**, **PDF upload**, or **pasted text**
3. Enter the repair source URL or upload a PDF
4. Click **Extract and Classify**
5. View the structured RepairGuide output
6. Download the result as a **.json** file

---

## Schema Overview

The RepairGuide schema extends Schema.org HowTo with two namespaces:

```json
{
  "@context": {
    "@vocab": "https://schema.org/",
    "repair": "https://repairguide.schema.org/"
  },
  "@type": ["HowTo", "repair:RepairGuide"]
}
```

### AR Relevance Classification
Each element carries an embedded ARRelevance object encoding four interaction types derived from Henderson and Feiner (2011):

| AR Criteria | Description |
|---|---|
| AR1 | Spatial navigation — locating components in space |
| AR2 | Physical action guidance — step-by-step physical instructions |
| AR3 | Visual component identification — recognising named parts |
| AR4 | Precision positioning — measurements and alignment |

**AR Level assignment:**
- **HIGH** — two or more AR criteria active, or AR1 active alone
- **MEDIUM** — exactly one criterion from AR2 or AR3
- **LOW** — no AR criteria active

---

## Validation Results Summary

The automated pipeline was validated against all 26 manually analysed sources:

| Metric | Value |
|---|---|
| Total elements analysed | 664 |
| Correctly classified | 483 (72.7%) |
| Incorrectly classified | 70 (10.5%) |
| Missing from output | 111 (16.7%) |
| Overall agreement rate | 87.3% |
| Sources with 100% agreement | 6 (S02, S03, S05, S06, S16, S21) |

---

## References

Key references for this work:

- Henderson, S. J.; Feiner, S. (2011): Exploring the Benefits of Augmented Reality Documentation for Maintenance and Repair. IEEE Transactions on Visualization and Computer Graphics 17(10), pp. 1355–1368.
- Kushmerick, N.; Weld, D. S.; Doorenbos, R. (1997): Wrapper Induction for Information Extraction. IJCAI-97, pp. 729–735.
- Noy, N. F.; McGuinness, D. L. (2001): Ontology Development 101. Stanford KSL Technical Report KSL-01-05.
- Laender, A. H. F. et al. (2002): A brief survey of web data extraction tools. ACM SIGMOD Record 31(2), pp. 84–93.

---

## License

This repository is submitted as part of a bachelor thesis at Universität Duisburg-Essen. All rights reserved. The code and materials may be used for academic and research purposes with appropriate attribution.