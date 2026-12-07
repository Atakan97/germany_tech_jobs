"""Check explicit English and German work policies, rather than office addresses."""

import re


OFFICE_PATTERN = re.compile(r"\b(?:office|büro|buero|vor ort|präsenz)\b", re.IGNORECASE)
REMOTE_PATTERN = re.compile(r"\b(?:remote|remotely|home[ -]?office|work(?:ing)? from home)\b", re.IGNORECASE)
ONSITE_PATTERN = re.compile(
    r"\b(?:on[ -]?site|vor ort|präsenzpflicht|office[ -]based|not (?:a )?remote|"
    r"no remote|kein(?:e|en)? homeoffice|homeoffice (?:ist )?nicht möglich)\b|"
    r"\b(?:must|required|mandatory|every day|five days|5 days|täglich|fünf tage)\b.{0,70}\b(?:office|büro)\b|"
    r"\b(?:office|büro)\b.{0,70}\b(?:required|mandatory|every day|five days|5 days|täglich)\b",
    re.IGNORECASE,
)
HYBRID_PATTERN = re.compile(
    r"\bhybrid(?:es|e|en|em)?\s+(?:work(?:ing)?|role|model|arrangement|setup|arbeiten|arbeitsmodell)\b|"
    r"\b(?:role|position|working model)\s+(?:is\s+|:\s*)hybrid\b",
    re.IGNORECASE,
)
MIXED_DAYS_PATTERN = re.compile(r"\b(?:days?|week|tage[n]?|bürotage[n]?|woche|absprache|überwiegend)\b", re.IGNORECASE)
REMOTE_POLICY_PATTERN = re.compile(
    r"\b(?:fully remote|100% remote|vollständig remote|remote[ -]arbeit|"
    r"remote (?:work|position|role|job|from|within|worldwide)|"
    r"work(?:ing)? remotely|work(?:ing)? from home)\b",
    re.IGNORECASE,
)
NEGATED_PERMISSION_PATTERN = re.compile(
    r"\b(?:not (?:allowed|permitted|possible)|nicht (?:erlaubt|gestattet|möglich))\b",
    re.IGNORECASE,
)
NEGATED_REMOTE_PATTERN = re.compile(
    r"\b(?:not (?:a |fully |entirely )?remote|no remote|nicht (?:vollständig )?remote|"
    r"kein(?:e|en)? remote(?:-arbeit)?)\b", re.IGNORECASE,
)

REGION_ALIASES = {
    "germany": ["Germany", "Deutschland"],
    "european union": ["European Union", "Europäische Union", "EU"],
    "eu": ["EU", "European Union", "Europäische Union"],
    "europe": ["Europe", "Europa"],
    "austria": ["Austria", "Österreich"],
    "switzerland": ["Switzerland", "Schweiz"],
    "worldwide": ["worldwide", "weltweit", "anywhere in the world"],
}


def validate_work_mode(mode: str, evidence: str) -> None:
    if mode in {"remote", "hybrid"} and NEGATED_REMOTE_PATTERN.search(evidence):
        raise ValueError("A negated remote policy cannot support remote or hybrid work.")
    if mode == "onsite" and not ONSITE_PATTERN.search(evidence):
        raise ValueError("Onsite needs an explicit office attendance rule. An office address alone is unspecified.")
    if mode == "hybrid":
        office_evidence = re.sub(r"\b(?:remote[ -]office|home[ -]?office)\b", "", evidence, flags=re.IGNORECASE)
        explicit_mix = (OFFICE_PATTERN.search(office_evidence) and REMOTE_PATTERN.search(evidence)
                        and MIXED_DAYS_PATTERN.search(evidence))
        if not HYBRID_PATTERN.search(evidence) and not explicit_mix:
            raise ValueError("Hybrid needs a stated hybrid policy or an explicit office/remote schedule.")
    if mode == "remote":
        if (ONSITE_PATTERN.search(evidence) or NEGATED_PERMISSION_PATTERN.search(evidence)
                or not REMOTE_POLICY_PATTERN.search(evidence)):
            raise ValueError("Remote needs an explicit remote-work policy, not an address or a mobile-work benefit.")


def validate_remote_region(name: str, evidence: str) -> None:
    if NEGATED_REMOTE_PATTERN.search(evidence):
        raise ValueError("A negated remote permission cannot establish a remote region.")
    if re.search(
        r"\b(?:not (?:allowed|permitted|possible)|nicht (?:erlaubt|gestattet|möglich)|"
        r"workation|temporarily|temporary|vorübergehend)\b|\b(?:for \d+ weeks|für \d+ wochen)\b",
        evidence, re.IGNORECASE,
    ):
        raise ValueError("A negated or temporary remote permission cannot establish a permanent remote region.")
    aliases = REGION_ALIASES.get(name.casefold().strip(), [name])
    region_pattern = r"(?:" + "|".join(re.escape(alias) for alias in aliases) + r")"
    allowance_pattern = (
        r"\b(?:remote(?:[ -](?:work|arbeit))?|remotely|home[ -]?office)\b"
        r"\s+(?:(?:work|working|arbeit|ausschließlich|only|is|are|allowed|permitted|possible|möglich|erlaubt)\s+){0,4}"
        r"(?:from|within|in|across|aus|innerhalb(?: der)?|in ganz)\s+"
        r"(?:anywhere in\s+)?" + region_pattern + r"(?!\w)"
    )
    if re.search(allowance_pattern, evidence, re.IGNORECASE):
        return
    if name.casefold().strip() == "worldwide":
        worldwide_pattern = r"\b(?:remote|remotely|home[ -]?office)\b\s+(?:work\s+)?" + region_pattern + r"(?!\w)"
        if re.search(worldwide_pattern, evidence, re.IGNORECASE):
            return
    raise ValueError(
        f"Remote region {name!r} needs its own explicit remote-from/within permission quote. "
        "Office locations, residence requirements and workation benefits are not remote regions."
    )
