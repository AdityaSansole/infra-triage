import os
from datetime import datetime, timezone
import pandas as pd
from fastapi import FastAPI, Query, Depends
from triage.access import Guard, setting
from pydantic import BaseModel, Field, field_validator, ConfigDict
from sqlalchemy import create_engine, MetaData, Table, Column, Integer, String, JSON, select
from triage.data import samples
from triage.engine import clean, diagnose, partial_review

guard = Guard(setting("TRIAGE_API_TOKEN"))
app = FastAPI(title="Infra Triage", dependencies=[Depends(guard)])
db = create_engine(os.getenv("DATABASE_URL", "sqlite:///triage.db"))
schema = MetaData()
cases = Table("cases", schema, Column("id", Integer, primary_key=True),
              Column("created_utc", String, nullable=False), Column("evidence", JSON, nullable=False),
              Column("result", JSON, nullable=False))
schema.create_all(db)


class Details(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    pod_phase: str | None = Field(default=None, max_length=64)
    disk_free_bytes: int | None = Field(default=None, ge=0)
    failed_services: list[str] | None = Field(default=None, max_length=256)
    metric_notes: list[str] | None = Field(default=None, max_length=32)

    @field_validator("failed_services", "metric_notes")
    @classmethod
    def mask_entries(cls, entries):
        return [clean(entry) for entry in entries] if entries is not None else None

    @field_validator("pod_phase")
    @classmethod
    def mask_phase(cls, phase):
        return clean(phase) if phase else phase


class Snapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    source: str = Field(default="manual", min_length=1, max_length=120)
    message: str = Field(min_length=1, max_length=4096)
    cpu: float | None = Field(ge=0, le=100)
    memory: float | None = Field(ge=0, le=100)
    disk: float | None = Field(ge=0, le=100)
    restarts: int = Field(ge=0, le=1000000)
    details: Details | None = None

    @field_validator("message", "source")
    @classmethod
    def sanitize(cls, value):
        return clean(value)


@app.get("/history")
def history(limit: int = Query(200, ge=1, le=1000)):
    with db.connect() as conn:
        return [dict(r) for r in conn.execute(select(cases).order_by(cases.c.id.desc()).limit(limit)).mappings()]


@app.post("/triage")
def triage(item: Snapshot, generate: bool = False):
    evidence = item.model_dump(exclude={"details"})
    if item.details is not None:
        evidence["details"] = item.details.model_dump(exclude_none=True)
    missing = [name for name in ("cpu", "memory", "disk") if evidence[name] is None]
    if missing:
        result = partial_review(item.message, missing)
    else:
        result = diagnose(pd.DataFrame([evidence]), generate)
    record = dict(created_utc=datetime.now(timezone.utc).isoformat(), evidence=evidence, result=result)
    with db.begin() as conn:
        uid = conn.execute(cases.insert().values(**record)).inserted_primary_key[0]
    return dict(id=uid, **record)


@app.post("/demo")
def demo():
    rows = samples(n=2).drop(columns="label")
    return [triage(Snapshot(source="synthetic", **r))["id"] for r in rows.to_dict("records")]
