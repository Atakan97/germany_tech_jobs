# Requirement-group development set

Five saved real postings cover one German and four English descriptions:

- NXT Hero: required mobile examples, preferred web examples and qualitative German.
- 360T: one or more testing frameworks, rather than four individual requirements.
- appliedAI: required Python and examples of preferred framework exposure.
- Manthey: individually preferred tools, no numeric experience and an ambiguous title.
- Smartbroker: ten individual required technologies and numeric overall experience.

`labels.json` contains source links, exact input hashes, expected fields and notes.
The full fixed inputs are in ignored `artifacts/requirement-groups-jobs.json`,
assembled from the existing `real-jobs.json` snapshot and the saved NXT Hero
DynamoDB input. The model does not receive these labels. They were reviewed
against the source and saved before the v6 live calls. They are development
references written by Codex, without independent human review.

The grader compares individual skills and complete groups separately. Group kind,
required/preferred condition and membership must match; order and fixed spelling
aliases do not matter. Missing or extra groups fail the group check. All named
fields, including explicit qualitative language levels, are graded.

To make a fresh five-job run against the saved snapshot:

```powershell
python analyze_job.py --evaluate-file artifacts/requirement-groups-jobs.json --max-requests 5 --pause-seconds 60 --output artifacts/requirement-groups-evaluation.json
```

A daily/minute limit can leave work pending. Use the same command with `--resume`
to continue after capacity is available. Do not modify labels to match outputs.
`--max-requests` counts validation corrections too. Five postings may need more
than five requests. The live completion used a local pacing harness that waited
60 seconds before a correction; normal CLI/worker quota stops leave work pending.
Keep the original snapshot: a current public posting may have changed or expired.
On a clean checkout, the local snapshot must first be restored or rebuilt from
reviewed source texts with matching hashes; labels alone are not model inputs.

The NXT Hero result can be recorded as the first report row after the UI/worker
check and the remaining four cases processed with `--resume`. The live report
states when this was done, so an already-paid generation is not repeated.

This small, selected set is not a blind benchmark or a market-wide accuracy
estimate. Numeric experience uses integer bounds; it cannot express the exclusive
boundary in “over ten years”. Language alternatives and fully remote country
restrictions need separate coverage.

See the [completed source review](../../docs/requirement-groups-check.md) for
per-field results, remaining errors, local usage and the real browser check.
