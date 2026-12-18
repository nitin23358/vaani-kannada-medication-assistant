"""Transactional, session-isolated local audit records and private speech BLOBs."""
import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import (Column, ForeignKey, Integer, JSON, LargeBinary, MetaData, String,
                        Table, Text, create_engine, event, func, insert, select, update)
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

metadata = MetaData()
sessions = Table("sessions", metadata,
    Column("id", String(64), primary_key=True),
    Column("active", String(32)))
records = Table("records", metadata,
    Column("id", String(32), primary_key=True),
    Column("owner", String(64), ForeignKey("sessions.id"), nullable=False, index=True),
    Column("started", String, nullable=False),
    Column("original", Text, nullable=False),
    Column("result", Text))
clips = Table("clips", metadata,
    Column("record", String(32), ForeignKey("records.id"), primary_key=True),
    Column("purpose", String, primary_key=True),
    Column("text_hash", String(64), nullable=False),
    Column("audio_hash", String(64), nullable=False),
    Column("provider", String, nullable=False), Column("media", String, nullable=False),
    Column("data", LargeBinary, nullable=False))
prescription_pages = Table("prescription_pages", metadata,
    Column("owner", ForeignKey("sessions.id"), primary_key=True),
    Column("document", String(64), primary_key=True),
    Column("page", Integer, primary_key=True),
    Column("saved_at", String, nullable=False),
    Column("entries", JSON, nullable=False))
detected_issues = Table("detected_issues", metadata,
    Column("id", String(32), primary_key=True),
    Column("record", String(32), ForeignKey("records.id"), nullable=False, index=True),
    Column("owner", String(64), ForeignKey("sessions.id"), nullable=False, index=True),
    Column("created", String, nullable=False),
    Column("severity", String, nullable=False),
    Column("fields", String, nullable=False),
    Column("detail", Text, nullable=False),
    Column("resource", JSON, nullable=False))
benchmark_runs = Table("benchmark_runs", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("created", String, nullable=False),
    Column("suite", String, nullable=False),
    Column("fixture_sha256", String(64), nullable=False),
    Column("summary", JSON, nullable=False))

study_sessions = Table("study_sessions", metadata,
    Column("id", String(32), primary_key=True),
    Column("owner", String(64), nullable=False, index=True),
    Column("created", String, nullable=False),
    Column("arm", String, nullable=False),
    Column("practice", Integer, nullable=False),
    Column("plan", JSON, nullable=False))
study_responses = Table("study_responses", metadata,
    Column("session", String(32), ForeignKey("study_sessions.id"), primary_key=True),
    Column("kind", String, primary_key=True),
    Column("item", String, primary_key=True),
    Column("created", String, nullable=False),
    Column("payload", JSON, nullable=False),
    Column("score", JSON, nullable=False))


def database_url(directory: Path) -> str:
    """CM_DATABASE_URL (PostgreSQL) keeps data across restarts of a hosted deployment."""
    url = os.getenv("CM_DATABASE_URL", "").strip()
    if not url:
        return "sqlite:///" + str(directory.resolve() / "audit.sqlite3")
    # Hosted providers hand out postgres:// or postgresql:// URLs; use the psycopg 3 driver.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def upsert(conn, table):
    """INSERT with ON CONFLICT for the connection's database dialect."""
    return (postgres_insert if conn.dialect.name == "postgresql" else sqlite_insert)(table)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Store:
    def __init__(self, directory: Path):
        directory.mkdir(parents=True, exist_ok=True)
        url = database_url(directory)
        if url.startswith("sqlite"):
            self.engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 15})

            @event.listens_for(self.engine, "connect")
            def configure(connection, _):
                connection.execute("PRAGMA foreign_keys=ON")
                connection.execute("PRAGMA busy_timeout=15000")
        else:
            self.engine = create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5,
                                        pool_recycle=300)
        metadata.create_all(self.engine)


    def reserve(self, owner, record, original):
        with self.engine.begin() as conn:
            conn.execute(update(sessions).where(sessions.c.id == owner).values(active=record))
            conn.execute(insert(records).values(id=record, owner=owner, original=original,
                         started=datetime.now(timezone.utc).isoformat()))

    def current(self, owner, record):
        with self.engine.connect() as conn:
            return conn.scalar(select(sessions.c.active).where(sessions.c.id == owner)) == record

    def invalidate(self, owner, record):
        with self.engine.begin() as conn:
            result = conn.execute(update(sessions).where(
                sessions.c.id == owner, sessions.c.active == record).values(active=None))
            return result.rowcount == 1

    def finish(self, owner, item, assets):
        with self.engine.begin() as conn:
            # Acquire SQLite's writer lock before checking the active generation.
            matched = conn.execute(update(sessions).where(
                sessions.c.id == owner, sessions.c.active == item.id).values(active=item.id))
            active = matched.rowcount == 1
            if not active:
                item.audio_url = None
                if item.amr_guidance:
                    item.amr_guidance.pop("audio_url", None)
                item.audio_status = "Superseded by a newer submission"
            else:
                for asset in assets:
                    conn.execute(insert(clips).values(record=item.id, **asset))
            conn.execute(update(records).where(records.c.id == item.id, records.c.owner == owner)
                         .values(result=item.model_dump_json(by_alias=True)))
            issue = item.safety_result.detected_issue_fhir
            if issue:
                # Persist the FHIR DetectedIssue in its own audit table as well as in the record.
                conn.execute(insert(detected_issues).values(
                    id=item.id, record=item.id, owner=owner, resource=issue,
                    created=datetime.now(timezone.utc).isoformat(),
                    severity=issue.get("severity", "high"),
                    fields=",".join(sorted({str(m.get("field")) for m in item.safety_result.mismatches})),
                    detail=issue.get("detail", "")))
            return active

    def issues(self, owner, limit):
        with self.engine.connect() as conn:
            rows = conn.execute(select(detected_issues).where(detected_issues.c.owner == owner)
                .order_by(detected_issues.c.created.desc()).limit(limit)).mappings().all()
        return [dict(row) for row in rows]

    def log_benchmark(self, suite, summary):
        with self.engine.begin() as conn:
            conn.execute(insert(benchmark_runs).values(
                created=datetime.now(timezone.utc).isoformat(), suite=suite,
                fixture_sha256=summary["fixture_sha256"], summary={k: summary[k] for k in (
                    "total","controls","altered","recall","precision","false_alarm_rate","f1")
                    if k in summary}))

    def benchmark_history(self, limit):
        with self.engine.connect() as conn:
            rows = conn.execute(select(benchmark_runs).order_by(benchmark_runs.c.id.desc())
                                .limit(limit)).mappings().all()
        return [dict(row) for row in rows]

    def history(self, owner, limit):
        with self.engine.connect() as conn:
            return conn.execute(select(records.c.started, records.c.result, sessions.c.active)
                .join(sessions, records.c.owner == sessions.c.id)
                .where(records.c.owner == owner, records.c.result.is_not(None))
                .order_by(records.c.started.desc()).limit(limit)).mappings().all()

    def save_prescription_page(self, owner, document, page, entries):
        with self.engine.begin() as conn:
            statement = upsert(conn, prescription_pages).values(
                owner=owner, document=document, page=page, entries=entries,
                saved_at=datetime.now(timezone.utc).isoformat())
            conn.execute(statement.on_conflict_do_update(
                index_elements=["owner", "document", "page"],
                set_={"entries":statement.excluded.entries, "saved_at":statement.excluded.saved_at}))

    def saved_prescriptions(self, owner, limit):
        page = prescription_pages.c
        documents = (select(page.document, func.max(page.saved_at).label("last_saved"))
                     .where(page.owner == owner)
                     .group_by(page.document)
                     .order_by(func.max(page.saved_at).desc(), page.document)
                     .limit(limit).subquery())
        with self.engine.connect() as conn:
            rows = conn.execute(
                select(page.document, page.page, page.entries, documents.c.last_saved)
                .join(documents, page.document == documents.c.document)
                .where(page.owner == owner)
                .order_by(documents.c.last_saved.desc(), page.document, page.page)
            ).mappings().all()

        saved = {}
        for row in rows:
            document = saved.setdefault(row["document"], {
                "id":row["document"], "created_at":row["last_saved"], "pages":[]})
            document["pages"].append({"page":row["page"], "entries":row["entries"]})
        return list(saved.values())

    def get_clip(self, owner, key, purpose):
        with self.engine.connect() as conn:
            return conn.execute(select(clips, records.c.result)
                .join(records, clips.c.record == records.c.id)
                .join(sessions, records.c.owner == sessions.c.id)
                .where(records.c.owner == owner, sessions.c.active == key,
                       clips.c.record == key, clips.c.purpose == purpose)).mappings().first()

    def record_result(self, owner, record):
        with self.engine.connect() as conn:
            return conn.scalar(select(records.c.result).where(
                records.c.id == record, records.c.owner == owner))

    def create_study_session(self, owner, session_id, arm, practice, plan):
        with self.engine.begin() as conn:
            conn.execute(insert(study_sessions).values(
                id=session_id, owner=owner, arm=arm, practice=int(practice), plan=plan,
                created=datetime.now(timezone.utc).isoformat()))

    def study_session(self, owner, session_id):
        with self.engine.connect() as conn:
            row = conn.execute(select(study_sessions).where(
                study_sessions.c.id == session_id, study_sessions.c.owner == owner)).mappings().first()
        return dict(row) if row else None

    def save_study_response(self, session_id, kind, item, payload, score):
        """First answer wins: a participant cannot revise after seeing later material."""
        with self.engine.begin() as conn:
            statement = upsert(conn, study_responses).values(
                session=session_id, kind=kind, item=item, payload=payload, score=score,
                created=datetime.now(timezone.utc).isoformat()).on_conflict_do_nothing()
            # RETURNING is reliable on both SQLite and PostgreSQL; rowcount is not.
            return conn.execute(statement.returning(study_responses.c.item)).first() is not None

    def study_data(self, owner):
        with self.engine.connect() as conn:
            sessions_ = [dict(r) for r in conn.execute(select(study_sessions).where(
                study_sessions.c.owner == owner)).mappings()]
            ids = [s["id"] for s in sessions_]
            responses = [dict(r) for r in conn.execute(select(study_responses).where(
                study_responses.c.session.in_(ids))).mappings()] if ids else []
        for s in sessions_:
            s["practice"] = bool(s["practice"])
        return sessions_, responses
