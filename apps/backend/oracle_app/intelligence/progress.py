from collections.abc import Awaitable, Callable
from contextvars import ContextVar

progress_reporter: ContextVar[Callable[[str], Awaitable[None]] | None] = ContextVar(
    "intelligence_progress_reporter", default=None
)


async def report_progress(message: str):
    reporter = progress_reporter.get()
    if reporter is not None:
        await reporter(message)
