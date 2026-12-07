# Additional field-validation references

These two saved public German postings were not part of the five-job requirement
group check. Their source text and labels were reviewed before v7 generation:

- crossbase internship: technologies occur in tasks; German proficiency is required.
- TEAM working student: SQL is required; other named technologies are task context.

`labels.json` stores hashes, sources and expected fields. Full fixed inputs stay
in ignored `artifacts/validated-fields-additional-jobs.json`, copied from the
existing local public-posting snapshot without changing the source text.
No model sees the labels. They were written by Codex, not independently reviewed.
This is additional development coverage, not a blind benchmark.

Use a new output path for a fresh run:

```powershell
python analyze_job.py --evaluate-file artifacts/validated-fields-additional-jobs.json --pause-seconds 60 --max-requests 4 --output artifacts/validated-fields-additional-evaluation.json
```

Quotas and validation corrections can leave work pending; the existing `--resume`
option continues the same settings. Keep source snapshots to reproduce this check.
See the [field-validation report](../../docs/validated-fields-check.md) for actual
results, local usage and the distinction between fresh calls and saved-output revalidation.
