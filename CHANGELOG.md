# Changelog

## 2027-01-01

### Added

- Loopback-authenticated HTTP routes in `doze/server.py` (under existing Host, Origin, and `X-Doze-Token` CSRF checks): opt-in boolean `subset_payouts` on `POST /api/close/reconcile` (attaching `subset_analysis` without changing `ready` or `sha256`), `POST /api/close/role-probes`, AI-asleep-gated `POST /api/close/year-chain` and `POST /api/close/year-chain-zip` (`hash-chain-only`), and `POST /api/close/verify-chain`.
- Offline CLI modes in `doze/close_cli.py`: `--subset-payouts`, `--probe-roles`, `--year-chain-zip` (exclusive `'xb'`, supports `--weeks`, `--scheme`, `--hmac-key-env`, `--signing-key-file`, `--key-id`), and `--verify-chain` (supports `--public-key-file`, `--hmac-key-env`, `--require-scheme`, `--expected-key-id`). Never reads secret keys from argv. Keeps the 64 KB cap for plain profiles and allows up to 256 KB for workflow bundles and chain JSON packets.
- Friday Close UI controls in `doze/static/close.html`, `doze/static/close.js`, and `doze/static/close.css` for opt-in subset-sum payout explanations (read-only; never marks unresolved items clean), schema-agnostic role probing in `#proof-panel`, and hash-chained year ZIP export plus `year-chain.json` verification in `#year-panel`.

### Fixed

- `replay_year` in `doze/close_workflow.py` now sums `report['source_records']['payments']` across all 52 weeks instead of hardcoding `1248`.
- `export_chained_year_zip` in `doze/close_workflow.py` now accepts optional `expected_key_id` and forwards it to `verify_chained_year_packet`.
- `build_chained_year_packet` rejects boolean `weeks` values via `type(weeks) is not int`, and `verify_chained_year_packet` refuses `expected_key_id` on unsigned `hash-chain-only` packets.
- `reconcile` in `doze/close.py` removes redundant `'gross'` and `'fees'` keys before `**amounts`.
- `doze/close_inference.py` imports `compiler` lazily inside `compile_mapping` so offline CLI subprocesses with `socket.socket` blocked never pull in `urllib.request`/`ssl`.

## 2026-12-20

### Added

- Bounded exact `Decimal` subset-sum reconciliation (`subset_sum_exact`, `reconcile_subset_payouts`)
  in `doze/close.py` for N-to-1 consolidated payouts and partial-refund/excluded-row explanations,
  rejecting floats, isolating currencies, demoting overlapping unique claims, and distinguishing
  `unique`, `ambiguous`, `no_match`, and `bounded_out`.
- Schema-agnostic counterexample witness synthesis (`synthesize_counterexample_witness`,
  `synthesize_role_probe_witnesses`) in `doze/close_inference.py` generating minimal verified CSV
  pairs that reconcile cleanly under one mapping and diverge under swapped or disagreeing mappings.
- Opt-in tamper-evident hash-chained and signed 52-week close packets (`build_chained_year_packet`,
  `verify_chained_year_packet`, `export_chained_year_zip`, `dsse_pae`, `ed25519_key_id`,
  `generate_ed25519_keypair`) in `doze/close_workflow.py`, supporting explicit `ed25519-dsse-v1`
  (when optional `cryptography` is installed), pure-stdlib `hmac-sha256-v1`, and `hash-chain-only`
  with fail-closed anti-downgrade and algorithm-confusion verification.
