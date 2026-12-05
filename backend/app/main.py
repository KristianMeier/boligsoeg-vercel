from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from sqlmodel import Session, col, select

from . import geo, service
from .auth import COOKIE, check_login_throttle, check_password, record_fail, require_auth, set_session
from .config import BASE_DIR, Settings, get_settings
from .db import get_session, init_db
from .models import AddLog, Comparison, Home, utcnow
from .schemas import ComparisonRead, HomeCreate, HomePatch, HomeRead, HomeText, LoginIn, StationOut


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Boligjagt", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    msg = "Ugyldigt input."
    for err in exc.errors():
        text = str(err.get("msg", ""))
        if text.startswith("Value error, "):
            msg = text.removeprefix("Value error, ")
            break
    return JSONResponse({"detail": msg}, status_code=422)


public = APIRouter(prefix="/api")
api = APIRouter(prefix="/api", dependencies=[Depends(require_auth)])


@public.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@public.post("/login")
def login(body: LoginIn, request: Request, response: Response, settings: Settings = Depends(get_settings)):
    ip = request.client.host if request.client else "?"
    check_login_throttle(ip)
    if not check_password(body.password, settings):
        record_fail(ip)
        raise HTTPException(401, "Forkert adgangskode.")
    set_session(response, request, settings)
    return {"ok": True}


@public.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@api.get("/session")
def session_check(settings: Settings = Depends(get_settings)) -> dict[str, bool]:
    return {"ok": True, "open": not settings.app_password}


def _get_home(s: Session, home_id: int) -> Home:
    home = s.get(Home, home_id)
    if home is None:
        raise HTTPException(404, "Boligen findes ikke.")
    return home


@api.get("/homes", response_model=list[HomeRead])
def list_homes(s: Session = Depends(get_session)):
    service.expire_stale(s)
    homes = list(s.exec(select(Home)))
    homes.sort(key=lambda h: (h.status not in ("active", "pending"), -(h.id or 0)))
    return homes


@api.post("/homes", response_model=HomeRead, status_code=202)
def add_home(body: HomeCreate, s: Session = Depends(get_session)):
    if s.exec(select(Home).where(Home.url == body.url)).first():
        raise HTTPException(409, "Den bolig er allerede tilføjet.")
    if service.too_many_adds(s):
        raise HTTPException(429, "Du har tilføjet for mange boliger i dag. Prøv igen i morgen.")
    slug = body.url.rstrip("/").rsplit("/", 1)[-1]
    home = Home(url=body.url, slug=slug, status="pending")
    s.add(home)
    s.add(AddLog())
    s.commit()
    s.refresh(home)
    return home


@api.post("/homes/{home_id}/process", response_model=HomeRead)
def process_home(home_id: int, s: Session = Depends(get_session)):
    """Kaldes af frontenden lige efter tilføj/opdater. Kører hentning + Claude synkront
    (serverless kan ikke køre baggrundsjobs efter svaret) og opdaterer sammenligningen."""
    home = _get_home(s, home_id)
    if not service.claim(s, home_id):
        s.refresh(home)
        return home
    previous = home.raw_snapshot.get("previous_status") if home.raw_snapshot else None
    service.process_home(home_id, previous)
    service.run_comparison()
    s.expire_all()
    return _get_home(s, home_id)


@api.get("/homes/{home_id}", response_model=HomeRead)
def get_home(home_id: int, s: Session = Depends(get_session)):
    return _get_home(s, home_id)


@api.post("/homes/{home_id}/text", response_model=HomeRead)
def home_from_text(home_id: int, body: HomeText, s: Session = Depends(get_session)):
    """Fallback: brugeren indsætter sidens tekst, når Boligsiden blokerer automatisk hentning."""
    home = _get_home(s, home_id)
    if home.status == "pending" and home.status_message == service.PROCESSING:
        raise HTTPException(409, "Boligen hentes allerede – vent et øjeblik.")
    if home.status != "pending":
        home.raw_snapshot = {**(home.raw_snapshot or {}), "previous_status": home.status}
    home.status, home.status_message, home.updated_at = "pending", None, utcnow()
    s.add(home)
    s.commit()
    if not service.claim(s, home_id):
        raise HTTPException(409, "Boligen hentes allerede – vent et øjeblik.")
    previous = home.raw_snapshot.get("previous_status") if home.raw_snapshot else None
    service.process_home(home_id, previous, text=body.text)
    service.run_comparison()
    s.expire_all()
    return _get_home(s, home_id)


@api.patch("/homes/{home_id}", response_model=HomeRead)
def patch_home(home_id: int, body: HomePatch, s: Session = Depends(get_session)):
    home = _get_home(s, home_id)
    for k in body.model_fields_set:
        setattr(home, k, getattr(body, k))
    home.updated_at = utcnow()
    s.add(home)
    s.commit()
    s.refresh(home)
    return home


@api.post("/homes/{home_id}/refresh", response_model=HomeRead, status_code=202)
def refresh_home(home_id: int, s: Session = Depends(get_session)):
    home = _get_home(s, home_id)
    if home.status == "pending":
        return home
    home.raw_snapshot = {**(home.raw_snapshot or {}), "previous_status": home.status}
    home.status, home.status_message, home.updated_at = "pending", None, utcnow()
    s.add(home)
    s.commit()
    s.refresh(home)
    return home


@api.delete("/homes/{home_id}", status_code=204)
def delete_home(home_id: int, s: Session = Depends(get_session)):
    s.delete(_get_home(s, home_id))
    s.commit()
    return Response(status_code=204)


@api.get("/comparison", response_model=ComparisonRead)
def get_comparison(s: Session = Depends(get_session)):
    row = s.exec(select(Comparison).order_by(col(Comparison.id).desc())).first()
    return row or ComparisonRead()


@api.post("/comparison/run", response_model=ComparisonRead)
def run_comparison():
    return service.run_comparison() or ComparisonRead()


@api.get("/stations", response_model=list[StationOut])
def stations():
    return geo.load_stations()


app.include_router(public)
app.include_router(api)


def _static_dir() -> Path | None:
    configured = get_settings().static_dir
    for c in (configured, str(BASE_DIR / "static"), str(BASE_DIR.parent / "frontend/dist/boligjagt/browser")):
        if c and (Path(c) / "index.html").is_file():
            return Path(c)
    return None


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith("api/") or path == "api":
        raise HTTPException(404, "Ikke fundet.")
    root = _static_dir()
    if root is None:
        raise HTTPException(404, "Frontend er ikke bygget.")
    target = (root / path).resolve()
    if path and target.is_file() and target.is_relative_to(root.resolve()):
        return FileResponse(target)
    return FileResponse(root / "index.html")
