import os
import re
from dotenv import load_dotenv

load_dotenv()

# Job Board API Keys
ADZUNA_APP_ID = os.getenv("ADZUNA_APP_ID")
ADZUNA_APP_KEY = os.getenv("ADZUNA_APP_KEY")
JOOBLE_API_KEY = os.getenv("JOOBLE_API_KEY")
CAREERJET_API_KEY = os.getenv("CAREERJET_API_KEY")
CAREERJET_REFERER = os.getenv("CAREERJET_REFERER", "")
CAREERJET_USER_IP = os.getenv("CAREERJET_USER_IP", "")
CAREERJET_USER_AGENT = "GermanyTechJobsCollector/1.0"

# AWS Settings
AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY")
AWS_REGION = os.getenv("AWS_REGION", "eu-central-1")
DYNAMODB_TABLE_NAME = os.getenv("DYNAMODB_TABLE_NAME", "germany_tech_jobs")

# CV profiles are saved in their own table. DynamoDB deletes a profile after this many days.
PROFILES_TABLE_NAME = os.getenv("PROFILES_TABLE_NAME", "germany_tech_profiles")
PROFILE_RETENTION_DAYS = 30

# Job matching: a score from 0 to 100 and its label.
# A score of at least MATCH_STRONG_MIN_SCORE is "strong". A lower score of at least
# MATCH_MEDIUM_MIN_SCORE is "medium". Every other score is "weak".
MATCH_STRONG_MIN_SCORE = 70
MATCH_MEDIUM_MIN_SCORE = 40

# Points of each part of the score. Only the parts that can be rated count,
# so the points do not have to add up to 100.
# Estimated score (job text only):
MATCH_ESTIMATED_SKILLS_POINTS = 60
# Analyzed score (after the AI analysis of the job):
MATCH_REQUIRED_SKILLS_POINTS = 45
MATCH_PREFERRED_SKILLS_POINTS = 15
MATCH_LANGUAGE_POINTS = 15
MATCH_EXPERIENCE_POINTS = 10
# Used by both scores:
MATCH_SENIORITY_POINTS = 10
MATCH_WORKPLACE_POINTS = 10

# How many top matching jobs are added to the analysis queue at once.
MATCH_AUTO_ANALYZE_LIMIT = 5

# Toggle platforms on or off
ENABLE_ADZUNA = True
ENABLE_JOOBLE = True
ENABLE_CAREERJET = True
ENABLE_ARBEITNOW = True
ENABLE_REMOTEOK = True 

ADZUNA_BASE_URL = "https://api.adzuna.com/v1/api/jobs/de/search/{page}"
ARBEITNOW_BASE_URL = "https://www.arbeitnow.com/api/job-board-api"
REMOTEOK_BASE_URL = "https://remoteok.com/api"
JOOBLE_BASE_URL = "https://jooble.org/api/{key}"
CAREERJET_BASE_URL = "https://search.api.careerjet.net/v4/query"

# Target location
WHERE = "Deutschland"

# Keep job postings for seven days. The web app can show a shorter period.
JOB_RETENTION_DAYS = 7

# Queries to search for software engineering jobs on API platforms
SEARCH_QUERIES = [
    "software engineer",
    "software developer",
    "backend engineer",
    "fullstack engineer",
    "java developer",
    "python developer",
    "graduate software engineer",
    "junior software engineer",
    "associate software engineer",
    "entry level software engineer",
]

# Max pages to fetch per search query
MAX_PAGES_PER_QUERY = 2
RESULTS_PER_PAGE = 50
REQUEST_DELAY = 1.5

ARBEITNOW_MAX_PAGES = 5
CAREERJET_PAGESIZE = 50

# Core tech keywords to verify job titles and descriptions
TECH_KEYWORDS = [
    "software",
    "developer",
    "engineer",
    "backend",
    "frontend",
    "fullstack",
    "full stack",
    "java",
    "python",
    "graduate",
    "junior",
    "associate",
    "entry level",
    "development",
]

COUNTRY_KEYWORDS = [
    "germany",
    "deutschland",
    "berlin",
    "munich",
    "münchen",
    "hamburg",
    "frankfurt",
    "cologne",
    "köln",
    "stuttgart",
    "leipzig",
    "dresden",
    "bremen",
    "hannover",
    "nuremberg",
    "nürnberg",
    "bonn",
    "dortmund",
    "düsseldorf",
    "essen",
    "karlsruhe",
    "mannheim",
    "augsburg",
    "freiburg",
    "kiel",
    "lübeck",
    "rostock",
    "potsdam",
    "magdeburg",
    "erfurt",
    "mainz",
    "saarbrücken",
    "wiesbaden",
    "passau",
]

# Set to True if you want to include worldwide remote jobs when RemoteOK is enabled
INCLUDE_REMOTE_WORLDWIDE = True

# Exclude senior and management roles
SENIORITY_EXCLUDE_PATTERNS = [
    r"\bsenior\b",
    r"\bsr\.?\b",
    r"\blead\b",
    r"\bleading\b",
    r"\blead\s*(engineer|developer)\b",
    r"\bteam\s*lead(er)?\b",
    r"\bteamleiter\b",
    r"\bleiter\b",
    r"\bleitend(e[rn]?)?\b",
    r"\bprincipal\b",
    r"\bstaff\b",
    r"\bhead\b",
    r"\bhead\s*of\s*(engineering|software)\b",
    r"\bdirector\b",
    r"\bdirektor\b",
    r"\bmanager\b",
    r"\bmanagement\b",
    r"\bengineering\s*manager\b",
    r"\barchitect\b",
    r"\barchitekt\b",
    r"\barchitektur\b",
    r"\bvp\b",
    r"\bvice\s*president\b",
    r"\bchief\b",
    r"\bcto\b",
    r"\berfahren(e[rn]?)?\b",
]

# Words in a job title that mark a junior role. The manual search uses them for the level filter.
JUNIOR_KEYWORDS = [
    "junior",
    "graduate",
    "new grad",
    "new graduate",
    "entry level",
    "associate",
    "early career",
    "werkstudent",
    "working student",
    "intern",
]

SENIORITY_REGEX = [re.compile(p, re.IGNORECASE) for p in SENIORITY_EXCLUDE_PATTERNS]
