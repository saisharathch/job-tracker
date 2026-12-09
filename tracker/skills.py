"""Shared deterministic skill matching; no model calls or external services."""
import re


def tokens(text):
    return {x.strip().casefold() for x in (text or "").split(",") if x.strip()}


# The extractor reports coarse technology families for some hits. A resume
# mentioning a member of that family matches that bucket, not every technology.
FAMILIES = {
    "javascript": {"js", "javascript"},
    "typescript": {"ts", "typescript"},
    "react": {"reactjs", "react.js", "react"},
    "node.js": {"node", "nodejs", "node.js"},
    "spring": {"spring boot", "spring framework", "spring"},
    "vue": {"vue", "vuejs", "vue.js"},
    "angular": {"angular", "angularjs"},
    "next.js": {"next.js", "nextjs"},
    "nestjs": {"nestjs", "nest.js"},
    "express": {"express", "express.js", "expressjs"},
    "go": {"go", "golang"},
    "sql/db": {"sql/db", "sql", "postgresql", "postgres", "mysql", "mongodb", "redis"},
    "html/css": {"html/css", "html", "html5", "css", "css3", "sass", "scss", "tailwind", "tailwindcss", "tailwind css"},
    ".net/c#": {".net/c#", ".net", "dotnet", "c#", "asp.net"},
    "ruby/rails": {"ruby/rails", "ruby", "rails", "ruby on rails"},
    "apis": {"apis", "api", "rest api", "rest apis", "restful api", "restful apis", "graphql", "grpc", "microservices"},
}
_ALIASES = {alias: family for family, aliases in FAMILIES.items() for alias in aliases}


def canonical(value):
    key = " ".join(value.strip().casefold().split())
    return _ALIASES.get(key, key)


def skill_match(stack, skills):
    """Score core skill buckets once, ignoring optional (*) requirements.

    Return percentage, matched job labels and missing job labels.
    Without both resume and job evidence, leave the result unscored.
    """
    required = {}
    for label in sorted(tokens(stack)):
        if not label.endswith("*"):
            required.setdefault(canonical(label), label)
    resume = {canonical(skill) for skill in skills if skill.strip()}
    if not required or not resume:
        return None, set(), set()
    matched = {label for key, label in required.items() if key in resume}
    missing = set(required.values()) - matched
    return round(100 * len(matched) / len(required)), matched, missing


def role_key(value):
    key = re.sub(r"[-_\s]+", "", value.casefold())
    return {"fullstacksoftwareengineer": "fullstack", "frontendsoftwareengineer": "frontend", "backendsoftwareengineer": "backend", "frontenddeveloper": "frontend", "frontendengineer": "frontend",
            "backenddeveloper": "backend", "backendengineer": "backend",
            "fullstackdeveloper": "fullstack", "fullstackengineer": "fullstack"}.get(key, key)

