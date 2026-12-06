"""Local REST API and the web UI. Binds to 127.0.0.1 by default; nothing leaves the machine."""

from __future__ import annotations

import json
import shutil
import tempfile
import time
import zipfile
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from tinyml import __version__
from tinyml.catalog import get_catalog
from tinyml.config import (
    JEV_STAND_INS,
    LLM_PROVIDERS,
    AssistantSettings,
    Settings,
    is_pinned,
    load_settings,
    ui_dir,
)
from tinyml.contracts import ProblemSpec
from tinyml.datasets import synthetic
from tinyml.decide import assist
from tinyml.decide.guards import unverified_numbers
from tinyml.decide.providers import ClaudeCodeProvider, ProviderUnavailable, ai_status_report, text_provider
from tinyml.packaging.package import essentials_zip, package_files, read_package_file
from tinyml.pipeline import review, stages
from tinyml.pipeline.jobs import JobConflict, JobRunner
from tinyml.pipeline.measure import build_signature
from tinyml.ranking.score import pre_filter
from tinyml.recipes import load_recipes
from tinyml.store import get_store, project_dir
from tinyml.toolchains import doctor

runner: JobRunner | None = None
TESTABLE_TTL_S = 60.0
_testable: tuple[float, dict[str, str | None]] = (0.0, {})


@asynccontextmanager
async def lifespan(app: FastAPI):
    global runner
    runner = JobRunner(get_store())
    runner.resume()
    yield


app = FastAPI(
    title="TarangML",
    version=__version__,
    lifespan=lifespan,
    description=(
        "Local API for TarangML. Every number comes from code. Under **AI**, Jev picks from fixed options with a "
        "confidence and the LLM only writes text (a follow-up question, an explanation, an answer); everything "
        "works with the assistant off. API keys are read from environment variables or ~/.tinyml/secrets.toml "
        "and are never accepted or returned here."
    ),
    openapi_tags=[
        {"name": "AI", "description": "Assistant status, the decision log, follow-up replies, explanations, "
                                      "questions, override statistics and evaluation."},
        {"name": "Projects", "description": "Requirements, data upload and column roles."},
        {"name": "Jobs", "description": "Long-running training, ranking and builds."},
        {"name": "Reviews", "description": "Approval gates between steps."},
        {"name": "Builds", "description": "Signed packages and their files."},
        {"name": "Catalog", "description": "Chips, vendors and recipes."},
        {"name": "System", "description": "Health, toolchain doctor and settings."},
    ],
)


def _store():
    return get_store()


def _project(project_id: str) -> dict[str, Any]:
    project = _store().project(project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    return project


def _stage(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except stages.StageError as exc:
        raise HTTPException(400, str(exc)) from exc
    except (KeyError, ValueError) as exc:
        raise HTTPException(400, str(exc).strip("'\"")) from exc


# ---------------------------------------------------------------------------------------- system
@app.get("/api/health", tags=["System"])
def health() -> dict[str, Any]:
    return {"ok": True, "version": __version__}


@app.get("/api/doctor", tags=["System"])
def get_doctor() -> dict[str, Any]:
    return doctor.report()


class SettingsBody(BaseModel):
    """API keys are not accepted here: they come from env vars or ~/.tinyml/secrets.toml only."""

    provider: str | None = None
    claude_command: str | None = None
    claude_model: str | None = None
    jev_enabled: bool | None = None
    jev_base_url: str | None = None
    jev_model: str | None = None
    jev_timeout_s: float | None = None
    anthropic_models: dict[str, str] | None = None
    gemini_models: dict[str, str] | None = None
    jev_stand_in: str | None = None
    llm_as_chooser: bool | None = None
    review_gates: bool | None = None


@app.get("/api/settings", tags=["System"])
def get_settings() -> dict[str, Any]:
    return asdict(load_settings())


@app.put("/api/settings", tags=["System"])
def put_settings(body: SettingsBody) -> dict[str, Any]:
    settings = load_settings()
    assistant = asdict(settings.assistant)
    if body.provider is not None:
        if body.provider not in LLM_PROVIDERS:
            raise HTTPException(400, f"provider must be one of {', '.join(LLM_PROVIDERS)}")
        assistant["provider"] = body.provider
    if body.jev_model is not None:
        if body.jev_model and not is_pinned(body.jev_model):
            raise HTTPException(400, "jev_model must be a pinned version such as 'jev-1.14', not an alias like 'latest'")
        assistant["jev_model"] = body.jev_model
    if body.jev_base_url is not None:
        if body.jev_base_url and not body.jev_base_url.startswith("https://"):
            raise HTTPException(400, "jev_base_url must start with https://")
        assistant["jev_base_url"] = body.jev_base_url
    if body.jev_enabled is not None:
        assistant["jev_enabled"] = body.jev_enabled
    if body.jev_timeout_s is not None:
        if not 0.5 <= body.jev_timeout_s <= 60:
            raise HTTPException(400, "jev_timeout_s must be between 0.5 and 60")
        assistant["jev_timeout_s"] = body.jev_timeout_s
    for field_name in ("anthropic_models", "gemini_models"):
        models = getattr(body, field_name)
        if models is None:
            continue
        unknown = set(models) - set(assistant[field_name])
        if unknown:
            raise HTTPException(400, f"unknown model tasks: {', '.join(sorted(unknown))}")
        floating = [m for m in models.values() if not is_pinned(m)]
        if floating:
            raise HTTPException(400, f"model ids must be pinned, not aliases: {', '.join(floating)}")
        assistant[field_name] = {**assistant[field_name], **models}
    if body.jev_stand_in is not None:
        if body.jev_stand_in not in JEV_STAND_INS:
            raise HTTPException(400, "jev_stand_in must be '' or 'gemini'")
        assistant["jev_stand_in"] = body.jev_stand_in
    if body.llm_as_chooser is not None:
        assistant["llm_as_chooser"] = body.llm_as_chooser
    if body.claude_command:
        assistant["claude_command"] = body.claude_command
    if body.claude_model is not None:
        assistant["claude_model"] = body.claude_model or None
    rest = asdict(settings)
    if body.review_gates is not None:
        rest["review_gates"] = body.review_gates
    new = Settings(**{**rest, "assistant": AssistantSettings(**assistant)})
    new.save()
    return asdict(new)


@app.get("/api/ai/status", tags=["AI"])
def ai_status() -> dict[str, Any]:
    """Is the AI on? Never returns a key, only whether one is present."""
    return ai_status_report(load_settings().assistant)


# ---------------------------------------------------------------------------------------- catalog API
def _testable_here() -> dict[str, str | None]:
    """chip id -> None when this computer can build and emulate it, else why not (cached for a minute)."""
    global _testable
    stamp, cached = _testable
    if time.time() - stamp < TESTABLE_TTL_S and cached:
        return cached
    result = {}
    for chip in get_catalog().chips:
        signature, why = build_signature(chip)
        result[chip.id] = None if signature else why
    _testable = (time.time(), result)
    return result


@app.get("/api/catalog", tags=["Catalog"])
def catalog() -> dict[str, Any]:
    """Vendors, cores and chips in one call, with whether each chip can be tested on this computer."""
    cat = get_catalog()
    testable = _testable_here()
    chips = []
    for chip in cat.chips:
        core = cat.cores[chip.core]
        chips.append({**chip.model_dump(), "name": chip.name, "core_description": core.description,
                      "has_fpu": core.fpu != "none", "testable": testable.get(chip.id) is None,
                      "not_testable_reason": testable.get(chip.id)})
    vendors = [{**v.model_dump(), "chips": sum(1 for c in cat.chips if c.vendor == v.id)} for v in cat.vendors]
    return {"info": cat.info.model_dump(), "vendors": vendors, "chips": chips}


@app.get("/api/vendors", tags=["Catalog"])
def vendors() -> list[dict[str, Any]]:
    return [v.model_dump() for v in get_catalog().vendors]


@app.get("/api/vendors/{vendor_id}/chips", tags=["Catalog"])
def vendor_chips(vendor_id: str) -> list[dict[str, Any]]:
    return [c.model_dump() for c in get_catalog().query(vendor=vendor_id)]


@app.get("/api/chips", tags=["Catalog"])
def chips(radio: str | None = None, max_price: float | None = None, vendor: str | None = None,
          fpu: bool | None = None) -> list[dict[str, Any]]:
    return [c.model_dump() for c in get_catalog().query(vendor=vendor, radio=radio, max_price=max_price, fpu=fpu)]


@app.get("/api/chips/{chip_id}", tags=["Catalog"])
def chip(chip_id: str) -> dict[str, Any]:
    try:
        return get_catalog().chip(chip_id).model_dump()
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


class ChipCheckBody(BaseModel):
    spec: dict[str, Any]


@app.post("/api/chips/check", tags=["Catalog"])
def chips_check(body: ChipCheckBody) -> dict[str, str | None]:
    """For a draft of the requirements: chip id -> why it would be left out before building, or None."""
    try:
        spec = ProblemSpec(**body.spec)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {c.id: pre_filter(c, spec) for c in get_catalog().chips}


@app.get("/api/recipes", tags=["Catalog"])
def recipes() -> list[dict[str, Any]]:
    return [r.model_dump() for r in load_recipes().values()]


# ---------------------------------------------------------------------------------------- projects
class DescribeBody(BaseModel):
    description: str
    name: str | None = None
    vendor: str | None = None


@app.get("/api/projects", tags=["Projects"])
def list_projects() -> list[dict[str, Any]]:
    return _store().projects()


@app.post("/api/projects", tags=["Projects"])
def create_project(body: DescribeBody) -> dict[str, Any]:
    if not body.description.strip():
        raise HTTPException(400, "Describe what the device should detect")
    return stages.describe(_store(), body.description, body.name, body.vendor)


@app.get("/api/projects/{project_id}", tags=["Projects"])
def get_project(project_id: str) -> dict[str, Any]:
    store = _store()
    project = _project(project_id)
    dataset = store.latest_dataset(project_id)
    training_path = project_dir(project_id, "models") / "training.json"
    preview_path = project_dir(project_id, "data") / "preview.json"
    latest: dict[tuple[str, str], dict[str, Any]] = {}
    for d in store.decisions(project_id):  # newest first
        latest.setdefault((d["decision_type"], d["decision_key"]), d)
    pending = [d for d in latest.values() if d["final_choice"] is None]
    return {
        "preview": json.loads(preview_path.read_text()) if preview_path.exists() else None,
        "pending_decisions": pending,
        "project": project,
        "chip_ids": project.get("chip_ids") or [],
        "dataset": dataset,
        "candidates": store.candidates(project_id),
        "training": json.loads(training_path.read_text()) if training_path.exists() else None,
        "chip_results": store.chip_results(project_id),
        "builds": store.builds(project_id),
        "jobs": store.jobs(project_id)[:10],
        "active_job": store.active_job(project_id),
        "reviews": review.cards(store, project_id),
        "review_gates": load_settings().review_gates,
    }


@app.patch("/api/projects/{project_id}/spec", tags=["Projects"])
def patch_spec(project_id: str, changes: dict[str, Any]) -> dict[str, Any]:
    _project(project_id)
    return _stage(stages.update_spec, _store(), project_id, changes).model_dump()


class ChipsBody(BaseModel):
    chip_ids: list[str]


@app.put("/api/projects/{project_id}/chips", tags=["Projects"])
def put_chips(project_id: str, body: ChipsBody) -> dict[str, Any]:
    _project(project_id)
    return {"chip_ids": _stage(stages.set_chip_shortlist, _store(), project_id, body.chip_ids)}


@app.post("/api/projects/{project_id}/datasets", tags=["Projects"])
async def upload(project_id: str, files: list[UploadFile] = File(...),
                 sample_rate_hz: float | None = Form(None)) -> dict[str, Any]:
    _project(project_id)
    tmp = Path(tempfile.mkdtemp(prefix="tinyml-upload-"))
    paths = []
    try:
        for upload_file in files:
            name = Path(upload_file.filename or "data.csv").name
            if not name.lower().endswith(".csv"):
                raise HTTPException(400, f"{name} is not a CSV file")
            dest = tmp / name
            with dest.open("wb") as fh:
                shutil.copyfileobj(upload_file.file, fh)
            paths.append(dest)
        return _stage(stages.ingest, _store(), project_id, paths, sample_rate_hz)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


class DemoBody(BaseModel):
    dataset: str


@app.post("/api/projects/{project_id}/demo-data", tags=["Projects"])
def demo_data(project_id: str, body: DemoBody) -> dict[str, Any]:
    _project(project_id)
    if body.dataset not in synthetic.GENERATORS:
        raise HTTPException(400, f"unknown demo dataset; choose from {list(synthetic.GENERATORS)}")
    folder = Path(tempfile.mkdtemp(prefix="tinyml-demo-"))
    path = synthetic.GENERATORS[body.dataset](folder / f"{body.dataset}_demo.csv")
    try:
        return _stage(stages.ingest, _store(), project_id, [path])
    finally:
        shutil.rmtree(folder, ignore_errors=True)


class RolesBody(BaseModel):
    roles: dict[str, str]
    normal_label: str | None = None
    sample_rate_hz: float | None = None


@app.put("/api/projects/{project_id}/datasets/roles", tags=["Projects"])
def put_roles(project_id: str, body: RolesBody) -> dict[str, Any]:
    _project(project_id)
    return _stage(stages.update_roles, _store(), project_id, body.roles, body.normal_label, body.sample_rate_hz)


# ---------------------------------------------------------------------------------------- jobs
class RankBody(BaseModel):
    chips: list[str] | None = None


class BuildBody(BaseModel):
    chip_id: str


def _runner() -> JobRunner:
    assert runner is not None
    return runner


def _submit(kind: str, project_id: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    blocked = review.gate(_store(), project_id, kind)
    if blocked:
        raise HTTPException(409, blocked)
    try:
        return _runner().submit(kind, project_id, params)
    except JobConflict as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/projects/{project_id}/train", tags=["Jobs"])
def train(project_id: str) -> dict[str, Any]:
    _project(project_id)
    return _submit("train", project_id)


class SelectBody(BaseModel):
    candidate_id: str


@app.post("/api/projects/{project_id}/select", tags=["Jobs"])
def select(project_id: str, body: SelectBody) -> dict[str, Any]:
    _project(project_id)
    if not any(c["id"] == body.candidate_id for c in _store().candidates(project_id)):
        raise HTTPException(404, "candidate not found")
    return _submit("select", project_id, {"candidate_id": body.candidate_id})


@app.post("/api/projects/{project_id}/rank", tags=["Jobs"])
def rank(project_id: str, body: RankBody) -> dict[str, Any]:
    _project(project_id)
    return _submit("rank", project_id, {"chips": body.chips})


@app.post("/api/projects/{project_id}/build", tags=["Jobs"])
def build(project_id: str, body: BuildBody) -> dict[str, Any]:
    _project(project_id)
    try:
        get_catalog().chip(body.chip_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    return _submit("build", project_id, {"chip_id": body.chip_id})


@app.get("/api/jobs/{job_id}", tags=["Jobs"])
def job(job_id: str) -> dict[str, Any]:
    row = _store().job(job_id)
    if row is None:
        raise HTTPException(404, "job not found")
    return row


def _control(action: str, job_id: str) -> dict[str, Any]:
    if _store().job(job_id) is None:
        raise HTTPException(404, "job not found")
    try:
        return getattr(_runner(), action)(job_id)
    except JobConflict as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/jobs/{job_id}/pause", tags=["Jobs"])
def pause_job(job_id: str) -> dict[str, Any]:
    return _control("pause", job_id)


@app.post("/api/jobs/{job_id}/resume", tags=["Jobs"])
def resume_job(job_id: str) -> dict[str, Any]:
    return _control("resume_job", job_id)


@app.post("/api/jobs/{job_id}/cancel", tags=["Jobs"])
def cancel_job(job_id: str) -> dict[str, Any]:
    return _control("cancel", job_id)


# ---------------------------------------------------------------------------------------- reviews
class ReviewBody(BaseModel):
    stage: str
    status: str
    note: str | None = None


@app.get("/api/projects/{project_id}/reviews", tags=["Reviews"])
def reviews(project_id: str) -> list[dict[str, Any]]:
    _project(project_id)
    return review.cards(_store(), project_id)


@app.post("/api/projects/{project_id}/reviews", tags=["Reviews"])
def post_review(project_id: str, body: ReviewBody) -> dict[str, Any]:
    _project(project_id)
    return _stage(review.record, _store(), project_id, body.stage, body.status, body.note)


# ---------------------------------------------------------------------------------------- builds
def _build(build_id: str) -> dict[str, Any]:
    row = _store().build(build_id)
    if row is None:
        raise HTTPException(404, "build not found")
    return row


def _package(build_id: str) -> Path:
    row = _build(build_id)
    if not row["package_path"] or not Path(row["package_path"]).exists():
        raise HTTPException(404, "this build has no package (parity failed or file removed)")
    return Path(row["package_path"])


@app.get("/api/builds/{build_id}/download", tags=["Builds"])
def download(build_id: str) -> FileResponse:
    pkg = _package(build_id)
    return FileResponse(pkg, filename=pkg.name, media_type="application/zip")


@app.get("/api/builds/{build_id}/download/essentials", tags=["Builds"])
def download_essentials(build_id: str) -> Response:
    name, data = essentials_zip(_package(build_id))
    return Response(data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/api/builds/{build_id}/report", response_class=PlainTextResponse, tags=["Builds"])
def report(build_id: str) -> str:
    return read_package_file(_package(build_id), "report.md").decode()


@app.get("/api/builds/{build_id}/files", tags=["Builds"])
def build_files(build_id: str) -> list[dict[str, Any]]:
    return package_files(_package(build_id))


TEXT_SUFFIXES = (".c", ".h", ".hpp", ".md", ".json", ".py", ".pem", ".txt")


@app.get("/api/builds/{build_id}/files/{name:path}", tags=["Builds"])
def build_file(build_id: str, name: str, download: bool = False) -> Response:
    pkg = _package(build_id)
    try:
        data = read_package_file(pkg, name)
    except KeyError as exc:
        raise HTTPException(404, "file not in this package") from exc
    if download:
        return Response(data, media_type="application/octet-stream",
                        headers={"Content-Disposition": f'attachment; filename="{Path(name).name}"'})
    if not name.endswith(TEXT_SUFFIXES):
        return PlainTextResponse(f"{Path(name).name} is a binary file ({len(data)} bytes).")
    return PlainTextResponse(data.decode(errors="replace"))


# ---------------------------------------------------------------------------------------- assistant
class AskBody(BaseModel):
    question: str
    build_id: str | None = None
    stage: str | None = None


def _context(project_id: str) -> str:
    """What the assistant may see: the requirements and the review cards. Never raw sensor data."""
    store = _store()
    project = _project(project_id)
    lines = [f"Goal: {project['description']}", f"Requirements: {json.dumps(project['spec'])}"]
    if project.get("chip_ids"):
        lines.append(f"Chip shortlist: {', '.join(project['chip_ids'])}")
    for card in review.cards(store, project_id):
        lines.append(f"\n## {card['title']} (review: {card['status']})\n{card['headline']}")
        lines += [f"- {f['label']}: {f['value']}" + (f" [{f['tag']}]" if f.get("tag") else "") for f in card["facts"]]
        lines += [f"- check ({c['level']}): {c['text']}" for c in card["checks"]]
    candidates = store.candidates(project_id)
    if candidates:
        lines.append("\n## Models tried")
        for c in candidates:
            d = c.get("details") or {}
            lines.append(f"- {d.get('title', c['algorithm'])} ({d.get('setting', c['note'])}): "
                         f"{'meets' if c['passed'] else 'below'} target. {d.get('why', '')}")
    return "\n".join(lines)


@app.post("/api/projects/{project_id}/datasets/issues/{code}/explain", tags=["AI"])
def explain_issue(project_id: str, code: str) -> dict[str, Any]:
    """A plain-English explanation of one data problem from the latest upload, written by the LLM from the
    problem's message and computed facts. Cached; flags any number the explanation adds."""
    project = _project(project_id)
    dataset = _store().latest_dataset(project_id)
    if dataset is None:
        raise HTTPException(400, "Upload a CSV first")
    issue = next((i for i in dataset["issues"] if i["code"] == code), None)
    if issue is None:
        raise HTTPException(404, f"no '{code}' problem in the latest upload")
    return assist.explain_issue(_store(), project_id, issue, project.get("spec") or {})


@app.post("/api/projects/{project_id}/ask", tags=["AI"])
def ask(project_id: str, body: AskBody) -> dict[str, Any]:
    """Questions about the project or a package. Claude Code answers locally; Claude chat gets a prompt to paste."""
    store = _store()
    _project(project_id)
    if not body.question.strip():
        raise HTTPException(400, "Type a question first")
    settings = load_settings()
    builds = [b for b in store.builds(project_id) if b["package_path"]]
    if body.build_id:
        builds = [b for b in builds if b["id"] == body.build_id]
    pkg = Path(builds[0]["package_path"]) if builds and (body.build_id or body.stage == "build") else None
    prompt = (
        "You are the review assistant in a TinyML tool. A person is checking each step before continuing. "
        "Answer briefly and concretely in plain English; point out anything they should check. "
        "Only summaries are shown below, never raw sensor data.\n\n"
        f"Current step: {body.stage or 'unknown'}\nQuestion: {body.question}\n\n--- project ---\n{_context(project_id)}\n"
    )
    if pkg is not None:
        with zipfile.ZipFile(pkg) as zf:
            prompt += (f"\n--- report.md ---\n{zf.read('tinyml/report.md').decode()}\n"
                       f"\n--- tinyml_model.h ---\n{zf.read('tinyml/include/tinyml_model.h').decode()}\n")
    provider = settings.assistant.provider
    if provider == "claude_chat":
        return {"answer": None, "source": "claude_chat", "prompt": prompt}
    writer = text_provider(settings.assistant)
    if writer is None:
        return {"answer": None, "source": "off", "prompt": prompt,
                "message": "The assistant is off, so nothing was sent anywhere. Turn on an assistant in Settings, "
                           "or copy the prompt into Claude chat yourself."}
    started = time.monotonic()
    try:
        if provider == "claude_code":
            if pkg is not None:
                unpack = project_dir(project_id, "work", "ask", pkg.stem)
                with zipfile.ZipFile(pkg) as zf:
                    zf.extractall(unpack)
                answer = ClaudeCodeProvider(settings.assistant).run(
                    f"{prompt}\nThe full package is in ./tinyml (start with report.md).", cwd=str(unpack),
                    tools="Read,Grep,Glob")
            else:
                answer = ClaudeCodeProvider(settings.assistant).run(prompt)
            version = writer.version()
        else:
            reply = writer.write(prompt, task="qa", max_tokens=1200)
            answer, version = reply.text, reply.version
    except ProviderUnavailable as exc:
        assist.log_call(_store(), project_id, "qa", writer.name, None, False, str(exc))
        return {"answer": None, "source": "unavailable", "error": str(exc), "prompt": prompt}
    latency = int((time.monotonic() - started) * 1000)
    assist.log_call(_store(), project_id, "qa", writer.name, version, True, None, latency)
    return {"answer": answer, "source": writer.name, "version": version,
            "unverified_numbers": unverified_numbers(answer, [prompt])}


# ---------------------------------------------------------------------------------------- decisions
@app.get("/api/decisions", tags=["AI"])
def decisions(project_id: str | None = None) -> list[dict[str, Any]]:
    """The decision log, newest first: what was asked, what was sent (summaries only), who answered, how sure."""
    return _store().decisions(project_id)


@app.get("/api/decisions/stats", tags=["AI"])
def decision_stats(project_id: str | None = None) -> dict[str, Any]:
    """How decisions were settled and how often people overruled the pick, by type, by who picked and by
    month; plus count, failures and latency of the other assistant calls."""
    return assist.decision_stats(_store(), project_id)


class EvalBody(BaseModel):
    target: str = "jev"
    decision_type: str | None = None
    limit: int = 50


@app.post("/api/decisions/eval", tags=["AI"])
def decision_eval(body: EvalBody) -> dict[str, Any]:
    """Replay decisions people settled themselves through Jev (target "jev") or the LLM (target "llm") and
    score its picks against theirs. Makes one paid call per case; run before changing a pinned version."""
    if not 1 <= body.limit <= 200:
        raise HTTPException(400, "limit must be between 1 and 200")
    try:
        return assist.evaluate(_store(), body.target, body.decision_type, body.limit)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except ProviderUnavailable as exc:
        raise HTTPException(409, str(exc)) from exc


class DecisionBody(BaseModel):
    choice: str


@app.patch("/api/decisions/{decision_id}", tags=["AI"])
def decide_override(decision_id: int, body: DecisionBody) -> dict[str, Any]:
    """The user picks an option. The choice is recorded and carried into the project's requirements or
    column roles, so the log and the project agree."""
    if _store().decision(decision_id) is None:
        raise HTTPException(404, "decision not found")
    return _stage(stages.apply_decision, _store(), decision_id, body.choice)


class ReplyBody(BaseModel):
    text: str


@app.post("/api/decisions/{decision_id}/reply", tags=["AI"])
def decide_reply(decision_id: int, body: ReplyBody) -> dict[str, Any]:
    """The user answers a follow-up question in their own words. Keyword rules, then Jev (or the LLM when
    allowed), turn it into one option. When sure, it is applied; otherwise the options come back to pick from."""
    store = _store()
    row = store.decision(decision_id)
    if row is None:
        raise HTTPException(404, "decision not found")
    if not body.text.strip():
        raise HTTPException(400, "Type an answer first")
    reading = assist.interpret_reply(store, row, body.text)
    if reading["choice"] is None:
        return {"applied": False, **reading, "decision": row}
    decision = _stage(stages.apply_decision, store, decision_id, reading["choice"], "user_reply")
    return {"applied": True, **reading, "decision": decision}


@app.get("/api/learned-rules", tags=["AI"])
def learned_rules() -> list[dict[str, Any]]:
    return _store().learned_rules()


if (ui_dir() / "index.html").exists():
    app.mount("/", StaticFiles(directory=str(ui_dir()), html=True), name="ui")
else:
    @app.get("/", response_class=PlainTextResponse)
    def ui_missing() -> str:
        return ("The web app has not been built yet. Run `npm --prefix ui ci && npm --prefix ui run build`, then "
                "restart `tinyml serve`. The API is available under /api.")
