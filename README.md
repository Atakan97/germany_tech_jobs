# Germany Tech Jobs Collector

A Python tool that collects, filters, and stores software engineering jobs from multiple job platforms in Germany and remote locations directly into **Amazon DynamoDB (NoSQL)**.

Instead of checking job boards manually every day, this project gathers job postings into Amazon DynamoDB, removes senior positions, and lets you search them in a web app.

## Supported Job Boards

- Adzuna
- Arbeitnow
- Careerjet
- Jooble
- RemoteOK

## Architecture & Features

- Fetches jobs from 5 different job boards.
- Stores all job postings as JSON documents in Amazon DynamoDB with automated deduplication on `dedupe_key`.
- Includes a `lambda_function.py` handler for running on a serverless schedule (e.g. daily with Amazon EventBridge).
- Filters out senior, lead, principal, and management titles to focus on junior and mid-level roles.
- The web app has two search modes: **Manual search** (keywords and filters) and **CV match** (upload a PDF or DOCX CV, extract a candidate profile with Cloudflare Workers AI, review and save it in a separate DynamoDB table, then see the saved jobs ranked by a 0 to 100 match score with a Strong / Medium / Weak label). See [job matching](docs/api.md#job-matching) for how the score is calculated.

## Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/your-username/germany_tech_jobs.git
   cd germany_tech_jobs
   ```

2. Create and activate a virtual environment:
   ```bash
   python -m venv venv
   # On Windows:
   venv\Scripts\activate
   # On Linux/macOS:
   source venv/bin/activate
   ```

3. Install required packages:
   ```bash
   pip install -r requirements.txt
   ```

4. Create a `.env` file in the root directory:
   ```env
   # Job Board API Keys
   ADZUNA_APP_ID=your_adzuna_app_id
   ADZUNA_APP_KEY=your_adzuna_app_key
   JOOBLE_API_KEY=your_jooble_api_key
   CAREERJET_API_KEY=your_careerjet_api_key
   CAREERJET_REFERER=https://your-registered-publisher-site.example
   CAREERJET_USER_IP=your_public_ip

   # AWS Configuration
   AWS_ACCESS_KEY_ID=your_aws_access_key_id
   AWS_SECRET_ACCESS_KEY=your_aws_secret_access_key
   AWS_REGION=eu-central-1
   DYNAMODB_TABLE_NAME=germany_tech_jobs
   PROFILES_TABLE_NAME=germany_tech_profiles
   ```

Careerjet uses its current Publisher v4 API with Basic authentication. In your
Publisher account, add this computer's public IP under **Access API > Server IP
address**. `CAREERJET_REFERER` must include `https://` and match your registered
publisher website.

## AWS DynamoDB Setup

1. Log into your AWS Console and navigate to **DynamoDB**.
2. Click **Create table**:
   - **Table name**: `germany_tech_jobs`
   - **Partition key (Primary key)**: `dedupe_key` (Type: `String`)
3. Click **Create table**.
4. For the **CV match** profile storage, create the separate profiles table (with 30-day TTL on `expires_at`):
   ```bash
   python create_profiles_table.py
   ```

## Usage

### 1. Run with CLI
```bash
python main.py
```

### 2. Deploy with AWS Lambda
You can package this repository as a `.zip` file or container image and upload it to AWS Lambda:
- **Handler**: `lambda_function.lambda_handler`
- **Runtime**: Python 3.12
- **Trigger**: Amazon EventBridge (Cron: `cron(0 8 ? * * *)` for 08:00 UTC daily)

## Running Tests

To run unit tests:

```bash
python -m unittest discover -s tests
```

## Customization

You can customize the search and matching functionality in `config.py`:
- `JOB_RETENTION_DAYS`: Seven-day storage retention. The UI offers the last 24
  hours, 3 days or 7 days without changing this retention period.
- `PROFILE_RETENTION_DAYS`: Thirty-day TTL retention for saved CV profiles in `PROFILES_TABLE_NAME`.
- `MATCH_STRONG_MIN_SCORE` (`70`) and `MATCH_MEDIUM_MIN_SCORE` (`40`): Score thresholds for **Strong** (70–100), **Medium** (40–69), and **Weak** (0–39).
- `MATCH_*_POINTS`: Point weights for skills, experience, seniority, workplace, and languages.
- `MATCH_AUTO_ANALYZE_LIMIT` (`5`): Maximum number of top unanalyzed matches queued at once.
- `SEARCH_QUERIES`: Target search phrases for API platforms.
- `TECH_KEYWORDS`: Keywords used to identify software developer jobs.
- `JUNIOR_KEYWORDS`: Title words that mark a junior role in the manual search and estimated scoring.
- `ENABLE_REMOTEOK`: Set to `True` if you want to include RemoteOK job listings.

## CV Match, Privacy & Single-User Security

The **CV match** mode lets you match saved jobs to your CV in two stages:
1. **Profile extraction & review**: Upload a `.pdf` or `.docx` CV (up to 5 MB). The backend extracts its text, masks contact details, sends the masked text to Cloudflare Workers AI to build a draft `CandidateProfile`, and lets you review, edit, and confirm your skills, languages, experience, seniority, and location/remote preferences before matching.
2. **Two-stage job scoring (0–100)**:
   - **Stage 1 (Estimated score, `~%`)**: Every saved job in the selected publication window is scored deterministically in Python without spending Cloudflare quota.
   - **Stage 2 (Analyzed score, `%`)**: Jobs with a completed AI analysis are scored against their extracted required/preferred skills, experience, seniority, workplace policy, and required languages. You can queue the top unanalyzed matches (`Analyze top N matches`) or individual cards (`Analyze for exact score`) for the background worker (`process_job_analyses.py`), and the UI automatically updates and re-sorts as analyses finish.

### Privacy & Data Handling
- **Contact masking**: Before any CV text is sent to Cloudflare Workers AI, the local backend replaces e-mail addresses, phone numbers, and web links with `[EMAIL]`, `[PHONE]`, and `[LINK]` (`cv_profile/masking.py`).
- **Masking limits**: Names, postal addresses, and employer or university names in free text are **not** automatically removed. The UI and API require explicit consent (`consent_to_cloudflare=true`) before sending masked CV text to Cloudflare.
- **No raw CV storage**: Neither the uploaded PDF/DOCX file nor the raw or masked CV text is ever written to disk or DynamoDB. Only the structured `CandidateProfile` and masking counts are stored in `PROFILES_TABLE_NAME`.
- **Automatic expiry & instant deletion**: Every profile record has a 30-day automatic TTL (`expires_at`) in DynamoDB and can be permanently deleted at any time with the **Delete my CV data** button (`DELETE /profiles/{profile_id}`).

## AI Job Analysis

An optional LangGraph workflow analyzes job postings through Cloudflare with
`@cf/openai/gpt-oss-120b`. It extracts required and preferred skills, languages,
experience, remote restrictions, and seniority, together with supporting excerpts.
Python prepares numbered source lines, copies selected evidence, reads clear role
labels from the title, and normalizes known technology aliases. The model handles
the meaning of the requirements.

```bash
python -m pip install -r requirements-agent.txt
```

Add `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` to the existing backend `.env`
file. Use the Workers Free plan and a token with Workers AI Read/Edit permissions.
The [environment example](.env.example) lists the required settings.

```bash
python analyze_job.py --check
python analyze_job.py --example en_required --output artifacts/analysis.json
python analyze_job.py --evaluate --limit 2 --max-requests 2 --output artifacts/cloudflare-evaluation.json
```

The standalone analysis commands run independently of `main.py` and use no job
board APIs or DynamoDB writes. Job descriptions are sent to Cloudflare.

An existing real-job dataset can be used for a fresh small evaluation:

```bash
python analyze_job.py --evaluate-file artifacts/real-jobs.json --limit 2 --max-requests 2 --output artifacts/cloudflare-real-evaluation.json
```

See [the real-posting dataset](evaluation/real_jobs/README.md) for source details
and annotation limits. `prepare_job_evaluation.py` can download the sources again
and stops if a source changed. Previous comparison reports have been removed.

For a JSON list of job inputs, use the cached batch runner:

```bash
python analyze_jobs.py --file artifacts/jobs.json --output artifacts/batch-analysis.json --max-requests 2
python analyze_jobs.py --file artifacts/jobs.json --output artifacts/batch-analysis.json --max-requests 2 --resume
```

Every generation attempt, including a validation retry, uses the per-run budget
and a persistent local usage ledger. Defaults are 10 requests, 30,000 tokens and
9,000 estimated neurons per account per UTC day, shared across the supported
models. Other applications and hosts are outside this local ledger. Workers Free
provides 10,000 neurons per account per UTC day. Quota stops leave uncached jobs pending.
Completed analyses can be reused from a local cache;
changed job text, model, processing code or settings produce a new cache key.
See [batch input and resume details](docs/job_analysis.md#cached-batch-analysis).

## Local HTTP API

FastAPI serves saved jobs and analysis status/results. Requests and results are
stored on the existing DynamoDB job item; collector refreshes preserve them.
The `dedupe_key` identifies a job in the API.

```powershell
python -m pip install -r requirements-api.txt
python -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/docs`. Request an analysis with
`POST /jobs/{job_key}/analysis`, then run the separate worker in another terminal:

```powershell
python process_job_analyses.py --limit 1 --max-requests 2
```

Use `--watch` to keep processing new requests during a UI session. The worker
also removes expired postings and checks due source links every 15 minutes.
It needs the AWS configuration, `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN`; no cloud resources are created
by starting the API. See [the API guide](docs/api.md) for routes, pagination,
status handling, CORS, quotas and interrupted-work recovery.

Install `requirements-api-test.txt` to run the API/Moto tests.

## React / TypeScript Web App

The `frontend/` application provides a responsive job list, detail view and AI
analysis view. Browse saved roles, search the loaded pages, request an analysis
and open the source excerpts behind each requirement. Failed requests have
visible errors and explicit retry buttons. Browsing never requests model analysis.

The search form has keywords (comma separated), location, level (junior or
mid-level), publication period and a remote-only switch. The filters run on the
server over all saved roles.

With Node.js 22.12 or newer, start the UI in a separate terminal:

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Open <http://127.0.0.1:5173>. Keep the API running on port 8000 and the analysis
worker running in another terminal. Vite proxies `/api` to the local backend;
AWS and Cloudflare credentials stay in the backend's configuration.

## Job retention and source links

Source dates are read as UTC, including Careerjet's RFC date strings and older
Unix timestamps. Posts older than seven days are hidden by the API and permanently
deleted during collection or maintenance, together with their saved analysis.
There is no archive. The retention period uses the source publication date, not
the date when this application collected the posting.

For maintenance without starting the analysis worker:

```powershell
python maintain_jobs.py --dry-run --link-limit 0
python maintain_jobs.py --watch --poll-seconds 900
```

HTTP 404/410 source links show **Kaynak bağlantısı kullanılamıyor**. Working and
missing links are checked again after six hours; temporary failures are retried
after 30 minutes. A maintenance process or configured scheduler must keep running
for periodic checks and physical deletion. Starting the UI alone does not do this.
