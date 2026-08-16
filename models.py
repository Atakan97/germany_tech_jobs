from dataclasses import dataclass
from typing import Optional, Any, Dict
from decimal import Decimal

# Data model for job posting
@dataclass
class Job:
    source: str
    query: str
    job_id: str
    dedupe_key: str
    title: str
    company: str
    location: str
    remote_guess: bool
    job_link: str
    published_at: Optional[str]
    description: str
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: Optional[str] = None
    contract_time: Optional[str] = None
    category: Optional[str] = None
    match_score: int = 0
    first_seen_at: Optional[str] = None

    # Convert job object fields to a dictionary manually
    def to_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source,
            "query": self.query,
            "job_id": self.job_id,
            "dedupe_key": self.dedupe_key,
            "title": self.title,
            "company": self.company,
            "location": self.location,
            "remote_guess": self.remote_guess,
            "job_link": self.job_link,
            "published_at": self.published_at,
            "description": self.description,
            "salary_min": self.salary_min,
            "salary_max": self.salary_max,
            "salary_currency": self.salary_currency,
            "contract_time": self.contract_time,
            "category": self.category,
            "match_score": self.match_score,
            "first_seen_at": self.first_seen_at,
        }

    # Convert to DynamoDB item format
    def to_dynamodb_item(self) -> Dict[str, Any]:
        item = {}
        for key, value in self.to_dict().items():
            if value is not None:
                if isinstance(value, float):
                    item[key] = Decimal(str(value))
                else:
                    item[key] = value
        return item

    # Create Job object from dictionary using get method
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Job":
        return cls(
            source=data.get("source", ""),
            query=data.get("query", ""),
            job_id=data.get("job_id", ""),
            dedupe_key=data.get("dedupe_key", ""),
            title=data.get("title", ""),
            company=data.get("company", ""),
            location=data.get("location", ""),
            remote_guess=data.get("remote_guess", False),
            job_link=data.get("job_link", ""),
            published_at=data.get("published_at"),
            description=data.get("description", ""),
            salary_min=float(data["salary_min"]) if data.get("salary_min") is not None else None,
            salary_max=float(data["salary_max"]) if data.get("salary_max") is not None else None,
            salary_currency=data.get("salary_currency"),
            contract_time=data.get("contract_time"),
            category=data.get("category"),
            match_score=int(data.get("match_score", 0)),
            first_seen_at=data.get("first_seen_at"),
        )
