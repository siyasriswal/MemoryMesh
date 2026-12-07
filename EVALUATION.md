# MemoryMesh Studio evaluation

Synthetic scenarios with predefined expected outcomes, run through the local FastAPI endpoints in a temporary SQLite database. Each row is one expected behavior. Rows within each workspace share earlier evidence.

| Scenario | Expected | Observed | Result |
|---|---|---|---|
| First build-runner inventory | NEW | NEW | Pass |
| Handbook repeats the inventory | DUPLICATE | DUPLICATE | Pass |
| Copied handbook has one origin | 1 | 1 | Pass |
| Independent probe confirms the value | 2 | 2 | Pass |
| Refine the inventory excerpt | MODIFY | MODIFY | Pass |
| Different version on staging | COEXIST | COEXIST | Pass |
| Production query excludes staging | ['1.2.4'] | ['1.2.4'] | Pass |
| Record a future release plan | PLANNED | PLANNED | Pass |
| Plan alone leaves installed version unchanged | ['1.2.4'] | ['1.2.4'] | Pass |
| Block confirmation with a different version | 422 | 422 | Pass |
| Completed 1.2.4 to 1.24 migration | REPLACE | REPLACE | Pass |
| Historical lookup before upgrade | ['1.2.4'] | ['1.2.4'] | Pass |
| Effective-day lookup returns upgraded version | ['1.24'] | ['1.24'] | Pass |
| Late February inventory applies in February | ['1.0'] | ['1.0'] | Pass |
| Weak rumor against direct inventory | REJECT | REJECT | Pass |
| Direct reports disagree in production | DISPUTED | DISPUTED | Pass |
| Review reaches the CI result and release approval | True | True | Pass |
| Context correction leaves production on its original value | ['1.2.4'] | ['1.2.4'] | Pass |
| Corrected scanner report is retrievable in staging | ['2.0'] | ['2.0'] | Pass |
| Corrected report and its mirror give no production bonus | 0 | 0.0 | Pass |

**20/20 checks passed.**

Reproduce from the project folder with `python evaluate.py`. Install `requirements-studio.txt` and `httpx` first. The scenarios cover the rules engine and Studio API.
