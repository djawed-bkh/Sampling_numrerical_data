import asyncio
import csv
import logging
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Any
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from sqlalchemy.exc import SQLAlchemyError

from .data import EXAMPLES, MAX_BYTES, list_tables, numbers, read_delimited, read_table
from .models import CONSTRAINED, Run
from .sampler import METHODS

app = FastAPI(title="Interval sampling", version="1")
EXAMPLE_ROOT = Path(os.getenv("SAMPLER_EXAMPLES", "examples"))
TTL = 900
TIMEOUT = float(os.getenv("SAMPLER_TIMEOUT", "45"))
MAX_JOBS = 12
MAX_ACTIVE = 4
MAX_COVERAGE_ENTRIES = 200_000
logger = logging.getLogger(__name__)


@dataclass
class Dataset:
    names: list[str]
    rows: list[list[str]]
    expires: float = field(default_factory=lambda: time.monotonic() + TTL)


@dataclass
class Job:
    status: str = "queued"
    result: dict[str, Any] | None = None
    error: str | None = None
    expires: float = field(default_factory=lambda: time.monotonic() + TTL)
    task: asyncio.Task[None] | None = None


datasets: dict[str, Dataset] = {}
jobs: dict[str, Job] = {}
worker = asyncio.Semaphore(1)


def prune() -> None:
    now = time.monotonic()
    for key in [key for key, dataset in datasets.items() if dataset.expires <= now]:
        del datasets[key]
    for key in [
        key
        for key, job in jobs.items()
        if job.expires <= now and job.status not in {"queued", "running"}
    ]:
        del jobs[key]


def store(names: list[str], rows: list[list[str]]) -> dict[str, Any]:
    prune()
    if len(datasets) >= MAX_JOBS:
        raise HTTPException(429, "Dataset capacity reached")
    key = uuid4().hex
    datasets[key] = Dataset(names, rows)
    return {"id": key, "columns": names, "rows": len(rows)}


async def upload(file: UploadFile) -> bytes:
    try:
        content = await file.read(MAX_BYTES + 1)
    finally:
        await file.close()
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "File exceeds 5 MiB")
    return content


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/datasets/csv")
async def csv_dataset(
    file: Annotated[UploadFile, File()],
    delimiter: Annotated[str, Form()] = ",",
) -> dict[str, Any]:
    if delimiter not in {",", ";", "\t"}:
        raise HTTPException(422, "Unsupported delimiter")
    try:
        content = await upload(file)
        return store(*await asyncio.to_thread(read_delimited, content, delimiter))
    except (ValueError, csv.Error) as error:
        raise HTTPException(422, str(error)) from error


@app.get("/examples")
def examples() -> list[str]:
    return [name for name, file in EXAMPLES.items() if (EXAMPLE_ROOT / file).is_file()]


@app.post("/datasets/examples/{name}")
async def example_dataset(name: str) -> dict[str, Any]:
    file = EXAMPLES.get(name)
    if not file or not (EXAMPLE_ROOT / file).is_file():
        raise HTTPException(404, "Example unavailable")
    return store(*read_delimited((EXAMPLE_ROOT / file).read_bytes(), "\t"))


@app.post("/sql/tables")
async def sql_tables(file: Annotated[UploadFile | None, File()] = None) -> list[str]:
    return await sql_operation(file, None)


@app.post("/datasets/sql")
async def sql_dataset(
    table: Annotated[str, Form()],
    file: Annotated[UploadFile | None, File()] = None,
) -> dict[str, Any]:
    names, rows = await sql_operation(file, table)
    return store(names, rows)


async def sql_operation(file: UploadFile | None, table: str | None) -> Any:
    try:
        content = await upload(file) if file else None
        if content is not None and not content.startswith(b"SQLite format 3\x00"):
            raise ValueError("Invalid SQLite file")

        def query() -> Any:
            with TemporaryDirectory() as directory:
                path = None
                if content is not None:
                    path = Path(directory) / "data.sqlite"
                    path.write_bytes(content)
                return list_tables(path) if table is None else read_table(path, table)

        return await asyncio.to_thread(query)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except SQLAlchemyError as error:
        raise HTTPException(422, "The database or selected table could not be read") from error


@app.post("/datasets/{key}/jobs", status_code=202)
async def schedule(key: str, run: Run) -> dict[str, str]:
    prune()
    dataset = datasets.get(key)
    if dataset is None:
        raise HTTPException(404, "Dataset unavailable or expired")
    if len(set(run.methods)) != len(run.methods):
        raise HTTPException(422, "Duplicate methods")
    if run.constraints and (
        not any(method in CONSTRAINED for method in run.methods)
        or any(constraint.attribute not in run.attributes for constraint in run.constraints)
    ):
        raise HTTPException(422, "Constraints require a compatible method and selected attributes")
    try:
        values = numbers(dataset.names, dataset.rows, run.attributes)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    if len(values) * run.sample_count * len(run.methods) > MAX_COVERAGE_ENTRIES:
        raise HTTPException(422, "Reduce the number of rows, samples, or methods")
    if (
        len(jobs) >= MAX_JOBS
        or sum(job.status in {"queued", "running"} for job in jobs.values()) >= MAX_ACTIVE
    ):
        raise HTTPException(429, "Job capacity reached")
    job = Job()
    job_key = uuid4().hex
    jobs[job_key] = job
    job.task = asyncio.create_task(execute(job, run, values))
    return {"id": job_key, "status": job.status}


@app.get("/jobs/{key}")
async def status(key: str) -> dict[str, Any]:
    prune()
    job = jobs.get(key)
    if job is None:
        raise HTTPException(404, "Job unavailable or expired")
    return {"status": job.status, "result": job.result, "error": job.error}


async def execute(job: Job, run: Run, rows: list[list[float]]) -> None:
    async with worker:
        job.status = "running"
        try:
            job.result = await asyncio.wait_for(sample(run, rows), TIMEOUT)
            job.status = "succeeded"
        except TimeoutError:
            job.error = "Sampling exceeded the time limit"
            job.status = "timed_out"
        except ValueError as error:
            job.error = str(error)
            job.status = "failed"
        except Exception:
            logger.exception("Sampling job failed")
            job.error = "Sampling failed"
            job.status = "failed"
        finally:
            job.expires = time.monotonic() + TTL


async def sample(run: Run, rows: list[list[float]]) -> dict[str, Any]:
    lows = [min(column) for column in zip(*rows)]
    widths = [max(column) - low for low, column in zip(lows, zip(*rows))]
    if max(widths) == float("inf"):
        raise ValueError("An attribute range is too large")
    settings = run.model_copy(deep=True)
    originals: list[dict[float, float]] = [{} for _ in lows]
    if run.normalize:
        transformed = []
        for row in rows:
            output = []
            for index, value in enumerate(row):
                scaled = (value - lows[index]) / (widths[index] or 1)
                if scaled in originals[index] and originals[index][scaled] != value:
                    raise ValueError("Normalization collapses distinct numeric values")
                originals[index][scaled] = value
                output.append(scaled)
            transformed.append(output)
        for constraint_index, constraint in enumerate(settings.constraints):
            index = run.attributes.index(constraint.attribute)
            constraint.value = (constraint.value - lows[index]) / (widths[index] or 1)
            if (
                constraint.value in originals[index]
                and originals[index][constraint.value] != run.constraints[constraint_index].value
            ):
                raise ValueError("Normalization rounds a constraint onto an observed value")
            if not abs(constraint.value) < float("inf"):
                raise ValueError("Normalized constraint is outside the supported numeric range")
    else:
        transformed = rows

    results = {}
    with TemporaryDirectory() as directory:
        path = Path(directory) / "data.tsv"
        with path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file, delimiter="\t", quoting=csv.QUOTE_NONE, quotechar=None)
            writer.writerow(run.attributes)
            writer.writerows(transformed)
        for method in run.methods:
            try:
                result = await METHODS[method].sample(path, settings, TIMEOUT)
            except ValueError as error:
                if len(run.methods) == 1:
                    raise
                results[method] = {"error": str(error)}
                continue
            if run.normalize:
                for pattern in result["patterns"]:
                    pattern["bounds"] = [
                        originals[index // 2][value]
                        for index, value in enumerate(pattern["bounds"])
                    ]
            results[method] = result
    return {
        "attributes": run.attributes,
        "seed": run.seed,
        "normalized": run.normalize,
        "methods": results,
        "rows": rows,
    }
