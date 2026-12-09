# Eval Archive MCP

A standalone, read-only MCP server for inspecting evaluation artifacts from another client. Point it at a folder of aggregate metric reports, then ask what changed between a baseline and a candidate. It uses the official [MCP Python SDK](https://py.sdk.modelcontextprotocol.io/) over **stdio**. No API key, model, HTTP service, or separate infrastructure is needed to run it.

## Quick start

Python 3.11+:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install .
python probe.py
python -m unittest discover -s tests -v
```

On Windows PowerShell, activate with `.\.venv\Scripts\Activate.ps1`. The probe starts the actual server as a subprocess, performs MCP discovery, reads an MCP resource, and invokes a structured tool call. In the synthetic example it finds two regressions: multi-hop exact match falls from 1.0 to 0.5 and false accepts rise from 0 to 0.25. It withholds a direct-answer delta because the denominator changed from 8 to 7, and lists the baseline-missing metric separately.

### Connect a host

Register a local stdio server with this launch command and arguments (shown in common `mcpServers` form; the host's config location varies):

```json
{
  "mcpServers": {
    "eval-archive": {
      "command": "/absolute/path/to/.venv/bin/eval-archive-mcp",
      "args": ["--archive", "/absolute/path/to/eval-archive-mcp/fixtures"]
    }
  }
}
```

Use the absolute `.venv\Scripts\eval-archive-mcp.exe` path on Windows and escape backslashes in JSON. Use a real local stdio-capable host; this project is not a public HTTP connector. Running the server directly waits for MCP protocol messages on stdin, not chat text. `python probe.py --mode legacy` also tests the legacy negotiation path.

## MCP surfaces

| Kind | Name | Purpose |
|---|---|---|
| Tool | `list_runs(limit=8, after?, dataset?)` | Page through known run IDs and resource URIs. |
| Tool | `get_run(run_id)` | Get metric values, effective sample counts, and known directions. |
| Tool | `compare_runs(baseline_id, candidate_id)` | Return typed deltas and classify regressions, improvements, and noncomparable rows. |
| Resource | `eval://archive/catalog` | Read a stable logical catalog without local paths. |
| Resource template | `eval://run/{run_id}/summary` | Read the aggregate detail of one run as JSON. |
| Prompt | `triage_regression(baseline_id, candidate_id)` | Optional user-selected review checklist; never runs a tool, modifies a result, or calls a model itself. |

Tools and resources overlap deliberately only at `get_run`: use a resource to attach stable context or a tool when a model must choose a run. Comparison belongs in a tool so arithmetic and compatibility rules are deterministic instead of inferred by a model. Each tool publishes SDK-generated input/output schemas and read-only annotations; those annotations are not the enforcement mechanism.

## Point it at your own artifacts

Copy only approved **aggregate** `metrics.json` outputs from [Eval Actions Kit](https://github.com/epiharmaai/eval-actions-kit) or an equivalent evaluator. Give each a distinct JSON basename in one local directory. Add an `index.json` using [the example](fixtures/index.json):

```json
{
  "schema_version": 1,
  "runs": {"main-42": "main-42.json", "pr-43": "pr-43.json"},
  "directions": {"quality.exact": "higher", "safety.false_accept": "lower"}
}
```

Each metric file uses `{"schema_version":1,"dataset":"fixed-suite-v1","metrics":{"quality.exact":{"value":0.92,"n":120}}}`. Use a dataset identifier that versions the actual cases, metric definitions, and any necessary evaluation settings. Matching names and counts are not proof that the same cases were evaluated. No comparison across different dataset IDs; on an individual metric, a different count or missing side yields no delta. Missing directions are explicitly unclassified. Scores are directional diagnostics, not significance tests or release verdicts. For release gates, use a frozen baseline and your CI thresholds.

The owner chooses the directory at startup. The server loads at most 32 named files, reads at most 256 KiB per file, validates at most 100 metrics per run, and serves the frozen aggregates from memory until restart. Client calls accept identifiers only: there is no shell, arbitrary file tool, live directory discovery, write path, or outbound network tool. Duplicate JSON keys, nonfinite values, invalid counts, symlinks and path traversal in manifest entries are rejected. The archive directory is trusted local configuration, **not an OS sandbox**: don't point the process at raw prompts, personal data or a folder writable by untrusted users. One process sees one archive; there is no multi-tenant authentication.

CI exercises both current and legacy SDK client modes over a real stdio subprocess. Host-specific UI behavior is not covered.
