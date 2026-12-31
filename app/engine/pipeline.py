from collections.abc import Callable
from dataclasses import dataclass

from app.agents.critic import critique
from app.agents.planner import plan
from app.agents.reader import read
from app.agents.writer import write
from app.schemas import Paper
from app.sources.combine import search_all


@dataclass
class Step:
    run: Callable
    version: str = "3"
    expand: Callable | None = None
    optional: bool = False
    uses_deps: bool = False


def spec(name, kind, data, deps=()):
    return {"name": name, "type": kind, "input": data, "deps": list(deps)}


def reads_for(question, papers, prefix):
    return [
        spec(f"{prefix}:{i}", "read", {"question": question, "paper": p}, [])
        for i, p in enumerate(papers)
    ]


def run_plan(data, deps):
    return plan(data["question"]).model_dump()


def after_plan(data, out):
    payload = {"question": data["question"], "queries": out["search_queries"]}
    return [spec("search", "search", payload, ["plan"])]


def run_search(data, deps):
    papers = search_all(
        data["queries"],
        limit=data.get("limit", 8),
        question=data["question"],
        exclude=data.get("exclude", []),
    )
    if not papers:
        raise RuntimeError("No papers found")
    return {"papers": [p.model_dump() for p in papers]}


def after_search(data, out):
    question = data["question"]
    reads = reads_for(question, out["papers"], "read")
    names = [r["name"] for r in reads]
    seen = [p["url"] for p in out["papers"]]
    critic = spec("critic", "critic", {"question": question, "seen": seen}, ["plan"] + names)
    writer = spec("write", "write", {"question": question}, ["plan", "search", "critic"] + names)
    return reads + [critic, writer]


def evidence_points(deps):
    for name in sorted(n for n in deps if n.startswith("read")):
        for point in deps[name]["points"]:
            yield deps[name], point


def run_critic(data, deps):
    claims = [point["claim"] for _, point in evidence_points(deps)]
    return critique(data["question"], deps["plan"]["sub_questions"], claims).model_dump()


def after_critic(data, out):
    if not out["queries"]:
        return []
    payload = {
        "question": data["question"],
        "queries": out["queries"],
        "exclude": data["seen"],
        "limit": 4,
    }
    return [
        spec("gap_search", "gap_search", payload, ["critic"]),
        spec("write", "write", {"question": data["question"]}, ["gap_search"]),
    ]


def after_gap_search(data, out):
    reads = reads_for(data["question"], out["papers"], "read_gap")
    writer = spec("write", "write", {"question": data["question"]}, [r["name"] for r in reads])
    return reads + [writer]  # adds the new dependencies to the waiting write task


def run_read(data, deps):
    paper = Paper(**data["paper"])
    points = read(data["question"], paper)
    return {"title": paper.title, "url": paper.url, "points": [p.model_dump() for p in points]}


def run_write(data, deps):
    evidence, references = {}, []
    for source, point in evidence_points(deps):
        key = f"E{len(evidence) + 1}"
        evidence[key] = point["claim"]
        references.append(
            f'- [{key}] "{point["quote"]}" ([{source["title"]}]({source["url"]}), '
            f"{point['location']}, {point['level']})"
        )
    if not evidence:
        raise RuntimeError("No evidence found")
    conflicts = deps.get("critic", {}).get("conflicts", [])
    report = write(data["question"], deps["plan"]["sub_questions"], evidence, conflicts)
    body = f"# {report.title}\n\n{report.body_markdown}\n\n## Evidence\n"
    return {"markdown": body + "\n".join(references)}


STEPS = {
    "plan": Step(run_plan, expand=after_plan),
    "search": Step(run_search, expand=after_search),
    "read": Step(run_read, optional=True),
    "critic": Step(run_critic, expand=after_critic, optional=True, uses_deps=True),
    "gap_search": Step(run_search, expand=after_gap_search, optional=True),
    "write": Step(run_write, uses_deps=True),
}


def root_tasks(question):
    return [spec("plan", "plan", {"question": question})]
