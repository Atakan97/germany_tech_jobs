# Germany Tech Jobs Collector

A Python tool that collects, filters, and stores software engineering jobs from multiple job platforms in Germany and remote locations directly into **Amazon DynamoDB (NoSQL)**.

Instead of checking job boards manually every day, this project gathers job postings into Amazon DynamoDB, removes senior positions, and calculates a match score using Rule-Based Natural Language Processing (NLP).

## Supported Job Boards

- Adzuna
- Arbeitnow
- Careerjet
- Jooble
- RemoteOK

## Architecture & Features

- Fetches jobs from 5 different job boards.
- Stores all job postings as JSON documents in **Amazon DynamoDB** with automated deduplication on `dedupe_key`.
- Includes a `lambda_function.py` handler for running on a serverless schedule (e.g. daily with Amazon EventBridge).
- Filters out senior, lead, principal, and management titles to focus on junior and mid-level roles.
- Uses spaCy syntactic dependency parsing to identify required skills while detecting and ignoring negated technologies (e.g., *"Java is not required"*).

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

4. Download the spaCy English NLP model:
   ```bash
   python -m spacy download en_core_web_sm
   ```

5. Create a `.env` file in the root directory:
   ```env
   # Job Board API Keys
   ADZUNA_APP_ID=your_adzuna_app_id
   ADZUNA_APP_KEY=your_adzuna_app_key
   JOOBLE_API_KEY=your_jooble_api_key
   CAREERJET_API_KEY=your_careerjet_api_key

   # AWS Configuration
   AWS_ACCESS_KEY_ID=your_aws_access_key_id
   AWS_SECRET_ACCESS_KEY=your_aws_secret_access_key
   AWS_REGION=eu-central-1
   DYNAMODB_TABLE_NAME=germany_tech_jobs
   ```

## AWS DynamoDB Setup

1. Log into your AWS Console and navigate to **DynamoDB**.
2. Click **Create table**:
   - **Table name**: `germany_tech_jobs`
   - **Partition key (Primary key)**: `dedupe_key` (Type: `String`)
3. Click **Create table**.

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

You can customize the search functionality in `config.py`:
- `MAX_DAYS_OLD`: Maximum age of job posts in days (default: 3 days).
- `SEARCH_QUERIES`: Target search phrases for API platforms.
- `TECH_KEYWORDS`: Keywords used to identify software developer jobs.
- `PROFILE_SKILLS`: List of skills to match against job descriptions for scoring.
- `ENABLE_REMOTEOK`: Set to `True` if you want to include RemoteOK job listings.
