# Multi-Agent Research Assistant

A Python-based research assistant that turns a research question into a structured literature-review report using multiple specialized agents.

The project currently includes a planning agent, academic source retrieval, an evidence extraction agent, and a report-writing agent. It uses structured LLM outputs and caching to reduce unnecessary API calls.

## Current Features

- **Research planning:** Breaks a research question into sub-questions and search queries.
- **Academic source retrieval:** Searches OpenAlex and arXiv.
- **Evidence extraction:** Extracts relevant findings and supporting quotes from paper abstracts.
- **Report generation:** Produces a structured Markdown report using extracted evidence.
- **Structured outputs:** Uses Pydantic models to validate LLM responses.
- **LLM fallback:** Supports Gemini and Groq, with fallback when the primary provider fails.
- **Caching:** Stores completed API responses to avoid repeating identical requests.
- **Baseline comparison:** Supports multi-agent and single-prompt execution.

## Tech Stack

- Python 3.13
- Google Gemini API
- Groq API
- OpenAlex API
- arXiv API
- Pydantic
- HTTPX
- PostgreSQL
- Docker
- Pytest and Ruff

## Project Setup

### 1. Clone the repository

```powershell
git clone https://github.com/YOUR_USERNAME/research-assistant.git
cd research-assistant
```

### 2. Create and activate a virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```powershell
pip install -r requirements.txt
```

### 4. Configure environment variables

Create your local environment file:

```powershell
Copy-Item .env.example .env
```

Add your API keys to `.env`:

```env
GEMINI_API_KEY=your_gemini_api_key
GROQ_API_KEY=your_groq_api_key
OPENALEX_API_KEY=your_openalex_api_key

GEMINI_MODEL=gemini-3.5-flash-lite
GROQ_MODEL=openai/gpt-oss-120b

LLM_PROVIDER=gemini
CACHE_MODE=auto
```

Never commit `.env` or expose API keys publicly.

### 5. Start PostgreSQL

```powershell
docker compose up -d
```

Verify the database connection:

```powershell
python -m scripts.check_db
```

### 6. Run tests

```powershell
ruff check .
pytest
```

## Running the Assistant

Run the multi-agent research workflow:

```powershell
python -m scripts.run_baseline "How does retrieval augmented generation reduce hallucination?"
```

Run the single-prompt baseline for comparison:

```powershell
python -m scripts.run_baseline "How does retrieval augmented generation reduce hallucination?" --single
```

Generated reports and execution statistics are saved under `reports/`.

## Project Structure

```text
research-assistant/
├── app/
│   ├── agents/
│   │   ├── planner.py
│   │   ├── reader.py
│   │   └── writer.py
│   ├── providers/
│   │   ├── gemini.py
│   │   ├── groq.py
│   │   └── llm.py
│   ├── sources/
│   │   ├── openalex.py
│   │   ├── arxiv.py
│   │   └── combine.py
│   ├── cache.py
│   ├── config.py
│   └── schemas.py
├── docs/
├── scripts/
├── tests/
├── .github/
│   └── workflows/
├── .env.example
├── .gitignore
├── docker-compose.yml
├── pyproject.toml
└── requirements.txt
```

## Known Limitations

- Research currently uses paper abstracts rather than full-text papers.
- Workflow execution is not yet resumable after a crash or interruption.
- Individual completed agent stages are not yet persisted as durable workflow checkpoints.
- Extracted claims and generated reports are not independently fact-checked against full papers.
- Quote matching checks whether extracted quotes appear in the source abstract; this does not establish that the associated claim is correct.
- Source availability and LLM output quality depend on external services and their rate limits.
- The project currently runs as a command-line application; a user interface is not yet implemented.

## Development Status

**Baseline implementation**

The initial multi-agent pipeline, academic source integrations, LLM provider adapters, caching, report generation, and baseline comparison are implemented.

**Planned next:** Durable workflow state, per-stage checkpoints, automatic recovery, retries, and execution observability.