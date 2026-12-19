"""Session-scoped snapshots of host incidents, independent of the live alert list."""
from datetime import datetime, timezone
import logging
from uuid import uuid4

from sqlalchemy import Column, DateTime, JSON, MetaData, String, Table, create_engine, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError

metadata = MetaData()
records = Table("monitor_incidents", metadata,
                Column("key", String(64), primary_key=True),
                Column("updated", DateTime(timezone=True), nullable=False, index=True),
                Column("incident", JSON, nullable=False))


class Archive:
    def __init__(self, url):
        self.session = uuid4().hex
        self.last = {}
        self.state = "Connecting"
        self.db = create_engine(url, pool_pre_ping=True, hide_parameters=True,
                                connect_args={"connect_timeout": 4} if url.startswith("postgresql") else {})
        self.insert = pg_insert if self.db.dialect.name == "postgresql" else sqlite_insert

    def save(self, items):
        if self.state != "Connected":
            metadata.create_all(self.db)
        current = {f"{self.session}-{i['id']}": dict(i, timeline=list(i["timeline"])) for i in items}
        changes = [(k, v) for k, v in current.items() if self.last.get(k) != v]
        if changes:
            with self.db.begin() as conn:
                for key, item in changes:
                    values = dict(updated=datetime.now(timezone.utc), incident=item)
                    stmt = self.insert(records).values(key=key, **values)
                    conn.execute(stmt.on_conflict_do_update(index_elements=["key"], set_=values))
        self.last = current
        self.state = "Connected"

    def recent(self, limit=100):
        with self.db.connect() as conn:
            return [dict(r) for r in conn.execute(select(records).order_by(
                records.c.updated.desc()).limit(limit)).mappings()]

    def run(self, host):
        while True:
            stopping = host.stop.is_set()
            try:
                self.save(host.incident_list())
            except SQLAlchemyError:
                if self.state != "Unavailable":
                    logging.warning("Incident archive unavailable. Check database connectivity.")
                self.state = "Unavailable"
            if stopping:
                break
            host.stop.wait(5)
        self.db.dispose()
