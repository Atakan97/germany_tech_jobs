# Real job evaluation set

This set contains reference labels for 20 public employer postings: 10 German
descriptions and 10 English descriptions. The language refers to the description,
not the title. For example, one German posting has an English working-student title.

`labels.json` stores source URLs, Personio feed URLs, job IDs, language, source
hashes, expected fields and annotation notes. Full descriptions are downloaded
into the ignored `artifacts/` directory. No paid API or AWS account is needed.

Prepare the local snapshot:

```powershell
python prepare_job_evaluation.py
```

Run a small Cloudflare evaluation:

```powershell
python analyze_job.py --evaluate-file artifacts/real-jobs.json --limit 2 --max-requests 2 --output artifacts/cloudflare-real-evaluation.json
```

Use `--limit 2` for a short run. The output file is updated after every case.
An interrupted run has `finished: false`. Continue the same evaluation with:

```powershell
python analyze_job.py --evaluate-file artifacts/real-jobs.json --limit 2 --max-requests 2 --output artifacts/cloudflare-real-evaluation.json --resume --pause-seconds 30
```

Resume keeps every saved case, including failed cases, and processes the remaining
jobs. It checks the dataset, provider/model, prompt, JSON schema, output
budget and timeout before using saved results. A mismatch stops the run instead
of overwriting progress. Use a new output file to repeat an evaluation.

`--pause-seconds` accepts 0 to 60 seconds and waits before each later job. The
report records each scheduled pause separately from analysis time. It is a
simple pacing option. The shared local usage ledger and Cloudflare server quotas also
apply. A limit leaves cases pending; it does not mark them as incorrect answers.
Evaluation makes fresh requests and does not use the normal analysis cache.

The downloader reads every job-description section in the employer's public XML
feed, in its original order. It removes HTML tags and keeps section headings.
It does not shorten the description. Jobs without a complete description in the
selected language were excluded before the set was made.

The source hash covers the exact validated title, location and description.
If an employer changes or removes a posting, preparation stops with an error.
Review the changed source and its labels before changing the stored hash.
Keep an existing local snapshot to reproduce the original evaluation.

## Annotation rules

- Required and preferred skills include concrete named technologies, protocols
  and development methods in qualifications or explicit requirement statements.
  Technologies named only in tasks, training or benefits do not become required.
- Generic domains, soft skills, degrees and tasks are excluded. Examples include
  backend development, security, data science and communication.
- Explicit optional wording takes priority over a general summary of skills.
- Language entries preserve required, preferred, not-required and merely mentioned
  languages. A course in a language is a mention, not a requirement.
- Language levels use an explicit CEFR level when available. Otherwise the stated
  proficiency phrase is used. No stated level means JSON null.
- Experience uses numeric overall professional experience required of applicants.
  Company age, benefit eligibility and a colleague's work history are excluded.
- An explicit office/remote combination is hybrid. An address alone does not mean
  onsite. A vague mobile-working benefit does not establish a complete policy.
  Temporary workation regions do not become permanent remote regions.
- A clear title label takes priority over possible roles mentioned in the body.
  Praktikum/Praktikant means intern; Werkstudent/Working Student means
  working_student. A title offering both roles has unspecified seniority.

The grader allows a fixed list of common spelling aliases, such as React.js/React,
NodeJS/Node.js and German/English proficiency words. These aliases were set before
model outputs were reviewed. It does not treat different technologies as equal.

## Limits

Codex reviewed the sources and wrote the reference labels during development.
An independent human has not reviewed the labels. Source texts were also examined
while clarifying the extraction rules, so this is a real-world development set,
not a blind held-out benchmark or a general accuracy estimate.

Several postings come from the same employer. This is a small, selected sample,
not a random sample of the German job market.
No reference case is fully remote, and all reference remote-region lists are
empty. Real fully remote jobs and country restrictions need another sample;
those cases are currently covered only by the synthetic development examples.

These older labels have flat skill and language lists. The v6 analyzer now
preserves technology examples and alternatives in `skill_groups`; these 20
historical labels have not all been reviewed for that contract. Use the
[five-job requirement-group set](../requirement_groups/README.md) for the current
development check. Do not interpret scores against the old flat labels as a
current quality benchmark. Language alternatives such as English **and/or**
German still have no grouped representation. Integer experience bounds also
cannot fully express an exclusive phrase such as over ten years.

The source notes flag ambiguous cases instead of claiming every label is certain.
Review the notes and original excerpts when interpreting a failed field.

Previous model comparison reports have been removed. See the
[analysis guide](../../docs/job_analysis.md) for current setup and usage budgets.
