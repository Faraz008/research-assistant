import argparse
import json
import time
from pathlib import Path

from app.agents.planner import plan
from app.agents.reader import read
from app.agents.writer import Report, write
from app.providers.llm import CALL_LOG, ask
from app.sources.combine import search_all


def multi_agent(question: str) -> str:
    research_plan = plan(question)

    papers = search_all(research_plan.search_queries)

    evidence = {}
    references = []

    for paper in papers:
        print("Reading:", paper.title)

        for point in read(question, paper):
            key = f"E{len(evidence) + 1}"

            evidence[key] = point.claim

            references.append(f'- [{key}] "{point.quote}" ([{paper.title}]({paper.url}))')

    if not evidence:
        raise SystemExit("No evidence found. Try a more specific question.")

    report = write(
        question,
        research_plan.sub_questions,
        evidence,
    )

    return f"# {report.title}\n\n{report.body_markdown}\n\n## Evidence\n" + "\n".join(references)


def single_prompt(question: str) -> str:
    report = ask(
        "Write a literature review of at most 500 words with references. Reply in JSON.",
        question,
        Report,
    )

    return f"# {report.title}\n\n{report.body_markdown}"


def main():
    parser = argparse.ArgumentParser(description="Run research assistant baselines.")

    parser.add_argument(
        "question",
        help="Research question to investigate.",
    )

    parser.add_argument(
        "--single",
        action="store_true",
        help="Run the single-prompt baseline instead of multi-agent.",
    )

    args = parser.parse_args()

    mode = "single" if args.single else "multi"

    start = time.time()

    CALL_LOG.clear()

    print(f"Running {mode} baseline...")
    print(f"Question: {args.question}\n")

    try:
        if mode == "single":
            text = single_prompt(args.question)
        else:
            text = multi_agent(args.question)

    except Exception as exc:
        raise SystemExit(f"\nBaseline failed: {type(exc).__name__}: {exc}") from exc

    folder = Path("reports")
    folder.mkdir(exist_ok=True)

    name = f"{mode}-{int(start)}"

    (folder / f"{name}.md").write_text(
        text,
        encoding="utf-8",
    )

    stats = {
        "question": args.question,
        "mode": mode,
        "seconds": round(time.time() - start, 2),
        "calls": CALL_LOG,
    }

    (folder / f"{name}.json").write_text(
        json.dumps(stats, indent=2),
        encoding="utf-8",
    )

    print(f"\nSaved reports/{name}.md")
    print(f"Saved reports/{name}.json")


if __name__ == "__main__":
    main()
