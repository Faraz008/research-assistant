import argparse

from app.engine import store
from app.engine.db import connect
from app.engine.pipeline import root_tasks

parser = argparse.ArgumentParser()
parser.add_argument("command", choices=["start", "status", "resume", "cancel", "report"])
parser.add_argument("value", help="question for start, otherwise the run id")
parser.add_argument("--extra-calls", type=int, default=0)
args = parser.parse_args()

if args.command == "start":
    print("Run", store.create_run(args.value, root_tasks(args.value)))
elif args.command == "resume":
    print("Resumed" if store.resume(int(args.value), args.extra_calls) else "Nothing to resume")
elif args.command == "cancel":
    store.cancel(int(args.value))
else:
    with connect() as conn:
        run_id = int(args.value)
        if args.command == "status":
            print(conn.execute("SELECT * FROM runs WHERE id=%s", (run_id,)).fetchone())
            for row in conn.execute(
                "SELECT name, status, attempts, error FROM tasks WHERE run_id=%s ORDER BY id",
                (run_id,),
            ):
                print(row)
        else:
            row = conn.execute(
                "SELECT a.output FROM tasks t JOIN artifacts a ON a.key=t.artifact_key "
                "WHERE t.run_id=%s AND t.name='write'",
                (run_id,),
            ).fetchone()
            print(row["output"]["markdown"] if row else "No report yet")
