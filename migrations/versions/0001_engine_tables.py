"""engine tables

Revision ID: 0001
Revises:
Create Date: 2026-12-30 14:24:58.281244

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers used by Alembic.
revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


SQL = """
CREATE TABLE runs (
  id bigserial PRIMARY KEY,
  question text NOT NULL,
  status text NOT NULL DEFAULT 'running'
    CHECK (status IN ('running','done','failed','cancelled')),
  max_calls int NOT NULL DEFAULT 40,
  max_tokens int NOT NULL DEFAULT 150000,
  calls_used int NOT NULL DEFAULT 0,
  tokens_used int NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE artifacts (
  key text PRIMARY KEY,
  output jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE tasks (
  id bigserial PRIMARY KEY,
  run_id bigint NOT NULL REFERENCES runs ON DELETE CASCADE,
  name text NOT NULL,
  type text NOT NULL,
  input jsonb NOT NULL,
  status text NOT NULL DEFAULT 'blocked'
    CHECK (status IN ('blocked','ready','running','done','failed')),
  attempts int NOT NULL DEFAULT 0,
  max_attempts int NOT NULL DEFAULT 4,
  available_at timestamptz NOT NULL DEFAULT now(),
  lease_owner text,
  lease_until timestamptz,
  artifact_key text REFERENCES artifacts,
  error text,
  UNIQUE (run_id, name)
);

CREATE INDEX tasks_claim ON tasks (status, available_at);

CREATE TABLE task_deps (
  task_id bigint REFERENCES tasks ON DELETE CASCADE,
  depends_on bigint REFERENCES tasks ON DELETE CASCADE,
  PRIMARY KEY (task_id, depends_on)
);

CREATE TABLE llm_calls (
  id bigserial PRIMARY KEY,
  run_id bigint REFERENCES runs ON DELETE CASCADE,
  task_id bigint,
  provider text,
  tokens_in int,
  tokens_out int,
  latency_ms int,
  outcome text,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE events (
  id bigserial PRIMARY KEY,
  run_id bigint REFERENCES runs ON DELETE CASCADE,
  task_id bigint,
  type text NOT NULL,
  detail text,
  created_at timestamptz NOT NULL DEFAULT now()
);
"""


def upgrade():
    for statement in SQL.split(";"):
        if statement.strip():
            op.execute(statement)


def downgrade():
    op.execute("DROP TABLE events, llm_calls, task_deps, tasks, artifacts, runs")
