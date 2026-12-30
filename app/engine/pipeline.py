from collections.abc import Callable
from dataclasses import dataclass

from app.agents.planner import plan
from app.agents.reader import Point, read
from app.agents.writer import write
from app.schemas import Paper
from app.sources.combine import search_all


@dataclass
class Step:
    run: Callable
    version: str = "1"  # bump when the prompt, schema or logic changes
    expand: Callable | None = None
    optional: bool = False
    uses_deps: bool = False


def spec(name, kind, data, deps=()):
    return {"name": name, "type": kind, "input": data, "deps": list(deps)}


def run_plan(data, deps):
    return plan(data["question"]).model_dump()


def after_plan(data, out):
    payload = {"question": data["question"], "queries": out["search_queries"]}
    return [spec("search", "search", payload, ["plan"])]


def run_search(data, deps):
    papers = search_all(data["queries"])
    if not papers:  # never save an empty result caused by an outage
        raise RuntimeError("No papers found")
    return {"papers": [p.model_dump() for p in papers]}


def after_search(data, out):
    question = data["question"]
    reads = [
        spec(f"read:{i}", "read", {"question": question, "paper": paper}, ["search"])
        for i, paper in enumerate(out["papers"])
    ]
    deps = ["plan", "search"] + [r["name"] for r in reads]
    return reads + [spec("write", "write", {"question": question}, deps)]


def run_read(data, deps):
    paper = Paper(**data["paper"])
    points: list[Point] = read(data["question"], paper)
    return {"title": paper.title, "url": paper.url, "points": [p.model_dump() for p in points]}


def run_write(data, deps):
    names = sorted((n for n in deps if n.startswith("read:")), key=lambda n: int(n[5:]))
    evidence, references = {}, []
    for name in names:
        source = deps[name]
        for point in source["points"]:
            key = f"E{len(evidence) + 1}"
            evidence[key] = point["claim"]
            references.append(
                f'- [{key}] "{point["quote"]}" ([{source["title"]}]({source["url"]}))'
            )
    if not evidence:
        raise RuntimeError("No evidence found")
    report = write(data["question"], deps["plan"]["sub_questions"], evidence)
    missing = len(deps["search"]["papers"]) - len(names)
    note = f"\n\n_Sources that could not be read: {missing}_" if missing else ""
    body = f"# {report.title}\n\n{report.body_markdown}{note}\n\n## Evidence\n"
    return {"markdown": body + "\n".join(references)}


STEPS = {
    "plan": Step(run_plan, expand=after_plan),
    "search": Step(run_search, expand=after_search),
    "read": Step(run_read, optional=True),
    "write": Step(run_write, version="2", uses_deps=True),
}


def root_tasks(question):
    return [spec("plan", "plan", {"question": question})]
