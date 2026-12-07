"""Download the exact public job texts used by the reference labels."""

import argparse
import hashlib
import html
import json
import re
import sys
import xml.etree.ElementTree as ElementTree
from datetime import datetime, timezone
from pathlib import Path

import requests

from job_analysis import JobInput
from job_analysis.evaluation import EvaluationDataset


PROJECT_DIRECTORY = Path(__file__).resolve().parent


def clean_description_html(value: str) -> str:
    text_without_tags = re.sub(r"<[^>]+>", " ", value)
    return " ".join(html.unescape(text_without_tags).split())


def required_xml_text(element, field_name):
    value = element.findtext(field_name)
    if value is None or not value.strip():
        raise ValueError(f"The job feed has no value for {field_name}.")
    return value


def find_job_position(feed, job_id):
    for position in feed.findall("position"):
        if position.findtext("id") == job_id:
            return position
    raise ValueError(f"Job {job_id} is no longer in the public feed. Review its source and labels.")


def read_job_input(position):
    description_sections = []
    for section in position.findall("./jobDescriptions/jobDescription"):
        heading = required_xml_text(section, "name")
        text = clean_description_html(required_xml_text(section, "value"))
        description_sections.append(heading + "\n" + text)
    if not description_sections:
        raise ValueError("The selected job has no description in this language.")
    return JobInput(
        title=required_xml_text(position, "name"),
        location=required_xml_text(position, "office"),
        description="\n\n".join(description_sections),
    )


def prepare_evaluation_dataset(labels_path: Path, output_path: Path):
    manifest = json.loads(labels_path.read_text(encoding="utf-8-sig"))
    downloaded_feeds = {}
    prepared_cases = []
    for case in manifest["cases"]:
        source = case["source"]
        feed_url = source["feed_url"]
        print(f"Downloading {case['name']}...", file=sys.stderr, flush=True)
        if feed_url not in downloaded_feeds:
            response = requests.get(feed_url, timeout=30)
            response.raise_for_status()
            downloaded_feeds[feed_url] = ElementTree.fromstring(response.content)
        position = find_job_position(downloaded_feeds[feed_url], source["source_job_id"])
        job = read_job_input(position)
        actual_hash = hashlib.sha256(job.model_dump_json().encode("utf-8")).hexdigest()
        if actual_hash != case["source_hash"]:
            raise ValueError(
                f"Source text changed for {case['name']}. "
                "Review the text, labels and source hash before preparing it again."
            )
        prepared_case = dict(case)
        prepared_case["job"] = job.model_dump()
        prepared_case["source"] = dict(source)
        prepared_case["source"]["retrieved_at"] = datetime.now(timezone.utc).isoformat()
        prepared_cases.append(prepared_case)

    dataset = EvaluationDataset(
        dataset_id=manifest["dataset_id"],
        fixture_type=manifest["fixture_type"],
        label_status=manifest["label_status"],
        cases=prepared_cases,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(dataset.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return dataset


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path,
                        default=PROJECT_DIRECTORY / "evaluation/real_jobs/labels.json")
    parser.add_argument("--output", type=Path,
                        default=PROJECT_DIRECTORY / "artifacts/real-jobs.json")
    arguments = parser.parse_args()
    dataset = prepare_evaluation_dataset(arguments.labels, arguments.output)
    print(f"Prepared {len(dataset.cases)} jobs in {arguments.output}")


if __name__ == "__main__":
    sys.exit(main())
