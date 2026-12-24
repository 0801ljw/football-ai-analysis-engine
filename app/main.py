from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
import secrets
import tempfile

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.auth import AuthManager
from app.config import ROOT_DIR, get_settings
from app.resources import resource_path
from app.commercial import UsageTracker
from app.data_source_status import PublicProbeTracker, build_desktop_data_status
from app.desktop_settings import ApiKeyStore, ApiKeyStoreUnavailable, build_api_key_store, validate_provider
from app.engine_adapter import WorldCupEngineAdapter
from app.odds_health import inspect_odds_payload, load_odds_file
from app.report_service import ReportService
from app.run_index import RunIndex
from app.run_manager import RunManager
from app.runtime_doctor import assert_safe_external_binding, build_runtime_report
from app.schemas import (
    DesktopApiKeyUpdateRequest,
    GenerateRequest,
    OddsDiscoverRequest,
    OddsFetchRequest,
    OddsInspectRequest,
    ReportBuildRequest,
    RunCreateRequest,
    UserCreateRequest,
    UserUpdateRequest,
)
from app.setup_guide import build_setup_guide
from app.import_service import import_odds_payload, list_imports
from app.ledger import calibration_stats, list_predictions, record_result
from app.schemas import HistoryImportRequest, LedgerResultRequest, OddsImportRequest
from app.backtest import walk_forward_backtest
from app.history_service import import_history, load_bundle, load_history_results, synthetic_demo_bundle
from app.skill_bridge import SkillBridge
from app.sporttery_service import SportteryService


settings = get_settings()
_run_manager: RunManager | None = None
_run_index: RunIndex | None = None
_usage_tracker: UsageTracker | None = None
_auth_manager: AuthManager | None = None
_desktop_api_key_store: ApiKeyStore | None = None
_public_probe_tracker = PublicProbeTracker()




def get_auth_manager() -> AuthManager:
    global _auth_manager
    if _auth_manager is None:
        _auth_manager = AuthManager(settings.db_path)
    return _auth_manager


def get_desktop_api_key_store() -> ApiKeyStore:
    global _desktop_api_key_store
    if _desktop_api_key_store is None:
        _desktop_api_key_store = build_api_key_store(settings)
    return _desktop_api_key_store


def require_desktop_mode() -> None:
    if not settings.desktop_mode:
        raise HTTPException(status_code=404, detail="not found")


def _valid_desktop_provider(provider: str) -> str:
    try:
        return validate_provider(provider)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="unsupported api key provider") from exc


_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def current_user(x_api_token: str | None = Header(default=None)) -> dict:
    """Authenticate every protected route; there is no anonymous admin (P0-1).

    Order: per-user token (once any user exists) -> WC_API_TOKEN system token
    -> desktop loopback local user (non-admin, desktop_mode only).
    First admin must be created with the system token set, or directly via
    AuthManager on the host; bootstrap over HTTP without a token is closed.
    """
    auth = get_auth_manager()
    if auth.has_users():
        user = auth.authenticate(x_api_token)
        if not user:
            raise HTTPException(status_code=401, detail="valid user X-API-Token required")
        return user
    if settings.api_token:
        if not x_api_token or not secrets.compare_digest(x_api_token, settings.api_token):
            raise HTTPException(status_code=401, detail="valid X-API-Token required")
        return {"user_id": "system", "username": "system", "role": "admin", "plan": settings.plan, "run_quota": settings.run_quota}
    if settings.desktop_mode and settings.host in _LOOPBACK_HOSTS:
        return {"user_id": "local-desktop", "username": "local-desktop", "role": "user", "plan": settings.plan, "run_quota": settings.run_quota}
    raise HTTPException(status_code=401, detail="valid X-API-Token required; set WC_API_TOKEN or create a user")


def require_admin_user(user: dict = Depends(current_user)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="admin role required")
    return user


def _run_owner_filter(user: dict) -> str:
    auth = get_auth_manager()
    if not auth.has_users() or user.get("role") == "admin":
        return ""
    return str(user.get("user_id") or "")


def _ensure_run_access(run_id: str, user: dict) -> dict:
    try:
        detail = get_run_manager().get_run(run_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="run not found") from exc
    owner_user_id = _run_owner_filter(user)
    if owner_user_id and detail.get("owner", {}).get("user_id") != owner_user_id:
        raise HTTPException(status_code=404, detail="run not found")
    return detail


def _forbid_legacy_run_without_owner(user: dict, detail: dict) -> None:
    if _run_owner_filter(user) and not detail.get("owner", {}).get("user_id"):
        raise HTTPException(status_code=404, detail="run not found")


def get_run_index() -> RunIndex:
    global _run_index
    if _run_index is None:
        _run_index = RunIndex(settings.db_path)
    return _run_index


def get_usage_tracker() -> UsageTracker:
    global _usage_tracker
    if _usage_tracker is None:
        _usage_tracker = UsageTracker(settings.db_path, settings.plan, settings.run_quota)
    return _usage_tracker


def require_api_token(x_api_token: str | None = Header(default=None)) -> None:
    if not settings.api_token or not x_api_token or not secrets.compare_digest(x_api_token, settings.api_token):
        raise HTTPException(status_code=401, detail="valid X-API-Token required")

def get_adapter() -> WorldCupEngineAdapter:
    return WorldCupEngineAdapter(settings)


def get_skill_bridge() -> SkillBridge:
    return SkillBridge(settings.skill_path)


def get_run_manager() -> RunManager:
    global _run_manager
    if _run_manager is None:
        _run_manager = RunManager(settings.runs_path, auto_recover=True)
    return _run_manager


@asynccontextmanager
async def lifespan(app: FastAPI):
    assert_safe_external_binding(settings)
    manager = get_run_manager()
    manager.recover_pending_runs()
    manager.rebuild_index()
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'; "
    "form-action 'self'"
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response
app.mount("/static", StaticFiles(directory=resource_path("app", "static")), name="static")
templates = Jinja2Templates(directory=resource_path("app", "templates"))


@app.exception_handler(RequestValidationError)
def validation_exception_handler(request: Request, exc: RequestValidationError):
    if request.url.path.startswith("/api/desktop/settings/api-keys/"):
        return JSONResponse(status_code=422, content={"detail": "invalid desktop api key settings request"})
    return JSONResponse(status_code=422, content={"detail": exc.errors()})


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    adapter = get_adapter()
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "app_name": settings.app_name,
            "matches": adapter.list_matches(),
            "skill_available": False,
            "desktop_mode": settings.desktop_mode,
        },
    )


@app.get("/api/matches")
def api_matches():
    return {"matches": get_adapter().list_matches()}


@app.post("/api/generate")
def api_generate(payload: GenerateRequest, user: dict = Depends(current_user)):
    try:
        return get_adapter().generate_report(payload.match_id, payload.theme)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/skill/status")
def api_skill_status(user: dict = Depends(current_user)):
    return get_skill_bridge().describe()


@app.get("/api/system/doctor")
def api_system_doctor(user: dict = Depends(current_user)):
    return build_runtime_report()


@app.get("/api/system/setup-guide")
def api_system_setup_guide(user: dict = Depends(current_user)):
    return build_setup_guide(settings)


_API_KEY_DISABLED_DETAIL = "the_odds_api key entry is disabled in this version; no key is collected. Delete any previously stored key and rotate it at the provider."


@app.get("/api/desktop/settings/api-keys/{provider:path}", dependencies=[Depends(require_desktop_mode)])
def api_desktop_get_api_key(provider: str, user: dict = Depends(current_user)):
    _valid_desktop_provider(provider)
    raise HTTPException(status_code=410, detail=_API_KEY_DISABLED_DETAIL)


@app.put("/api/desktop/settings/api-keys/{provider:path}", dependencies=[Depends(require_desktop_mode)])
def api_desktop_put_api_key(provider: str, payload: DesktopApiKeyUpdateRequest, user: dict = Depends(current_user)):
    _valid_desktop_provider(provider)
    raise HTTPException(status_code=410, detail=_API_KEY_DISABLED_DETAIL)


@app.delete("/api/desktop/settings/api-keys/{provider:path}", dependencies=[Depends(require_desktop_mode)])
def api_desktop_delete_api_key(provider: str, user: dict = Depends(current_user)):
    valid_provider = _valid_desktop_provider(provider)
    try:
        return get_desktop_api_key_store().delete(valid_provider)
    except ApiKeyStoreUnavailable as exc:
        raise HTTPException(status_code=503, detail="desktop api key settings are temporarily unavailable") from exc


@app.post("/api/odds/import")
def api_odds_import(payload: OddsImportRequest, user: dict = Depends(current_user)):
    """P0-2 (b): user-supplied data import; no external skill or fetching."""
    try:
        return import_odds_payload(
            payload.payload,
            source_declaration=payload.source_declaration,
            title=payload.title,
            imports_root=settings.runs_path / "imports",
            ledger_path=settings.runs_path / "ledger.jsonl",
            model_bundle=load_bundle(settings.runs_path / "model"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/imports")
def api_imports_list(user: dict = Depends(current_user)):
    """Import history so imported reports appear alongside runs."""
    return {"imports": list_imports(settings.runs_path / "imports")}


@app.get("/imports/{import_id}/report.html")
def import_report_file(import_id: str, user: dict = Depends(current_user)):
    """Authenticated view of an imported report (no anonymous access)."""
    import re

    if not re.fullmatch(r"imp-[0-9a-f]{12}", import_id):
        raise HTTPException(status_code=404, detail="import report not found")
    report_path = (settings.runs_path / "imports" / import_id / "report.html").resolve()
    imports_root = (settings.runs_path / "imports").resolve()
    if imports_root not in report_path.parents or not report_path.exists():
        raise HTTPException(status_code=404, detail="import report not found")
    return FileResponse(report_path, media_type="text/html")


DEMO_SAMPLE_PAYLOAD = {
    "matches": {
        "001": {"主队": "示例主队", "客队": "示例客队", "胜平负": {"胜": 2.0, "平": 3.2, "负": 3.6}},
        "002": {"主队": "样例城队", "客队": "样例联队", "胜平负": {"胜": 1.85, "平": 3.4, "负": 4.1}},
        "003": {"主队": "演示竞技", "客队": "演示流浪者", "胜平负": {"胜": 2.6, "平": 3.1, "负": 2.7}},
    }
}


@app.post("/api/demo/report")
def api_demo_report(user: dict = Depends(current_user)):
    """Demo generates a real sample report through the import pipeline.

    Synthetic data only; not recorded in the settlement ledger so demo
    clicks never pollute calibration statistics.
    """
    return import_odds_payload(
        DEMO_SAMPLE_PAYLOAD,
        source_declaration="合成样例数据（非真实赛事数据）",
        title="球场推演 Demo 样例报告（合成数据）",
        imports_root=settings.runs_path / "imports",
        ledger_path=None,
        data_origin="demo_sample",
        model_bundle=synthetic_demo_bundle(),
    )


@app.post("/api/history/import")
def api_history_import(payload: HistoryImportRequest, user: dict = Depends(current_user)):
    """Import user-supplied historical results and fit the built-in model.

    No fetching; source declaration required (record, not a rights grant).
    """
    try:
        return import_history(
            payload.payload,
            source_declaration=payload.source_declaration,
            model_root=settings.runs_path / "model",
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/model/status")
def api_model_status(user: dict = Depends(current_user)):
    bundle = load_bundle(settings.runs_path / "model")
    if bundle is None:
        return {
            "available": False,
            "note": "尚未导入历史赛果，自带模型未训练；当前只有市场去水概率（非独立模型）。",
        }
    return bundle.status()


@app.post("/api/model/backtest")
def api_model_backtest(user: dict = Depends(current_user)):
    """Walk-forward backtest on the imported history (no leakage)."""
    results = load_history_results(settings.runs_path / "model")
    if not results:
        raise HTTPException(status_code=422, detail="尚未导入历史赛果，无法回测")
    report = walk_forward_backtest(results)
    report.pop("predictions", None)
    return report


@app.get("/api/ledger/predictions")
def api_ledger_predictions(user: dict = Depends(current_user)):
    """Ledger entries for the settlement UI (pending + settled)."""
    return {"predictions": list_predictions(settings.runs_path / "ledger.jsonl")}


@app.post("/api/ledger/results")
def api_ledger_record_result(payload: LedgerResultRequest, user: dict = Depends(current_user)):
    """Append a settled outcome to the append-only ledger."""
    try:
        return record_result(
            settings.runs_path / "ledger.jsonl",
            prediction_id=payload.prediction_id,
            outcome=payload.outcome,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/ledger/calibration")
def api_ledger_calibration(user: dict = Depends(current_user)):
    """Calibration stats with honest sample-size labelling."""
    return calibration_stats(settings.runs_path / "ledger.jsonl")


@app.get("/api/desktop/data-status", dependencies=[Depends(require_desktop_mode)])
def api_desktop_data_status(user: dict = Depends(current_user)):
    return build_desktop_data_status(
        settings=settings,
        bridge=get_skill_bridge(),
        key_status={"provider": "the_odds_api", "configured": False, "masked": None, "updated_at": None, "storage": "disabled"},
        public_probe=_public_probe_tracker.snapshot(),
    )


_FETCH_DISABLED_DETAIL = (
    "odds fetching is disabled: no data-source authorization on record "
    "(see docs/DATA_RIGHTS.md). Import user-supplied data via POST /api/odds/import."
)


@app.post("/api/odds/fetch")
def api_odds_fetch(payload: OddsFetchRequest, user: dict = Depends(current_user)):
    raise HTTPException(status_code=410, detail=_FETCH_DISABLED_DETAIL)


@app.post("/api/odds/inspect")
def api_odds_inspect(payload: OddsInspectRequest, user: dict = Depends(current_user)):
    odds_path = Path(payload.odds_path)
    try:
        resolved_path = odds_path.expanduser().resolve()
    except OSError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not _is_allowed_read_path(resolved_path):
        raise HTTPException(status_code=422, detail="odds_path must be inside project directory or /tmp")
    if not resolved_path.exists():
        raise HTTPException(status_code=404, detail="odds file not found")
    loaded = load_odds_file(resolved_path)
    if "_load_error" in loaded:
        health = inspect_odds_payload(loaded)
        raise HTTPException(status_code=422, detail=health)
    return inspect_odds_payload(loaded)


@app.post("/api/odds/discover")
def api_odds_discover(payload: OddsDiscoverRequest, user: dict = Depends(current_user)):
    raise HTTPException(status_code=410, detail=_FETCH_DISABLED_DETAIL)


@app.post("/api/reports/build")
def api_reports_build(payload: ReportBuildRequest, user: dict = Depends(current_user)):
    service = ReportService(get_skill_bridge())
    odds_path = Path(payload.odds_path)
    out_path = Path(payload.out_path)
    intel_path = Path(payload.intel_path) if payload.intel_path else None
    try:
        command = service.build_report_command(
            odds_path=odds_path,
            out_path=out_path,
            title=payload.title,
            theme=payload.theme,
            intel_path=intel_path,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if payload.dry_run:
        return {"dry_run": True, "command": command}
    result = service.generate_report_file(
        odds_path=odds_path,
        out_path=out_path,
        title=payload.title,
        theme=payload.theme,
        intel_path=intel_path,
    )
    result["dry_run"] = False
    return result


@app.post("/api/runs")
def api_runs_create(payload: RunCreateRequest, user: dict = Depends(current_user)):
    service = SportteryService(get_skill_bridge())
    nums = service.parse_nums(payload.nums) if isinstance(payload.nums, str) else payload.nums
    usage = get_usage_tracker()
    auth = get_auth_manager()
    try:
        if not payload.dry_run:
            if auth.has_users():
                auth.assert_can_create_real_run(user)
            else:
                usage.assert_can_create_real_run()
        result = get_run_manager().create_run(
            nums=nums,
            title=payload.title,
            theme=payload.theme,
            dry_run=payload.dry_run,
            background=payload.background,
            timeout=payload.timeout,
            owner_user_id=user.get("user_id", "") if auth.has_users() else "",
            owner_username=user.get("username", "") if auth.has_users() else "",
        )
        event_type = "dry_run_created" if payload.dry_run else "real_run_created"
        usage.record(event_type, result.get("run_id", ""), f"user={user.get('username')}")
        if auth.has_users():
            auth.record_usage(user["user_id"], event_type, result.get("run_id", ""), "api_runs_create")
        return result
    except PermissionError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/runs")
def api_runs_list(status: str = "", num: str = "", quality: str = "", q: str = "", user: dict = Depends(current_user)):
    manager = get_run_manager()
    owner_user_id = _run_owner_filter(user)
    if status or num or quality or q:
        return {"runs": manager.search_runs(status=status, num=num, quality=quality, q=q, owner_user_id=owner_user_id)}
    return {"runs": manager.list_runs(owner_user_id=owner_user_id)}


@app.post("/api/runs/recover")
def api_runs_recover(user: dict = Depends(current_user)):
    return get_run_manager().recover_pending_runs()


@app.get("/api/runs/queue")
def api_runs_queue(user: dict = Depends(current_user)):
    return get_run_manager().queue_stats()


@app.get("/api/runs/failures")
def api_runs_failures(user: dict = Depends(current_user)):
    return get_run_manager().failure_dashboard()


@app.get("/api/runs/{run_id}")
def api_runs_detail(run_id: str, user: dict = Depends(current_user)):
    return _ensure_run_access(run_id, user)


@app.post("/api/runs/{run_id}/retry")
def api_runs_retry(run_id: str, user: dict = Depends(current_user)):
    try:
        detail = _ensure_run_access(run_id, user)
        _forbid_legacy_run_without_owner(user, detail)
        return get_run_manager().retry_run(run_id)
    except ValueError as exc:
        message = str(exc)
        status_code = 422 if "invalid run_id" in message else 409
        raise HTTPException(status_code=status_code, detail=message) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="run not found") from exc


@app.post("/api/runs/{run_id}/cancel")
def api_runs_cancel(run_id: str, user: dict = Depends(current_user)):
    try:
        detail = _ensure_run_access(run_id, user)
        _forbid_legacy_run_without_owner(user, detail)
        return get_run_manager().cancel_run(run_id)
    except ValueError as exc:
        message = str(exc)
        status_code = 422 if "invalid run_id" in message else 409
        raise HTTPException(status_code=status_code, detail=message) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="run not found") from exc


@app.get("/api/runs/{run_id}/odds-health")
def api_runs_odds_health(run_id: str, user: dict = Depends(current_user)):
    try:
        _ensure_run_access(run_id, user)
        health = get_run_manager().odds_health(run_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="run not found") from exc
    if health is None:
        raise HTTPException(status_code=404, detail="odds health not found")
    return health


@app.get("/api/runs/{run_id}/prediction")
def api_runs_prediction(run_id: str, user: dict = Depends(current_user)):
    try:
        _ensure_run_access(run_id, user)
        prediction = get_run_manager().prediction(run_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="run not found") from exc
    if prediction is None:
        raise HTTPException(status_code=404, detail="prediction not found")
    return prediction


@app.get("/api/runs/{run_id}/export.zip")
def api_runs_export(run_id: str, user: dict = Depends(current_user)):
    try:
        _ensure_run_access(run_id, user)
        payload = get_run_manager().export_zip(run_id)
        get_usage_tracker().record("export_zip", run_id, "api_runs_export")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="run not found") from exc
    return Response(
        content=payload,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{run_id}-export.zip"'},
    )


@app.get("/runs/{run_id}/report.html")
def run_report_file(run_id: str, user: dict = Depends(current_user)):
    try:
        _ensure_run_access(run_id, user)
        report_path = get_run_manager().report_file(run_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if report_path is None:
        raise HTTPException(status_code=404, detail="report not found")
    return FileResponse(report_path, media_type="text/html")


@app.get("/api/me")
def api_me(user: dict = Depends(current_user)):
    quota = get_auth_manager().quota_status(user) if get_auth_manager().has_users() else get_usage_tracker().quota_status()
    return {"user": user, "quota": quota}


@app.post("/api/admin/users")
def api_admin_create_user(payload: UserCreateRequest, admin: dict = Depends(require_admin_user)):
    try:
        return get_auth_manager().create_user(
            username=payload.username,
            role=payload.role,
            plan=payload.plan,
            run_quota=payload.run_quota,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/admin/users")
def api_admin_users(admin: dict = Depends(require_admin_user)):
    return get_auth_manager().summary()


@app.patch("/api/admin/users/{user_id}")
def api_admin_update_user(user_id: str, payload: UserUpdateRequest, admin: dict = Depends(require_admin_user)):
    try:
        return get_auth_manager().update_user(
            user_id,
            role=payload.role,
            plan=payload.plan,
            run_quota=payload.run_quota,
            active=payload.active,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/admin/users/{user_id}/reset-token")
def api_admin_reset_user_token(user_id: str, admin: dict = Depends(require_admin_user)):
    try:
        return get_auth_manager().reset_token(user_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/admin/usage")
def api_admin_usage(admin: dict = Depends(require_admin_user)):
    return get_usage_tracker().summary()


@app.get("/api/admin/run-index")
def api_admin_run_index(admin: dict = Depends(require_admin_user)):
    return get_run_index().stats()


@app.post("/api/admin/run-index/rebuild")
def api_admin_run_index_rebuild(admin: dict = Depends(require_admin_user)):
    return get_run_manager().rebuild_index()


@app.get("/report/{match_id}", response_class=HTMLResponse)
def report_page(request: Request, match_id: str, theme: str = "light"):
    try:
        report = get_adapter().generate_report(match_id, theme)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return templates.TemplateResponse(
        request,
        "report.html",
        {"app_name": settings.app_name, "report": report, "theme": theme},
    )


def _is_allowed_read_path(path: Path) -> bool:
    allowed_roots = [
        ROOT_DIR.resolve(),
        Path(tempfile.gettempdir()).resolve(),
        Path("/tmp").resolve(),
        Path("/private/tmp").resolve(),
    ]
    return any(path == root or root in path.parents for root in allowed_roots)
