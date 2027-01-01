<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset=".github/assets/banner-light.svg">
    <img alt="Doze: teach a recurring chore once with local Gemma, then reuse a tested mapping without inference" src=".github/assets/banner-light.svg" width="100%">
  </picture>
</p>

<p align="center">
  <a href="#quick-start">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset=".github/assets/btn-1-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset=".github/assets/btn-1-light.svg">
      <img alt="Quick Start" src=".github/assets/btn-1-light.svg" height="34">
    </picture>
  </a>
  &nbsp;
  <a href="#pipeline">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset=".github/assets/btn-2-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset=".github/assets/btn-2-light.svg">
      <img alt="Pipeline" src=".github/assets/btn-2-light.svg" height="34">
    </picture>
  </a>
  &nbsp;
  <a href="#cli-and-verify">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset=".github/assets/btn-3-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset=".github/assets/btn-3-light.svg">
      <img alt="CLI and Verify" src=".github/assets/btn-3-light.svg" height="34">
    </picture>
  </a>
</p>

<p align="center">
  <a href="https://github.com/Booyaka101/doze/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/Booyaka101/doze/ci.yml?branch=feat%2Ffriday-close&style=flat-square&label=CI&labelColor=181816&color=1f6f4a"></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-5c5a54?style=flat-square&labelColor=181816">
  <img alt="Zero dependencies" src="https://img.shields.io/badge/deps-zero%20stdlib-1f6f4a?style=flat-square&labelColor=181816">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-c24d2c?style=flat-square&labelColor=181816"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick Start</a>&nbsp;&middot;&nbsp;<a href="#pipeline">Pipeline</a>&nbsp;&middot;&nbsp;<a href="#telemetry">Telemetry</a>&nbsp;&middot;&nbsp;<a href="#cli-and-verify">CLI &amp; Verify</a>&nbsp;&middot;&nbsp;<a href="#file-chore-studio">File Chore Studio</a>&nbsp;&middot;&nbsp;<a href="#reference">Reference</a>
</p>

**Teach the meaning once. Let the rules do the recurring work.** Doze pairs payment exports with bank exports using a local model only to propose a column mapping from **headers plus an explicitly approved column explanation**. CSV rows are not sent automatically. Humans review the mapping, deterministic Python matches exact settlement references and checks gross minus fees with `Decimal`, and a hash-bound evidence ZIP is created only after explicit review. No model calculates money. No bank connection, account access, or payments.

<table>
  <tr>
    <td width="50%" align="center">
      <img src="evidence/12-close-exceptions.png" alt="Friday Close exception investigation" width="100%"><br>
      <sub>Friday Close exception investigation (1-cent mismatch, duplicate, orphan)</sub>
    </td>
    <td width="50%" align="center">
      <img src="evidence/16-close-witnesses-year.png" alt="Eight independent witnesses and a synthetic year" width="100%"><br>
      <sub>Eight independent witnesses and 52 synthetic Fridays</sub>
    </td>
  </tr>
</table>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/demo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset=".github/assets/demo-light.svg">
    <img alt="Doze offline CLI terminal replay" src=".github/assets/demo-light.svg" width="100%">
  </picture>
</p>

<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/divider-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset=".github/assets/divider-light.svg">
    <img alt="" src=".github/assets/divider-light.svg" width="100%">
  </picture>
</p>

## Quick Start

Python **3.11+** is sufficient for the application and recorded-result demo. No Python or JavaScript packages, account credentials, or model downloads are needed. From the repository directory:

```sh
python -m doze.server
```

Open **http://127.0.0.1:8741** for **The Friday Close**, or `/files` for the original **file chore studio**. Choose **Replay the verified Gemma lesson / recorded result** to explore without Ollama. The badge says **RECORDED GEMMA RESULT** and distinguishes the original 4.85-second teaching call from the zero-inference replay. Human mapping and report review still apply. Optional fresh teaching requires separately installed Ollama and an already-installed local model.

The development machine also has an existing demo at `http://127.0.0.1:8743` (and `http://127.0.0.1:8742` for the revised file-studio demo). Those are not public demo URLs or the default fresh-install port; previously started processes retain their earlier routing.

### Try the close without inference

1. Start with **A messy week**, then choose the explicitly labelled hand-written mapping (or **Replay the verified Gemma lesson / recorded result**). The hand-written sample is not an AI result.
2. Review the roles, approve the mapping, and choose **Close this week**.
3. Inspect the one-cent mismatch, duplicate transfer, and orphan transfer. Unresolved exceptions block a clean packet. Source-record buttons show the original values behind each settlement.
4. Put AI to sleep. Select **Next week**, review, and reuse the mapping.
5. Review the clean report and download the handoff: reconciliation CSV, audit JSON, portable mapping, source hashes, and a read-me. Original CSV contents are not included or modified. Changing the inputs invalidates report approval.

<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/divider-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset=".github/assets/divider-light.svg">
    <img alt="" src=".github/assets/divider-light.svg" width="100%">
  </picture>
</p>

## Pipeline

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/pipeline-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset=".github/assets/pipeline-light.svg">
    <img alt="Doze architecture pipeline: Teach, Verify, Sleep, Reconcile, Hand Off" src=".github/assets/pipeline-light.svg" width="100%">
  </picture>
</p>

Schema validation alone is not enough: a mapping can be valid JSON and still swap `gross` and `fee`, or silently miss a column rename. Doze runs eight fixed, human-authored witness checks before a workflow bundle can execute, and refuses schema drift with no partial reconciliation:

```diff
# Witness suite comparison (studio-witnesses-v1, 0 model calls)
+ Verified Gemma mapping:   8 / 8 witnesses passed  -> execution allowed
- Swapped gross and fee:    1 / 8 witnesses passed  -> blocked before close
- Missing column rename:    Schema drift in payments:
-   missing ['Customer paid']; new ['Customer paid (new format)'].
-   Re-teach or explicitly review a new mapping. No partial reconciliation.
```

On import and before execution, Doze reruns the installed suite. Changing the mapping, rewriting a bundled expected answer, or forging the exported pass badge cannot make a failing **workflow bundle** run. The report binds the suite identity as well as the mapping and inputs, and the ZIP also carries `workflow.json` when used. Plain mappings remain a separate, explicitly reviewed path without fixture certification; deliberately exporting a plain mapping removes the fixture gate, so this is a correctness aid rather than an authorization or cryptographic-signature system.

<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/divider-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset=".github/assets/divider-light.svg">
    <img alt="" src=".github/assets/divider-light.svg" width="100%">
  </picture>
</p>

## Telemetry

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/metrics-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset=".github/assets/metrics-light.svg">
    <img alt="Doze measured synthetic telemetry" src=".github/assets/metrics-light.svg" width="100%">
  </picture>
</p>

Across 52 generated Fridays with AI asleep, Doze reconciles **1,248 synthetic payments** with **41 clean weeks, 11 held weeks, 19 explicit exceptions, and zero model calls** (`evidence/close-synthetic-year.json`, `evidence/close-synthetic-year-gemma.json`). This is repeatability evidence on synthetic data, not customer history, a scheduler, or measured human time saved.

<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/divider-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset=".github/assets/divider-light.svg">
    <img alt="" src=".github/assets/divider-light.svg" width="100%">
  </picture>
</p>

## CLI and Verify

Save a mapping or tested workflow, then run it with no browser, no server, and no Ollama on exports you explicitly select:

```sh
python -m doze.close_cli --profile workflow.json --payments payments.csv --bank bank.csv --mapping-approved
```

Exit code is `0` for a clean close and `2` for exceptions or rejected input. To produce a handoff packet, rerun with the **exact reviewed hash**:

```sh
python -m doze.close_cli --profile workflow.json --payments payments.csv --bank bank.csv --mapping-approved --packet handoff.zip --approved-sha256 THE_REVIEWED_HASH
```

The destination must be a **new file**. Existing packets and source files are never overwritten. Changed input, failed witnesses, or unresolved exceptions block the packet. Explicit mapping and report review are still required.

Additional offline CLI modes (all zero model calls, no network):

```sh
python -m doze.close_cli --profile workflow.json --payments payments.csv --bank bank.csv --mapping-approved --subset-payouts
python -m doze.close_cli --profile profile.json --probe-roles
python -m doze.close_cli --profile workflow.json --year-chain-zip year.zip
python -m doze.close_cli --verify-chain year-chain.json
```

`--year-chain-zip` also accepts `--weeks`, `--scheme` (`hash-chain-only`, `hmac-sha256-v1`, or `ed25519-dsse-v1`), `--hmac-key-env`, `--signing-key-file`, and `--key-id`. `--verify-chain` accepts `--public-key-file`, `--hmac-key-env`, `--require-scheme`, and `--expected-key-id`. Secret keys are never passed on argv. Plain profiles stay capped at 64 KB; workflow bundles and chain JSON packets allow up to 256 KB. The Friday Close web UI exposes the same opt-in subset-sum check, custom-schema role probes, and `hash-chain-only` year-chain ZIP export and verification (with AI asleep for year-chain generation).

```sh
python -m unittest discover -s tests -v
node --check doze/static/app.js
node --check doze/static/close.js
python tools/prove_close.py --recorded-gemma
python tools/prove.py --compiled evidence/local-gemma-compile.json
```

`python tools/prove_close.py` reproduces the 12-check offline proof with the saved hand-written workflow in fresh Python CLI subprocesses with socket creation blocked under `.doze`. Add `--recorded-gemma` to prove the saved live-model workflow (`evidence/close-offline-proof-gemma.json`). Latest full suite run: **138 tests run, 137 passed, 1 skipped** (the skipped symlink test needs OS permission to create symlinks on Windows). CI is configured in `.github/workflows/ci.yml` for Windows and Linux on Python 3.11 and 3.12.

<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/divider-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset=".github/assets/divider-light.svg">
    <img alt="" src=".github/assets/divider-light.svg" width="100%">
  </picture>
</p>

## File Chore Studio

The original workspace at `/files` turns a plain-English file-sorting chore into a small, inspectable JSON recipe using an installed local open-weight model through Ollama. **Your labelled examples become an executable teaching contract. If it fails them, the engine refuses to run, even through a direct API request.** No inference loop, generated shell commands, cloud API, account, telemetry, background watcher, or scheduler.

<table>
  <tr>
    <td width="50%" align="center">
      <img src="evidence/09-repaired-contract.png" alt="Doze teaching contract after a real local repair" width="100%"><br>
      <sub>Teaching contract after one local Gemma repair (9/9 passing)</sub>
    </td>
    <td width="50%" align="center">
      <img src="evidence/10-thirty-mornings.png" alt="Thirty synthetic mornings without inference" width="100%"><br>
      <sub>30 synthetic mornings: 150 moves, 210 held, 0 model calls</sub>
    </td>
  </tr>
</table>

<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/divider-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset=".github/assets/divider-light.svg">
    <img alt="" src=".github/assets/divider-light.svg" width="100%">
  </picture>
</p>

## Reference

<details><summary><strong>Friday Close verification scope, limits, and manual fallback</strong></summary>

- Browser checks passed with the **hand-written mapping**: three messy-week exceptions, a blocking one-cent discrepancy, four exact next-week settlements, approved ZIP response, server-side inference rejection, schema drift rejection, and no horizontal overflow at 390px. See `evidence/close-smoke.json`.
- After two earlier refusals, grounding the successful JSON schema in the prompt (following Ollama's structured-output recommendation) and restricting roles to actual header enums produced **two successful live Gemma mappings** on different synthetic vocabularies. Explicitly unknown column meanings still refused. All three bounded cases passed with no retries. See `evidence/close-grounded-teaching.json`. Earlier refusals remain preserved.
- The actual studio Gemma output also passed all eight witnesses (`studio-witnesses-v1`: clean close, one-cent discrepancy, duplicate and orphan transfers, schema drift, duplicate sale IDs, mixed currencies, missing transfer, and negative-gross refund), workflow import/revalidation, the browser handoff, and twelve cold CLI checks with sockets blocked. See `evidence/close-workflow-smoke-gemma.json` and `evidence/close-offline-proof-gemma.json`. This is limited synthetic evidence, not proof of universal mapping reliability.
- **When the model cannot teach it:** explain column meanings without pasting transactions. Changing the explanation requires renewed consent. A refusal stays visible and does not trigger a retry. **Map my columns myself / no inference** starts with blank roles, not guessed defaults; duplicate role assignments block UI and server validation.
- **Scope and limits:** no fuzzy matching, date-window logic, split transfers, FX conversion, multi-processor settlement composition, or accounting integration. Unsupported records require human investigation. Refund gross can be negative; negative fees require review. Supported two-decimal currencies: USD, EUR, GBP, CAD, AUD, NZD, and CHF. UTF-8 comma-delimited CSV only, 350 KB and 2,000 rows per input.
- Exact agreement cannot detect transactions omitted from **both** exports. Review source completeness. Totals exclude quarantined rows and are marked incomplete when those exist. This is a prototype, not accounting or tax advice.
- Profiles bind exact header sets and role mappings. Header reordering is allowed; missing or additional headers stop reconciliation. CSV formula-like IDs are neutralized in exported spreadsheet cells. All source values render as text.
- Current workflow evidence: `close-workflow-smoke.json`, `close-manual-smoke.json`, `close-synthetic-year.json`, `close-tested-workflow.json`, and screenshots 16-19. Those original files use synthetic data and a clearly labelled hand-written mapping. New `*-gemma.json` evidence separately follows the actual live-model output without overwriting the manual baseline.

</details>

<details><summary><strong>Recent additions (2026-12-20 and 2027-01-01, see CHANGELOG.md)</strong></summary>

- All three capabilities below are now wired into `doze/server.py` (`/api/close/reconcile` `subset_payouts`, `/api/close/role-probes`, `/api/close/year-chain`, `/api/close/year-chain-zip`, `/api/close/verify-chain`), `doze/close_cli.py`, and the Friday Close UI (`doze/static/close.html`, `close.js`, `close.css`), alongside fixes for `replay_year` payment counting, `export_chained_year_zip` `expected_key_id` forwarding, redundant settlement keys in `close.py`, boolean `weeks` / `expected_key_id` anti-downgrade guards, and lazy `compiler` import in `close_inference.py`.

- Bounded exact `Decimal` subset-sum reconciliation (`subset_sum_exact`, `reconcile_subset_payouts`) in `doze/close.py` for N-to-1 consolidated payouts and partial-refund/excluded-row explanations, rejecting floats, isolating currencies, demoting overlapping unique claims, and distinguishing `unique`, `ambiguous`, `no_match`, and `bounded_out`.
- Schema-agnostic counterexample witness synthesis (`synthesize_counterexample_witness`, `synthesize_role_probe_witnesses`) in `doze/close_inference.py` generating minimal verified CSV pairs that reconcile cleanly under one mapping and diverge under swapped or disagreeing mappings.
- Opt-in tamper-evident hash-chained and signed 52-week close packets (`build_chained_year_packet`, `verify_chained_year_packet`, `export_chained_year_zip`, `dsse_pae`, `ed25519_key_id`, `generate_ed25519_keypair`) in `doze/close_workflow.py`, supporting explicit `ed25519-dsse-v1` (when optional `cryptography` is installed), pure-stdlib `hmac-sha256-v1`, and `hash-chain-only` with fail-closed anti-downgrade and algorithm-confusion verification.

</details>

<details><summary><strong>File Chore Studio: walkthrough, teaching contracts, and why AI</strong></summary>

1. Open **Replay that real mistake** to reconstruct the screenshot rule from our recorded first Gemma response (labelled, not passed off as new AI). It passes 8/9 examples and fails `screenshot-plan.txt`; the **server refuses execution** even if a caller submits `approved: true` directly.
2. Click **Repair from my corrections** for one bounded local call with explicit examples, the previous recipe, and deterministic failure feedback. No automatic retries. In our live check, Gemma restored the extension condition and passed 9/9.
3. **Put AI to sleep** to block subsequent inference requests on the server (this does not stop or unload shared Ollama models or alter other applications).
4. **Run 30 mornings without AI** journals 150 moves across 360 synthetic files, leaves 210 intentionally in place, verifies every expected file's bytes, and checks the last batch's undo in an isolated temporary workspace.
5. Export **recipe + tests**. On import, Doze recomputes the contract locally; an imported "passed" badge is never trusted.

**The 90-second demo (with local Ollama):**

1. Click **Try the Friday reset**, then **Teach Doze**. Read the rules and labelled examples sent with your instructions. The model proposes; it does not get filesystem access.
2. Click **Test & save contract**. `screenshot-plan.txt` must stay put even though its name starts with `screenshot`.
3. Click **Put AI to sleep**, then **Rehearse, don't run**. Inspect the exact five moves and held files.
4. Tick the approval checkbox, run, and open the durable receipt.
5. Add **tomorrow's batch**, rehearse and run with AI still asleep, then click **Undo these moves**.

Tested with `gemma4:12b-it-qat`. Doze does not install Ollama, pull weights, or fall back to a paid/cloud endpoint. Without Ollama, use the explicitly labelled **hand-written sample recipe**.

```text
Plain English -- local model --> constrained recipe
                                       |
                            inspect + near-miss tests
                                       |
                    model sleeps --> deterministic rehearsal
                                       |
                              approve exact hashes
                                       |
                           journalled moves + receipt
                                       |
                             conflict-checked undo
```

- Examples are entered **before** compilation in `filename -> Folder` notation (optional sizes: `filename | 2048 -> Folder`).
- Local evaluation is deterministic. Passing every example, including a positive for each destination and at least one `HOLD`, is required to execute a recipe.
- "Certified" in internal JSON means only **passed these finite examples with this runtime**, not formal verification or an independent safety certification.
- Bare/legacy recipes still import and rehearse, but cannot execute without a passing teaching contract. Older receipts remain available for checked undo.
- Saving rules or expectations creates a new immutable recipe ID and requires a new rehearsal. Receipts include exact contract results and SHA-256 fingerprints of both the recipe and its examples. Unsaved UI edits invalidate pending approval.
- Our first local compilation omitted the requested image-extension restriction and invented a size condition. Regression tests include that overbroad-rule failure.
- **Why AI?** It is an optional rule-authoring interface for someone who can show examples but does not want to write Boolean conditions or Python. If you already write these rules quickly, a hand-written recipe is a fine choice.

</details>

<details><summary><strong>Recipe semantics, safety, and recovery</strong></summary>

The supported operation is **move a top-level regular file into a relative subfolder while preserving its filename**. No deletion, content interpretation, renaming, recursive organization, external tools, notifications, or schedules.

```json
{
  "name": "Screenshots, not every image",
  "description": "Move image files beginning with screenshot into Screenshots.",
  "rules": [{
    "label": "Screenshots",
    "when": {
      "extensions": [".png", ".jpg", ".webp"],
      "name_starts_with": "screenshot"
    },
    "folder": "Screenshots"
  }]
}
```

- First matching rule wins. Unmatched files are held.
- Different condition fields are **AND**; entries within `extensions` or `name_contains` are **OR**. Matching is case-insensitive. Also supports integer `min_bytes` / `max_bytes`.
- All schema fields are allowlisted. No expressions, templates, `eval`, or shell.
- Dotfiles and an explicit list of executable/script/key/database suffixes are protected independently of model rules (`PROTECTED` in `doze/engine.py`).
- Folders and links are not recursively scanned. Windows reparse points are rejected, including junctions on Python 3.11.
- At most 1,000 top-level entries and 128 MiB per candidate file. `HOLD` is reserved as an example outcome and cannot be a destination folder.

**Safety and recovery:**

- Rehearsal records SHA-256 hashes. Execution rechecks **all** planned sources and destinations before the first move, then rechecks each move. A preview can be used only once. Newly added files are not silently included.
- Moves use exclusive hard-link creation followed by source unlink within the same workspace. Existing targets are never overwritten. Intent and progress are committed to SQLite; interrupted runs retain recovery receipts. There is no unsafe copy/delete fallback if hard links are unsupported.
- Undo preflights every affected file, refuses changed destinations or source path conflicts, and handles the crash boundary where both source and destination links exist. Empty destination folders are retained. The state directory is bound to its original workspace.
- The HTTP server binds only to `127.0.0.1`, validates `Host`, uses a per-process CSRF token for writes, checks `Origin`, and serves a restrictive CSP. No third-party UI assets, analytics, or CDN requests. Remote/cloud model entries are excluded. Ollama requests bypass HTTP proxies.
- **Limitations:** not a hostile-multi-user sandbox or backup system. Do not run multiple Doze instances on the same workspace. External processes can still race filesystem checks. Start with sample copies and keep backups. The loopback Ollama service must be trusted.

**Explicitly opt in to a real folder** (only after testing on copies):

```sh
python -m doze.server --workspace "D:/MyCopiedTestFolder" --state .doze-test
```

This disables synthetic file creation. Use a separate state directory for each workspace. Nothing runs until you approve a rehearsal. Quit with Ctrl+C.

</details>

<details><summary><strong>Browser smoke tests, measured observations, and evidence files</strong></summary>

Browser smoke testing uses the separately installed `cdp-chrome` skill's driver: set `DOZE_CDP_DRIVER` to its `file:///.../cdp.mjs` URL, start a fresh sample server and Chrome with CDP port 9222, then run `node tools/browser-smoke.mjs`. It operates only on this local app and intentionally creates demo recipes and receipts.

For the revised teaching-contract flow:

```sh
python -m doze.server --port 8742 --state .doze/next
node tools/teaching-smoke.mjs
```

This script makes **one real local repair call**, verifies failed-contract rejection through a direct API call, closes the inference gate, runs the 30-day replay, executes a certified sample run, and checks undo.

**Measured, not marketed:**

- Recorded studio Gemma mapping call: **4.85 seconds** (829 input / 85 output tokens); second vocabulary call: **1.24 seconds** (835 input / 92 output tokens).
- Verified warm local Gemma file-studio compile: **6 seconds**; earlier cold run: **49.22 seconds** (produced an overbroad rule). These are observations on one machine, not model benchmarks or latency guarantees.
- 30-morning synthetic replay: **150 moves, 210 held, 0 inference calls** (`evidence/thirty-mornings.json`).
- Walkthrough videos (not uploaded, explicitly labelled as edited stills or sampled captures): `evidence/doze-friday-close.mp4` (68.53s, 62 sampled frames, 7 recording assertions passed, 0 inference calls), `evidence/doze-teaching-walkthrough.mp4` (32s), and `evidence/doze-walkthrough.mp4` (35s).
- Other key evidence files: `evidence/teaching-smoke.json`, `evidence/teaching-live-repair.json`, `evidence/close-grounded-teaching.json`, `evidence/close-workflow-smoke-gemma.json`, `evidence/close-offline-proof-gemma.json`, and `evidence/close-offline-proof.json`.
- We have not measured human time saved, power consumption, or superiority over other organizers.

</details>

<details><summary><strong>Open innovation, licensing, and competition readiness</strong></summary>

Local open-weight inference makes the translation step inspectable and replaceable. The resulting recipe or workflow outlives the inference service: change models without changing the execution contract, or run a reviewed artifact without Ollama at all.

The source is [MIT licensed](LICENSE). Model weights remain subject to their own licenses; this repository contains no weights and does not relicense Gemma.

Original application code, UI, and synthetic fixtures were built with AI assistance through OpenCode. Python, SQLite, browser APIs, and Ollama provide the underlying runtime; no existing organizer's source was copied. The development machine's existing Chrome automation driver was used for verification, not shipped as part of the app.

Built from scratch on October 20, 2026 for the [DEV Hacktoberfest Week 3: Slow and Steady challenge](https://dev.to/challenges/hacktoberfest-week3-2026-10-19) (target: overall and **Best Use of Gemma**, tags `devchallenge`, `hf26challenge`, deadline October 25, 2026, 11:59 PM PDT).

- Local review package: [article draft](submission/ENTRY.md), [publication checklist](submission/REVIEW.md), [demo notes](submission/DEMO.md), and [original cover](submission/cover.png).
- `python tools/check_entry.py` compares article claims with saved evidence. All fourteen local checks pass; it reports publication NOT ready while owner approval, public URLs, publication review, exact-commit CI, and approved media uploads remain pending.

</details>
