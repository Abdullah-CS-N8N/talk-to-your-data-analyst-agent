# Ground rules (apply to every step)

1. Work only in the opened folder, on the feature branch. Never touch `main`. No worktrees, no copies elsewhere.
2. Do not create or edit `contracts/`, `n8n/`, `db/`, `prompts/`, `eval/` (other teammates own them).
3. One step at a time. Finish the step, run its checks, commit, summarize, then STOP and wait for approval.
4. One commit per step, message format `type(scope): summary`.
5. Never invent values (bucket name, JWT method, URLs, secrets). If a value is missing, list it and ask.
6. Contract: ChatRequest/ChatResponse per Appendix A, `contract_version` "1.3", error codes per A.1, `table.rows` are objects, unavailable fields are `null`/`[]`, never removed.
7. Security: no secret, `service_role`, n8n URL or webhook secret in `frontend/`. Browser config = `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `API_BASE_URL` only. `.env` is gitignored; commit `.env.example` with names only. Render every response string with `textContent`.
8. `user_id` comes only from the verified JWT (`sub`). Ignore any identity sent by the browser.
