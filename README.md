# Cited Legal Research Assistant

An AI-powered legal research assistant focused on Indian IT and data protection legislation. It combines keyword-based and semantic retrieval to identify relevant legal provisions and generate answers supported by section citations and source excerpts.

## Features

- User registration and JWT-based authentication.
- AI-powered legal question answering using Google Gemini.
- Hybrid semantic and keyword-based legal retrieval.
- Supporting section and rule citations.
- Research thread creation and management.
- Saved research answers.
- Pinned legal sections.
- Printable research notes with source excerpts.
- AI usage and latency monitoring.
- Retrieval evaluation dataset and evaluation script.
- Official-source filtering during legal retrieval.

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python 3.11, FastAPI |
| Database | SQLite, SQLAlchemy |
| LLM | Google Gemini API |
| Embeddings | FastEmbed |
| Authentication | JWT |
| PDF extraction | PyMuPDF |
| Testing | pytest |
| Frontend | HTML, CSS, JavaScript |

## Legal Corpus

The application supports four legal documents:

1. Information Technology Act, 2000 (Original Gazette Text).
2. Digital Personal Data Protection Act, 2023.
3. Information Technology (Intermediary Guidelines and Digital Media Ethics Code) Rules, 2021.
4. Information Technology (Reasonable Security Practices and Procedures and Sensitive Personal Data or Information) Rules, 2011.

### Source limitations

- The IT Act source is the original Gazette text, not a consolidated version incorporating all subsequent amendments.
- The Intermediary Rules source is updated as of 6 April 2023. Later amendments may not be reflected.
- The SPDI Rules source is hosted by a third party, is marked nonofficial, and is excluded from legal retrieval.
- The DPDP Act has phased commencement provisions. Check the applicable commencement notifications before relying on individual provisions.

Users should verify current legislation, amendments, notifications and commencement status against official government publications.

**Disclaimer:** This application is a legal research aid and not a substitute for professional legal advice.

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/Karthik-kulal8050/cited-legal-research-assistant.git
cd cited-legal-research-assistant
```

### 2. Create and activate a virtual environment

Windows PowerShell:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```powershell
python -m pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root using `.env.example` as a template.

Configure the following variables:

```env
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
AUTH_SECRET_KEY=generate_a_unique_secret_here
```

- `GEMINI_API_KEY`: Your Google Gemini API key.
- `GEMINI_MODEL`: Gemini model used for answer generation.
- `AUTH_SECRET_KEY`: A securely generated, unique authentication secret.

Never commit your `.env` file or expose API keys.

### 5. Prepare the legal corpus

The database, original PDF files and extracted legal provision export are not included in this repository.

Create the source directory:

```powershell
New-Item -ItemType Directory -Force data\raw
```

Obtain the source documents and place them in `data/raw/` using these exact filenames:

| Document | Required filename |
|---|---|
| Information Technology Act, 2000 | `it_act_2000.pdf` |
| Digital Personal Data Protection Act, 2023 | `dpdp_act_2023.pdf` |
| Intermediary Guidelines Rules, 2021 | `it_intermediary_rules_2021.pdf` |
| SPDI Rules, 2011 | `it_spdi_rules_2011.pdf` |

Source references:

- IT Act: https://www.indiacode.nic.in/indiacode/handle/123456789/1999?locale=en
- DPDP Act: https://www.indiacode.nic.in/indiacode/handle/123456789/22037?view_type=browse
- Intermediary Rules: https://www.meity.gov.in/static/uploads/2024/02/Information-Technology-Intermediary-Guidelines-and-Digital-Media-Ethics-Code-Rules-2021-updated-06.04.2023-.pdf
- SPDI Rules: https://www.dataguidance.com/sites/default/files/in098en.pdf

Check the source and applicable redistribution terms before using or redistributing any document.

Run the corpus preparation scripts from the project root:

```powershell
python ingest_corpus.py
python generate_embeddings.py
python export_evaluation_provisions.py
```

These scripts:

- `ingest_corpus.py` extracts and stores provisions from the four source PDFs.
- `generate_embeddings.py` generates and stores embeddings for chunks that do not already have embeddings for the configured model.
- `export_evaluation_provisions.py` exports provisions from documents marked as official sources for evaluation.

The SPDI document is marked nonofficial and excluded from legal retrieval and the official-source evaluation export.

The application creates its SQLite database tables automatically during startup.

### 6. Start the application

From the project root:

```powershell
uvicorn backend.app.main:app --reload
```

### 7. Open the application

Application:

http://127.0.0.1:8000

API documentation:

http://127.0.0.1:8000/docs

Register an account and log in to use authenticated features.

## Evaluation

The `evaluation/` directory contains:

- `evaluation_questions.json` - 40 evaluation questions and expected relevant provisions.
- `run_evaluation.py` - retrieval evaluation script.
- `inspect_results.py` - evaluation result inspection utility.
- `results.json` - recorded evaluation results.

The extracted `official_provisions.json` file is generated locally and is not included in the public repository.

Generate the export before running evaluation:

```powershell
python export_evaluation_provisions.py
```

Run the evaluation from the project root:

```powershell
python -m evaluation.run_evaluation
```

### Evaluation Results

The retrieval system was evaluated using 40 questions covering the IT Act, 2000, DPDP Act, 2023, and Intermediary Rules, 2021.

| Metric | Result |
|---|---:|
| Precision@5 | 0.205 |
| Recall@5 | 1.000 |
| Mean Reciprocal Rank (MRR) | 0.940 |
| Questions with relevant results | 40/40 |

These results measure retrieval performance against expected relevant provisions. They do not independently establish the correctness of generated answers or citations.

## Tests

Run the automated test suite:

```powershell
python -m pytest -q
```

The current test suite includes four parser validation tests covering the provision counts of the four source documents.

**Note:** Tests requiring source PDFs are skipped if the corresponding files are not available locally.

## Security

- Keep `.env` private.
- Never commit API keys or authentication secrets.
- Use a unique authentication secret for each installation.
- Do not expose the development server publicly without appropriate production security configuration.

## License

No formal open-source license has been assigned yet. All rights remain with their respective owners unless otherwise stated.