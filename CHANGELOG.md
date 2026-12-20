# Changelog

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
