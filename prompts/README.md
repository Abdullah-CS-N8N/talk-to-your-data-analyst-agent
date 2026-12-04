# Prompt Library (generated)

One file per LLM prompt used by NEXORA: P-CLASSIFY, P-SQL (also used as P-SQL-FIX), P-RAG, P-INSIGHT, P-DIGEST.

These files are **generated** from the n8n workflow JSON files, which are the source of truth:

```bash
python tools/extract_prompts.py
```

Run it after every prompt change and commit the workflow JSON and the regenerated files together. Purpose, schemas, guardrails and test cases for each prompt are in `docs/04_Prompt_Library.md`.
