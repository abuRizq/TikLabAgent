"""FastAPI review routes for session, diagnosis, plan, and execution."""

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from tiklab_agent.domain.enums import ApprovalState, FlowPhase
from tiklab_agent.domain.models import ProblemInput
from tiklab_agent.flow.engine import DynamicFlowEngine
from tiklab_agent.planning.review import build_review_artifact
from tiklab_agent.store.sessions import load_session

router = APIRouter(prefix="", tags=["review"])


def get_db(request: Request):
    return request.app.state.db


def get_settings(request: Request):
    return request.app.state.settings


def get_engine(request: Request) -> DynamicFlowEngine:
    from tiklab_agent.playbooks import get_default_registry

    return DynamicFlowEngine(
        db_conn=request.app.state.db,
        settings=request.app.state.settings,
        registry=get_default_registry(),
    )


@router.post("/sessions")
async def create_session(
    request: Request,
    engine: DynamicFlowEngine = Depends(get_engine),
):
    """Start a new session from problem description."""
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        body = await request.json()
        input_data = ProblemInput(**body)
    else:
        form = await request.form()
        desc = form.get("description", "")
        if not desc:
            raise HTTPException(status_code=400, detail="description required")
        input_data = ProblemInput(description=str(desc))
    ctx = await engine.start_session(input_data)
    if "application/json" in content_type:
        return {"session_id": ctx.id, "phase": ctx.phase}
    return RedirectResponse(
        url=f"/sessions/{ctx.id}/view",
        status_code=303,
    )


@router.get("/sessions/{session_id}")
async def get_session(
    session_id: str,
    request: Request,
):
    """Get session status from store."""
    db = request.app.state.db
    ctx = await load_session(db, session_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return ctx.model_dump(mode="json")


@router.get("/sessions/{session_id}/diagnosis")
async def get_diagnosis(
    session_id: str,
    request: Request,
):
    """Get diagnosis result or advisory for session."""
    db = request.app.state.db
    ctx = await load_session(db, session_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if ctx.diagnosis is None and ctx.advisory_result is None:
        return {"status": "pending", "phase": ctx.phase}
    if ctx.advisory_result is not None:
        return {"type": "advisory", "data": ctx.advisory_result.model_dump(mode="json")}
    return {"type": "diagnosis", "data": ctx.diagnosis.model_dump(mode="json")}


@router.post("/sessions/{session_id}/explore")
async def run_explore(
    session_id: str,
    request: Request,
    engine: DynamicFlowEngine = Depends(get_engine),
):
    """Run evidence collection for session."""
    db = request.app.state.db
    ctx = await load_session(db, session_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Session not found")
    await engine.explore(ctx)
    return RedirectResponse(
        url=f"/sessions/{session_id}/view",
        status_code=303,
    )


@router.post("/sessions/{session_id}/converge")
async def run_converge(
    session_id: str,
    request: Request,
    engine: DynamicFlowEngine = Depends(get_engine),
):
    """Run diagnosis convergence for session."""
    db = request.app.state.db
    ctx = await load_session(db, session_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Session not found")
    await engine.converge(ctx)
    if ctx.phase == FlowPhase.PENDING_APPROVAL and ctx.plan:
        return RedirectResponse(
            url=f"/sessions/{session_id}/plan/view",
            status_code=303,
        )
    return RedirectResponse(
        url=f"/sessions/{session_id}/diagnosis/view",
        status_code=303,
    )


@router.get("/", response_class=HTMLResponse)
async def index(request: Request):
    """Serve session list."""
    from tiklab_agent.store.sessions import list_active_sessions

    db = request.app.state.db
    sessions = await list_active_sessions(db)
    templates: Jinja2Templates = request.app.state.templates
    return templates.TemplateResponse(
        "session.html",
        {"request": request, "session": None, "sessions": sessions},
    )


@router.get("/sessions/{session_id}/view", response_class=HTMLResponse)
async def session_view(session_id: str, request: Request):
    """Serve session detail template."""
    db = request.app.state.db
    ctx = await load_session(db, session_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Session not found")
    templates: Jinja2Templates = request.app.state.templates
    from tiklab_agent.store.sessions import list_active_sessions

    sessions = await list_active_sessions(db)
    return templates.TemplateResponse(
        "session.html",
        {"request": request, "session": ctx, "sessions": sessions},
    )


@router.get("/sessions/{session_id}/diagnosis/view", response_class=HTMLResponse)
async def diagnosis_view(session_id: str, request: Request):
    """Serve diagnosis template."""
    db = request.app.state.db
    ctx = await load_session(db, session_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Session not found")
    templates: Jinja2Templates = request.app.state.templates
    return templates.TemplateResponse(
        "diagnosis.html",
        {
            "request": request,
            "session": ctx,
            "diagnosis": ctx.diagnosis,
            "advisory": ctx.advisory_result,
        },
    )


@router.get("/sessions/{session_id}/plan")
async def get_plan(session_id: str, request: Request):
    """Get plan review artifact (JSON)."""
    db = request.app.state.db
    ctx = await load_session(db, session_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if ctx.plan is None:
        return {"status": "no_plan", "phase": ctx.phase}
    artifact = build_review_artifact(ctx.plan, ctx.approval)
    return artifact.to_dict()


@router.get("/sessions/{session_id}/plan/view", response_class=HTMLResponse)
async def plan_view(session_id: str, request: Request):
    """Serve plan review template."""
    db = request.app.state.db
    ctx = await load_session(db, session_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if ctx.plan is None:
        raise HTTPException(status_code=404, detail="No plan for session")
    templates: Jinja2Templates = request.app.state.templates
    artifact = build_review_artifact(ctx.plan, ctx.approval)
    return templates.TemplateResponse(
        "plan_review.html",
        {"request": request, "session": ctx, "artifact": artifact},
    )


@router.post("/sessions/{session_id}/approve")
async def approve_plan(
    session_id: str,
    request: Request,
    engine: DynamicFlowEngine = Depends(get_engine),
):
    """Approve the plan. Requires session in PENDING_APPROVAL."""
    db = request.app.state.db
    ctx = await load_session(db, session_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if ctx.phase != FlowPhase.PENDING_APPROVAL:
        raise HTTPException(
            status_code=400,
            detail=f"Session not pending approval (phase={ctx.phase})",
        )
    try:
        await engine.approve(ctx, approver="web")
        return RedirectResponse(
            url=f"/sessions/{session_id}/plan/view",
            status_code=303,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/sessions/{session_id}/reject")
async def reject_plan(
    session_id: str,
    request: Request,
    engine: DynamicFlowEngine = Depends(get_engine),
):
    """Reject the plan."""
    db = request.app.state.db
    ctx = await load_session(db, session_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Session not found")
    form = await request.form()
    reason = form.get("reason", "")
    await engine.reject(ctx, reason=reason)
    return RedirectResponse(
        url=f"/sessions/{session_id}/diagnosis/view",
        status_code=303,
    )


@router.post("/sessions/{session_id}/reconnect")
async def run_reconnect(
    session_id: str,
    request: Request,
    engine: DynamicFlowEngine = Depends(get_engine),
):
    """Wait for SSH reconnect and resume execution (US6)."""
    db = request.app.state.db
    ctx = await load_session(db, session_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if ctx.phase != FlowPhase.RECONNECT_PENDING:
        raise HTTPException(
            status_code=400,
            detail=f"Session not in reconnect pending (phase={ctx.phase})",
        )
    await engine.reconnect(ctx)
    return RedirectResponse(
        url=f"/sessions/{session_id}/execution/view",
        status_code=303,
    )


@router.post("/sessions/{session_id}/recover")
async def run_recover(
    session_id: str,
    request: Request,
    engine: DynamicFlowEngine = Depends(get_engine),
):
    """Run rollback (inverse capsules) when post-check failed (US6)."""
    db = request.app.state.db
    ctx = await load_session(db, session_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if ctx.phase != FlowPhase.RECOVER:
        raise HTTPException(
            status_code=400,
            detail=f"Session not in recover (phase={ctx.phase})",
        )
    await engine.recover(ctx)
    return RedirectResponse(
        url=f"/sessions/{session_id}/diagnosis/view",
        status_code=303,
    )


@router.post("/sessions/{session_id}/execute")
async def run_execute(
    session_id: str,
    request: Request,
    engine: DynamicFlowEngine = Depends(get_engine),
):
    """Run plan execution."""
    db = request.app.state.db
    ctx = await load_session(db, session_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if ctx.approval is None or ctx.approval.state != ApprovalState.APPROVED:
        raise HTTPException(
            status_code=400,
            detail="Plan must be approved before execution",
        )
    await engine.execute(ctx)
    return RedirectResponse(
        url=f"/sessions/{session_id}/execution/view",
        status_code=303,
    )


@router.get("/sessions/{session_id}/execution")
async def get_execution(session_id: str, request: Request):
    """Get execution status/result (JSON)."""
    db = request.app.state.db
    ctx = await load_session(db, session_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if ctx.execution is None:
        return {"status": "pending", "phase": ctx.phase}
    return ctx.execution.model_dump(mode="json")


@router.get("/sessions/{session_id}/execution/view", response_class=HTMLResponse)
async def execution_view(session_id: str, request: Request):
    """Serve execution template."""
    db = request.app.state.db
    ctx = await load_session(db, session_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="Session not found")
    templates: Jinja2Templates = request.app.state.templates
    return templates.TemplateResponse(
        "execution.html",
        {"request": request, "session": ctx, "execution": ctx.execution},
    )
