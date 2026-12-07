# MemoryMesh

**Conflict-aware long-term memory for AI agents**

MemoryMesh records what an agent knows, when the information applies, where it came from, and which decisions rely on it. When new evidence arrives, a Python rules engine proposes a decision and shows the affected memories before the user saves it.

Built by **Siya Sriswal** for the SpectoV National Hackathon 2026 AI track · **SNH-AI-03**

[Run locally](#run-locally) · [Technology stack](#technology-stack) · [Architecture](#architecture) · [Demo walkthrough](#demo-walkthrough) · [API reference](#api-reference) · [Tests](#tests-and-evaluation)

## Problem and use case

An engineering assistant has a production inventory that says Server A runs Python 3.10. Later, a staging scan reports Python 3.12, a team message repeats that number, and a deployment log eventually confirms that production also upgraded. These records refer to different environments, dates, and sources. The old production value still matters for historical queries and for understanding which runtime the CI team originally tested.

MemoryMesh lets agent developers, CI teams, and release reviewers inspect those differences. It can preserve a historical value, keep staging and production separate, record an unresolved dispute, and trace an outdated runtime through its test results to a release approval.

## Run locally

Use Python 3.11 or later. Open a terminal in the project folder that contains `studio.py` and `requirements-studio.txt`.

### Windows PowerShell

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-studio.txt
.\.venv\Scripts\python.exe -m uvicorn studio:app --port 8000
```

### macOS and Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-studio.txt
.venv/bin/python -m uvicorn studio:app --port 8000
```

On your first visit, the Studio seeds a workspace with a runtime inventory, a CI result, and a deployment approval. Manual claim entry and the demo journals run locally with SQLite. [Open MemoryMesh Studio](http://127.0.0.1:8000)

## What the Studio does

| Screen | What you can do |
| --- | --- |
| **Conflict simulator** | Enter a claim or select a preset. Preview the verdict, score breakdown, supporting and competing evidence, and downstream impact. Save the decision to the workspace journal. |
| **Reality & belief** | Query a specific entity, property, context, and date. Compare the result using all saved evidence with the result using evidence recorded by a chosen cutoff. |
| **Evidence graph** | Follow source, copy, confirmation, contradiction, supersession, and dependency links. Inspect the original excerpt behind a claim. |
| **Dispute review** | Compare the evidence behind an unresolved conflict, then accept the incoming claim, keep the earlier evidence, or move the claim to the correct context. |
| **Challenge room** | Predict a scenario’s outcome and check it against a live engine preview. |
| **Approval check** | Check whether a recorded release approval still has the policy, runtime, tests, and sign-off required for a chosen date. |

**New scenario** creates a fresh seeded workspace. **New empty workspace** lets you test your own entities and properties. **Journal files** exports or imports a JSON journal. Each import opens its own workspace.

## Technology stack

| Component | Technology | Role |
| --- | --- | --- |
| Decision engine | Python | Matches claims by context and time, evaluates evidence, selects a verdict, and traverses dependencies. |
| Web API | FastAPI and Uvicorn | Serve the Studio and expose preview, save, retrieval, dispute, and approval endpoints. |
| Input validation | Pydantic v2 | Validates structured claims, dates, relationship fields, and extracted drafts. |
| Studio storage | SQLite via `sqlite3` | Persists workspace journals locally and serializes writes. |
| Studio frontend | HTML, CSS, JavaScript, and SVG | Calls the API, compares timelines, renders the evidence graph, and manages workspace selection. |
| Document extraction | Groq via `langchain-groq` | Optionally turns plain text into an editable claim with a supporting excerpt. |
| Original API and UI | FastAPI, Streamlit, LangGraph, SQLAlchemy, and PyMySQL | Provide a second entry point with a Streamlit client, a LangGraph node that invokes the same rules engine, and SQLite or MySQL storage. |
| External indexes | Qdrant, Sentence Transformers, and Neo4j | Optionally project the original API’s history into a semantic search index and a graph database. |
| Local services | Docker Compose | Supplies MySQL, Qdrant, and Neo4j containers for the original API integrations. |

## Architecture

```mermaid
flowchart TD
    G["Optional Groq extraction"] --> F["Studio claim form"]
    F --> V["Validate structured claim"]
    J[("SQLite workspace journal")] --> R["Match, score and decide"]
    V --> R
    R --> P["Decision and impact preview"]
    P -->|"Save with journal revision"| J
    J --> T["Historical retrieval"]
    J --> E["Evidence graph"]
    J --> A["Dispute and approval views"]
```

### 1. Capture a structured claim

A claim identifies an `entity`, `property`, `context`, and `value`. It carries an effective date, optional end date, source, source excerpt, claim type, and evidence quality. The operator can link an original record with `copied_from`, a scheduled change with `confirms`, or prerequisite evidence with `depends_on`.

The Studio accepts manual input. With Groq configured, `POST /studio-extract` drafts the fields from plain text and checks that the extracted excerpt appears in the submitted text. The user can edit the draft before submitting it for preview.

### 2. Match the context and validity window

`engine.py` normalizes the entity, property, and context for matching. It compares values against applicable records in that workspace while keeping version components intact. For example, `3.1.2` and `3.12` are distinct.

The effective date is inclusive and the end date is exclusive. A claim with no end date is open-ended. For late evidence describing a period before a recorded migration, the engine can cap its validity at the next confirmed migration.

### 3. Track provenance and score the evidence

The journal preserves the source name, excerpt, original evidence origin, dates, and record links. A copy inherits the origin of the record it cites. Two copies of the same inventory therefore contribute one origin, while a genuinely independent probe can add corroboration. Review decisions can withdraw evidence for a validity period, and copies inherit those withdrawals.

The confidence score combines evidence quality, prior reviews of the source, and the count of eligible independent origins that support the same value in the relevant context and time window.

```text
evidence weight = 0.95 (direct), 0.65 (reported), or 0.25 (hearsay)
source trust    = (2 + verified reviews) / (3 + all reviews for the source)
origin bonus    = min(0.15, 0.075 × max(0, independent origins − 1))
confidence      = min(0.99, 0.55 × evidence weight + 0.45 × source trust + origin bonus)
```

A fully withdrawn citation receives zero confidence. The preview exposes the component scores and contributing sources so the operator can see how the heuristic arrived at its result.

### 4. Choose a verdict

| Verdict | When the engine uses it |
| --- | --- |
| `NEW` | The workspace has its first observation for that entity and property. |
| `DUPLICATE` | The same value already covers the proposed period. The additional evidence remains in the journal. |
| `MODIFY` | A same-value claim refines the details or changes the validity interval. The prior version remains in the journal. |
| `REPLACE` | A dated migration with confidence of at least 0.60 supersedes a competing active value. The previous value stays available for historical retrieval. |
| `COEXIST` | Claims can both apply because they belong to different contexts or periods, or because the property allows multiple values. |
| `DISPUTED` | Competing values overlap in the same single-value context and the engine cannot resolve them under its rules. The dispute goes to human review after saving. |
| `REJECT` | A citation was withdrawn, or a weak report conflicts with stronger established evidence. For the latter rule, the incoming score is below 0.50 and a rival scores at least 0.78. |
| `PLANNED` | The record describes a scheduled change. A matching completion can confirm the plan, and the plan is shown alongside the installed value. |

The rules engine returns the verdict, reason, score, prior records, and dependencies that may need a review. The claim type describes the evidence. The engine chooses the verdict.

### 5. Save an auditable event

**Preview decision** evaluates the claim against the current journal and returns its revision, which is the number of journal entries in the workspace. **Save decision** sends that revision back. The backend reloads the journal and reruns the decision inside a SQLite write transaction. If another write changed the revision, the save returns HTTP `409` and the user can preview again.

A saved event has an ID, a UTC receipt timestamp, and the links behind its decision. A dispute resolution appends a `REVIEW` event with the reviewer’s reason. A context correction also appends a claim in the corrected context. The original evidence stays available for inspection and point-in-time queries.

### 6. Retrieve what applied and what was known

MemoryMesh uses two time axes.

| Time axis | Question it answers |
| --- | --- |
| **Validity** (`effective` and `until`) | Which facts applied on the requested day? |
| **Knowledge** (`recorded`) | Which evidence had the system received by the cutoff day? |

The API first filters events by the knowledge cutoff. It then applies the validity window, context, and supersession links. It returns the applicable values, evidence records, unconfirmed plans, and a `needs_reassessment` flag.

Suppose the inventory showed Python 3.10 on December 1. A migration took effect on December 4, and its evidence was saved on December 7.

| Valid on | Evidence known by | Answer for production |
| --- | --- | --- |
| Dec 3 | Dec 7 | Python 3.10 |
| Dec 5 | Dec 5 | Python 3.10 |
| Dec 5 | Dec 7 | Python 3.12 |

### Dependency impact and release approvals

A CI result can depend on a runtime record, and a release approval can depend on the CI result. When a new claim supersedes or disputes the runtime, the engine traverses dependency links to find downstream records that may need reassessment. The Evidence graph shows the relationships and their source excerpts.

For a release approval linked to a CI result and an allowed version range, **Approval check** evaluates four conditions.

1. The selected approval is active and uncontested.
2. The installed runtime falls within the cited policy’s inclusive version range.
3. A current passing CI result references the installed runtime.
4. The approval cites that current CI result.

The API returns `Supported` when every check passes, or `Needs review` with evidence for each failed check. For approvals with only general dependency links, it uses the journal’s dependency reassessment flag.

## Demo walkthrough

1. In **Conflict simulator**, open a **New scenario** and preview **Completed migration**. The default production upgrade from Python 3.10 to 3.12 produces `REPLACE`. Inspect the CI result and deployment approval in **Impact preview**.
2. Preview **Staging runtime** in the seeded scenario. The staging value produces `COEXIST` because it belongs to a different context.
3. Start a fresh scenario, choose **Conflicting inventory**, and preview. Save the `DISPUTED` verdict, then open **Dispute review** to compare both reports. You can also import a journal with a saved dispute. [Open dispute demo JSON](demo/MemoryMesh-Open-Dispute-Demo.json)
4. Import the December journal under **Journal files** and open **Approval check**. Reproduce the following release workflow. [December demo JSON](demo/MemoryMesh-December-Demo-Journal.json)

| Valid on | Approval to select | Expected result |
| --- | --- | --- |
| 2026-12-03 | Initial release board | **Supported** on Python 3.10 |
| 2026-12-04 | Initial release board | **Needs review** after the Python 3.12 upgrade |
| 2026-12-05 | Initial release board | **Needs review** after the CI rerun, pending fresh sign-off |
| 2026-12-06 | Renewed release board | **Supported** with the new CI result and approval |

## API reference

Start the Studio and use FastAPI’s interactive documentation to try the endpoints. [Studio API docs](http://127.0.0.1:8000/docs)

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/studio?demo=true` | Create a seeded workspace. Use `demo=false` for an empty workspace. |
| GET | `/studio/{w}` | Read the events in workspace `w` in journal order. |
| POST | `/studio/{w}/preview` | Evaluate a claim and return a verdict, impact, and journal revision. |
| POST | `/studio/{w}/save` | Evaluate and append a claim. Send the revision returned by preview to guard against intervening writes. |
| GET | `/studio/{w}/answer` | Retrieve by `entity`, `property`, `context`, `day`, and optional `known` cutoff. |
| POST | `/studio/{w}/review` | Record a dispute resolution with the event ID, outcome, and reason. A corrected context creates a linked claim. |
| GET | `/studio/{w}/approval/{event}` | Check the selected approval on the requested `day`. |
| POST | `/studio-extract` | Use optional Groq extraction to draft one claim from text. |
| POST | `/studio-import` | Import an `events` array into a new workspace. |

Use the following body with the preview endpoint in an empty workspace or a seeded scenario.

```json
{
  "entity": "Server A",
  "property": "python_version",
  "context": "production",
  "value": "3.12",
  "effective": "2026-12-04",
  "kind": "migration",
  "quality": "direct",
  "source": "Deployment log",
  "excerpt": "The production migration completed and Server A now runs Python 3.12."
}
```

Preview returns `NEW` in an empty workspace and `REPLACE` when a seeded workspace still has the competing Python 3.10 value. To persist it, send the same body to the save endpoint with the preview’s `revision`.

## Optional integrations

- **Groq extraction**. Install `requirements.txt` and set `GROQ_API_KEY` in the server’s environment before starting the Studio. `GROQ_MODEL` selects the model, with `llama-3.3-70b-versatile` as the default in this version. Extraction sends the supplied text to Groq.
- **Original API and Streamlit UI**. Install `requirements.txt`. Start `python -m uvicorn api:app --port 8000` and run `python -m streamlit run ui.py` in a second terminal using the same environment. `DATABASE_URL` configures the original API’s SQLAlchemy store. Its default is `sqlite:///memorymesh.db`. `api:app` also serves the Studio at the root, backed by its separate workspace journal.
- **External indexes**. `requirements-indexes.txt` and `compose.yaml` support the original API’s `POST /sync`. It builds Qdrant vectors from excerpts using `sentence-transformers/all-MiniLM-L6-v2` and writes source and relationship links to Neo4j. `GET /similar` queries that vector index. Studio verdicts and historical answers use their workspace journal.

## Tests and evaluation

From the project folder, run these using the same virtual-environment Python as the Studio. On Windows, substitute `.\.venv\Scripts\python.exe` for `python` if the environment is inactive.

```bash
python -m pip install httpx
python -m unittest -v test_engine test_studio
python evaluate.py
python benchmark_approval.py
```

| Check | Observed result |
| --- | --- |
| Engine and Studio integration tests | **14 passed** |
| Labeled conflict and retrieval scenarios | **20 of 20 passed** |
| Release approval benchmark | **12 synthetic cases** with zero missed stale approvals and zero unnecessary reviews for Approval check. The original dependency-only rule missed zero stale approvals and flagged two unnecessary reviews. |

The evaluation uses synthetic records and temporary databases. It covers context isolation, late evidence, version boundaries, copied sources, review corrections, and downstream impact. [Evaluation results](EVALUATION.md)

## Source map

| File | Responsibility |
| --- | --- |
| [studio.py](studio.py) | Studio API, Pydantic models, preview and save, journal storage, and import. |
| [engine.py](engine.py) | Claim matching, confidence, conflict rules, temporal retrieval, and dependency traversal. |
| [approval.py](approval.py) | Read-only release approval checks with supporting evidence. |
| [static/](static/) | Browser frontend, styles, evidence graph rendering, and the built-in R42 demo. |
| [demo/](demo/) | Importable December journal and open dispute example. |
| [api.py](api.py), [ui.py](ui.py), [indexes.py](indexes.py) | Original API, Streamlit client, and optional external index integrations. |
| [evaluate.py](evaluate.py), [benchmark_approval.py](benchmark_approval.py) | Reproducible evaluation and approval benchmark. |

The Studio is a local prototype. It stores its journal in `studio.db` by default. Set `STUDIO_DB` to use a different path. Each workspace is loaded into memory for evaluation. Workspace access is based on IDs, so hosting real records requires authentication and access controls.
