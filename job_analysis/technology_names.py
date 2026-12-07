"""Use fixed spelling aliases without guessing a technology or cloud provider."""

from .schemas import normalize


TECHNOLOGY_NAMES = {
    "javascript": "JavaScript",
    "java script": "JavaScript",
    "typescript": "TypeScript",
    "type script": "TypeScript",
    "python": "Python",
    "java": "Java",
    "c#": "C#",
    "c++": "C++",
    "react": "React",
    "react.js": "React",
    "reactjs": "React",
    "node.js": "Node.js",
    "nodejs": "Node.js",
    "node js": "Node.js",
    "next.js": "Next.js",
    "nextjs": "Next.js",
    "vue": "Vue.js",
    "vue.js": "Vue.js",
    "vuejs": "Vue.js",
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "sql": "SQL",
    "mysql": "MySQL",
    "mongodb": "MongoDB",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "git": "Git",
    "github": "GitHub",
    "gitlab": "GitLab",
    "ci/cd": "CI/CD",
    "ci cd": "CI/CD",
    "ci / cd": "CI/CD",
    "aws": "AWS",
    "amazon web services": "AWS",
    "azure": "Azure",
    "microsoft azure": "Azure",
    "gcp": "Google Cloud",
    "google cloud": "Google Cloud",
    "google cloud platform": "Google Cloud",
    "spring boot": "Spring Boot",
    "asp.net": "ASP.NET",
    ".net": ".NET",
    ".net maui": ".NET MAUI",
    "android": "Android",
    "ios": "iOS",
    "rest": "REST",
    "rest api": "REST",
    "rest apis": "REST",
    "restful api": "REST",
    "restful apis": "REST",
    "graphql": "GraphQL",
    "junit": "JUnit",
    "testng": "TestNG",
    "selenium": "Selenium",
    "playwright": "Playwright",
    "matlab": "MATLAB",
    "flutter": "Flutter",
    "langchain": "LangChain",
    "azure ai foundry": "Azure AI Foundry",
    "rxjs": "RxJS",
    "rx.js": "RxJS",
    "tailwind": "Tailwind CSS",
    "tailwind css": "Tailwind CSS",
}

COMPOUND_TECHNOLOGIES = {
    "c#/.net": ["C#", ".NET"],
}

GENERAL_SKILL_NAMES = {
    "api", "apis", "api development", "automation testing", "automated testing",
    "software development", "software engineering", "web development", "mobile development",
}


def expand_technology_name(name: str) -> list[str]:
    compound_key = normalize(name).replace(" ", "")
    if compound_key in COMPOUND_TECHNOLOGIES:
        return list(COMPOUND_TECHNOLOGIES[compound_key])
    return [normalize_technology_name(name)]


def is_general_skill(name: str) -> bool:
    return normalize(name) in GENERAL_SKILL_NAMES


def normalize_technology_name(name: str) -> str:
    normalized_name = normalize(name)
    if normalized_name in TECHNOLOGY_NAMES:
        return TECHNOLOGY_NAMES[normalized_name]
    # Keep unknown names. A new library must not disappear from the result.
    return name.strip()
