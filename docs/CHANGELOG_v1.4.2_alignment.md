# Alignment pass — Proxy/Frontend vs API Contracts v1.4.2 (+ WF-1..WF-5)

## proxy/models.py
- `source`: `Optional[str]` -> `list[str]` (Appendix A.1).
- `table.columns`: `list[str]` -> `list[{key,label,type}]` (`string|number|date|boolean`).
- `intent`: removed `unknown`; now `data | definition | out_of_scope | unsafe`.
- `ErrorCode`: added `UNSAFE_REQUEST`, `OUT_OF_SCOPE`, `SQL_GUARD_REJECTED`, `DATABASE_ERROR`, `LLM_ERROR`.
- `question`: whitespace-only is now rejected by the proxy (400 `VALIDATION_ERROR`) instead of reaching n8n and surfacing as 502.
- `build_empty_failed_response` now returns `source=[]`.

Without these, the proxy rejected valid WF-1 replies (any data answer, any blocked answer, any
workflow failure) and converted them to `502 UPSTREAM_ERROR`.

## proxy/mock.py
Now returns the exact Appendix B.1 mock (object columns, `source` array, numeric KPI value, `execution.truncated`).

## proxy/tests/test_contract_shapes.py (new)
Contract-shape tests for every response family WF-1 can emit, plus rejection of the legacy shapes.
The earlier tests used the old (wrong) models, so their "Pass" results did not prove contract compliance:
re-run the whole suite: `cd proxy && python -m pytest`.

## frontend/js/config.js
`USE_MOCK` is now `false`. Fill `API_BASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY` before deploying.

## Not changed in that pass
- `knowledge.html` / `monitoring.html` showed static sample data at that time (allowed by Appendix F2). They were later
  connected to the proxy (`/api/knowledge/*`, `/api/monitoring`); the monitoring cost chart is still static (see `docs/DELIVERABLES_CHECKLIST.md`, item 2.5).
- `render.js`, `api.js`, `chat.html`: already match the contract; no change.
