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

The project currently contains four ingested documents:

1. Information Technology Act, 2000 (Original Gazette Text).
2. Digital Personal Data Protection Act, 2023.
3. Information Technology (Intermediary Guidelines and Digital Media Ethics Code) Rules, 2021.
4. Information Technology (Reasonable Security Practices and Procedures and Sensitive Personal Data or Information) Rules, 2011.

**Source limitations:**

- The IT Act source is the original Gazette text and is not a consolidated version incorporating every subsequent amendment.
- The Intermediary Rules source is updated as of 6 April 2023; later amendments may not be reflected.
- The SPDI Rules source is hosted by a third party and is marked as nonofficial. It is excluded from legal retrieval.
- The DPDP Act has phased commencement provisions. Check the applicable commencement notifications before relying on individual provisions.

Users should verify current legislation, amendments, notifications and commencement status against official government publications.

This application is a legal research aid and not a substitute for professional legal advice.

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/Karthik-kulal8050/cited-legal-research-assistant.git
cd cited-legal-research-assistant
```

### 2. Create a virtual environment

```bash
python -m venv venv
```

Activate it on Windows:

```powershell
venv\Scripts\activate
```

### 3. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root using `.env.example` as a template.

Configure:

- `GEMINI_API_KEY`: Your Google Gemini API key.
- `GEMINI_MODEL`: Configured Gemini model.
- `AUTH_SECRET_KEY`: A securely generated, unique authentication secret.

Never commit your `.env` file or expose API keys.

### 5. Prepare the database and corpus

The project uses SQLite and SQLAlchemy.

The corpus preparation scripts are:

- `ingest_corpus.py` – ingests the additional rules documents defined in the script.
- `generate_embeddings.py` – generates and stores embeddings for chunks that do not already have embeddings for the configured model.
- `export_evaluation_provisions.py` – exports provisions from documents marked as official sources into the evaluation directory.

The existing project corpus and database are not included in the public repository. Follow the corpus preparation instructions and use permitted source documents before running the application.

### 6. Start the backend

From the project root:

```bash
uvicorn backend.app.main:app --reload
```

### 7. Open the application

Open:

`http://127.0.0.1:8000`

API documentation:

`http://127.0.0.1:8000/docs`

## Evaluation

The `evaluation/` directory contains:

- `evaluation_questions.json` – evaluation questions and expected relevant provisions.
- `official_provisions.json` – exported official-source provisions.
- `run_evaluation.py` – retrieval evaluation script.

Run:

```bash
python -m evaluation.run_evaluation
```

The current evaluation measures retrieval performance, including Precision@5, Recall@5 and Mean Reciprocal Rank (MRR). It does not independently measure the correctness of every generated answer or citation.

### Evaluation Results

The retrieval system was evaluated using a dataset of 40 questions covering the IT Act, 2000, DPDP Act, 2023, and Intermediary Rules, 2021.

| Metric | Result |
|---|---:|
| Precision@5 | 0.205 |
| Recall@5 | 1.000 |
| Mean Reciprocal Rank (MRR) | 0.940 |
| Questions with relevant results | 40/40 |

These results measure retrieval performance against the expected relevant provisions. They do not independently establish the correctness of generated answers or citations.

Run the evaluation from the project root:

```bash
python -m evaluation.run_evaluation
```

## Tests

Run the automated tests:

```bash
python -m pytest -q
```

The current automated test suite includes four parser validation tests covering the provision counts of the four ingested documents.

## Security

- Keep `.env` private.
- Never commit API keys or authentication secrets.
- Use a unique authentication secret for each installation.
- Do not expose the development server publicly without appropriate production security configuration.

## License

Academic and research use. No formal open-source license has been assigned yet.