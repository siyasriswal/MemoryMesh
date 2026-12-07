# MemoryMesh · Decision studio

A local hackathon app for investigating changes to AI memory. Preview incoming evidence, compare decisions, trace dependencies and resolve disputes. Each workspace has a persistent, append-only SQLite journal. Python 3.11 or later.

## Run the complete studio on Windows

Extract the archive. Open PowerShell in the folder containing studio.py.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-studio.txt
.\.venv\Scripts\python.exe -m uvicorn studio:app --port 8000
```

Open http://localhost:8000 in your browser. The five screens and seven add-ons run in one process. The first visit creates an isolated scenario containing a production runtime, its CI result, and a downstream release approval. The top of the form selects what to simulate. Only **Save decision** commits that claim. **New scenario** creates a fresh copy and retains previous workspaces in the selector.

## Judge walkthrough

1. **Conflict simulator.** Use the default completed migration. Preview Python 3.12 in production. Inspect REPLACE, the prior and incoming excerpts, the score breakdown and both affected decisions. Switch to the staging preset and preview COEXIST. Switch back and save the production migration.
2. **Reality & belief.** Select Server A / python_version / production. Set valid date to Nov 22, 2026 and knowledge cutoff to Nov 22, 2026. If the migration was received after that cutoff, the two panels return 3.12 and 3.10. Each saved claim uses the server clock. Seed records have fixed, clearly reproducible scenario dates. To inspect impact, select the deployment or compatibility property.
3. **Evidence graph.** Select the deployment approval and follow DEPENDS ON to the CI report, then to the original runtime. Focus the migration to inspect SUPERSEDES and its source.
4. **Dispute review.** Start a fresh scenario. Preview and save Conflicting inventory. Inspect the evidence in Review, choose Correct context, enter staging, and explain the correction. Inspect both contexts in Reality & belief. Accept and reject are also available.
5. **Evidence trail.** On a fresh scenario choose Independent confirmation, set the source to Wiki, and select the original inventory under Copied from. Preview DUPLICATE and one origin. Save. Now use a new source name, clear Copied from, and preview again. Independent corroboration increases confidence. The graph links the copy to its source record.
6. **Planned changes.** Save Scheduled migration in a fresh scenario. The timeline shows the plan separately from 3.10. Use Completed migration and select the saved plan under Confirms plan. Save, then inspect the updated answer.
7. **Challenge room.** Predict what the actual engine will do in the selected workspace, then reveal the verdict. Use New scenario to replay the original challenges.

Other cases: Unverified report demonstrates REJECT against the seeded direct inventory. Refined observation demonstrates MODIFY. Use New empty workspace for NEW. A property can accept multiple concurrent values. An optional end date is exclusive. Confidence is an explainable heuristic driven by evidence quality, prior review outcomes for the source, and distinct origins. Source independence is supplied by the operator.

## Screens and data

- **Simulator** uses the same evaluation function for preview and save. A journal revision check catches another write between those actions.
- **Reality & belief** filters by subject, property, context, valid date and date of knowledge, and displays the decision journal. Source excerpts and scores stay attached to the decisions.
- **Graph** renders labeled edges from the stored journal. Click a related claim to inspect its neighborhood. Graph traversal also drives recursive impact detection.
- **Review** appends a resolution or context correction and retains the original claim. Future scoring uses resolved outcomes for that source.
- **Challenge** evaluates predictions against the current workspace without saving them.

Workspace data lives in studio.db. Set STUDIO_DB to choose a persistent file path. The browser remembers workspace IDs. Journal files in the sidebar provide JSON export and import. Import the JSON array from the original API's /timeline endpoint to explore existing records. The studio uses a separate journal so the original database can still be opened with the earlier UI. This is a local demo with no login. Use private access or add authentication before hosting real records.

## Existing Streamlit, LangGraph, Groq and external integrations

The original api.py and ui.py entry points are included. Install requirements.txt, start uvicorn api:app --port 8000 and run streamlit run ui.py in another terminal. The full API serves the studio at its root. The Streamlit UI includes an Open interactive decision studio button. Set STUDIO_PUBLIC_URL if its browser-facing address differs from API_URL.

To extract a claim from a text file in the studio, install requirements.txt and set GROQ_API_KEY on the server. GROQ_MODEL overrides the model. Check the extracted fields before preview. The original backend also retains its Groq question endpoint. External extraction requires network access and a supported model for the account.

The original API supports SQLAlchemy DATABASE_URL (SQLite or MySQL). Its optional Qdrant and Neo4j projections use requirements-indexes.txt and compose.yaml. The studio's core features use its local journal, including graph and context lookup. The external projections belong to the original /timeline dataset.

## Run the checks

```powershell
.\.venv\Scripts\python.exe -m pip install httpx
.\.venv\Scripts\python.exe -m unittest -v test_engine test_studio
.\.venv\Scripts\python.exe evaluate.py
```

The tests and evaluation use temporary databases and FastAPI's in-process HTTP client. [EVALUATION.md](EVALUATION.md) lists expected and observed outcomes for 20 synthetic checks. The original build passed 16 of these checks. Run the same evaluation on this build to reproduce the updated results.

Version comparisons preserve component boundaries, so a completed upgrade from `3.1.2` to `3.12` replaces the runtime. A saved plan must match the completed version. In the simulator, expand **Score breakdown** to see the sources that count. A rejected report and its copies lose their corroboration for the reviewed period. Independent evidence and evidence from outside that period can still count.

Existing journals retain their recorded verdicts and scores. New previews and saves use the corrected rules. If an older build recorded a real migration as a duplicate, enter the documented migration again with its original effective date and save the new decision.
