"""FastAPI application factory. All routes sit under /api/v1."""

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from atlas.api.errors import ErrorResponse, install_error_handlers
from atlas.api.routes import (
    auth,
    calendar,
    chapters,
    check_ins,
    conversations,
    drawn,
    experiments,
    exports,
    files,
    home,
    insights,
    items,
    journal,
    journeys,
    library,
    medication,
    network,
    noted,
    overlays,
    practices,
    questions,
    review,
    reviews,
    safety_plan,
    schedules,
    settings,
    signals,
    sources,
    therapy,
    timeline,
    topics,
    trials,
    views,
)
from atlas.api.routes import map as map_routes
from atlas.settings import get_settings

API_PREFIX = "/api/v1"

health_router = APIRouter()


@health_router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def create_app() -> FastAPI:
    app = FastAPI(
        title="Mental Atlas",
        version="0.1.0",
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
        redoc_url=None,
        responses={"4XX": {"model": ErrorResponse}},
    )
    install_error_handlers(app)
    # The phone app is a page of its own and calls from there (D-181). It signs in with a
    # token it sends itself. Cookies are not allowed across, so no other sign-in is lent to it.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().app_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["authorization", "content-type"],
        max_age=600,
    )
    app.include_router(health_router, prefix=API_PREFIX, tags=["health"])
    app.include_router(auth.router, prefix=API_PREFIX)
    app.include_router(files.router, prefix=API_PREFIX)
    app.include_router(sources.router, prefix=API_PREFIX)
    app.include_router(trials.router, prefix=API_PREFIX)
    app.include_router(drawn.router, prefix=API_PREFIX)
    app.include_router(map_routes.router, prefix=API_PREFIX)
    app.include_router(views.router, prefix=API_PREFIX)
    app.include_router(review.router, prefix=API_PREFIX)
    # Before the item routes, whose `/{kind}/{id}` paths would otherwise claim these.
    app.include_router(journal.router, prefix=API_PREFIX)
    app.include_router(exports.router, prefix=API_PREFIX)
    app.include_router(therapy.router, prefix=API_PREFIX)
    app.include_router(medication.router, prefix=API_PREFIX)
    app.include_router(signals.router, prefix=API_PREFIX)
    app.include_router(timeline.router, prefix=API_PREFIX)
    app.include_router(calendar.router, prefix=API_PREFIX)
    app.include_router(practices.router, prefix=API_PREFIX)
    app.include_router(journeys.router, prefix=API_PREFIX)
    app.include_router(experiments.router, prefix=API_PREFIX)
    app.include_router(library.router, prefix=API_PREFIX)
    app.include_router(network.router, prefix=API_PREFIX)
    app.include_router(overlays.router, prefix=API_PREFIX)
    app.include_router(reviews.router, prefix=API_PREFIX)
    app.include_router(schedules.router, prefix=API_PREFIX)
    app.include_router(insights.router, prefix=API_PREFIX)
    app.include_router(chapters.router, prefix=API_PREFIX)
    app.include_router(items.router, prefix=API_PREFIX)
    app.include_router(noted.router, prefix=API_PREFIX)
    app.include_router(settings.router, prefix=API_PREFIX)
    app.include_router(topics.router, prefix=API_PREFIX)
    app.include_router(home.router, prefix=API_PREFIX)
    app.include_router(questions.router, prefix=API_PREFIX)
    app.include_router(conversations.router, prefix=API_PREFIX)
    app.include_router(safety_plan.router, prefix=API_PREFIX)
    app.include_router(check_ins.router, prefix=API_PREFIX)
    return app


app = create_app()
