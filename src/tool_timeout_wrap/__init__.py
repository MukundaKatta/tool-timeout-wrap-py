"""tool-timeout-wrap-py — per-tool timeout enforcement for LLM tool calls."""

from __future__ import annotations

import functools
import queue
import threading
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Tuple, TypeVar

T = TypeVar("T")


class ToolTimeoutError(TimeoutError):
    """Raised when a tool call exceeds its allowed execution time."""

    def __init__(self, tool_name: str, timeout: float) -> None:
        self.tool_name = tool_name
        self.timeout = timeout
        super().__init__(f"Tool '{tool_name}' timed out after {timeout}s.")


def _run_with_timeout(
    fn: Callable[..., T],
    seconds: float,
    tool_name: str,
    args: Tuple[Any, ...],
    kwargs: Dict[str, Any],
) -> T:
    """Run fn(*args, **kwargs) in a daemon thread; raise ToolTimeoutError on timeout.

    The work runs in a separate daemon thread and the caller waits up to
    *seconds* for a result. On timeout a :class:`ToolTimeoutError` is raised; the
    underlying thread is *not* forcibly terminated (Python provides no safe way
    to do so), so the timeout is most effective for I/O-bound work that releases
    the GIL.
    """
    if seconds <= 0:
        raise ValueError(f"timeout for '{tool_name}' must be positive, got {seconds}")
    result_q: "queue.Queue[Tuple[str, Any]]" = queue.Queue(maxsize=1)

    def target():
        try:
            result_q.put(("ok", fn(*args, **kwargs)))
        except Exception as exc:  # noqa: BLE001
            result_q.put(("err", exc))

    t = threading.Thread(target=target, daemon=True)
    t.start()
    try:
        kind, value = result_q.get(timeout=seconds)
    except queue.Empty:
        raise ToolTimeoutError(tool_name, seconds) from None
    if kind == "err":
        raise value
    return value


def timeout(
    seconds: float, tool_name: str = ""
) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """
    Decorator that enforces a per-call timeout on a tool function.

    Args:
        seconds: Maximum allowed execution time in seconds. Must be positive.
        tool_name: Optional label used in the ToolTimeoutError message. Defaults
            to the wrapped function's ``__name__``.

    Raises:
        ToolTimeoutError: If the function does not complete within *seconds*.
        ValueError: If *seconds* is not positive (raised when the wrapped
            function is called).

    Example::

        @timeout(5.0, tool_name="search_web")
        def search_web(query: str) -> list[str]:
            ...
    """

    def decorator(fn: Callable[..., T]) -> Callable[..., T]:
        name = tool_name or fn.__name__

        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> T:
            return _run_with_timeout(fn, seconds, name, args, kwargs)

        return wrapper

    return decorator


def with_timeout(
    fn: Callable[..., T], seconds: float, *args: Any, **kwargs: Any
) -> T:
    """
    Call *fn* with *args*/*kwargs* and enforce a timeout.

    Args:
        fn: The callable to run.
        seconds: Maximum allowed execution time in seconds.
        *args: Positional args forwarded to *fn*.
        **kwargs: Keyword args forwarded to *fn*.

    Returns:
        The return value of *fn*.

    Raises:
        ToolTimeoutError: If *fn* does not complete within *seconds*.
    """
    return _run_with_timeout(fn, seconds, fn.__name__, args, kwargs)


@dataclass
class TimeoutRegistry:
    """
    Registry of per-tool timeout limits.

    Example::

        registry = TimeoutRegistry(default_timeout=10.0)
        registry.set("slow_tool", 30.0)
        registry.set("fast_tool", 2.0)

        @registry.wrap("slow_tool")
        def slow_tool():
            ...
    """

    default_timeout: float = 30.0
    _timeouts: Dict[str, float] = field(default_factory=dict)

    def set(self, tool_name: str, seconds: float) -> "TimeoutRegistry":
        """Register a timeout for a specific tool."""
        self._timeouts[tool_name] = seconds
        return self

    def get(self, tool_name: str) -> float:
        """Return the timeout for a tool, falling back to default."""
        return self._timeouts.get(tool_name, self.default_timeout)

    def wrap(
        self, tool_name: str
    ) -> Callable[[Callable[..., T]], Callable[..., T]]:
        """Decorator that applies the registered timeout for *tool_name*.

        The timeout is resolved at call time, so updating the registry with
        :meth:`set` after decoration is honored on subsequent calls.
        """

        def decorator(fn: Callable[..., T]) -> Callable[..., T]:
            @functools.wraps(fn)
            def wrapper(*args: Any, **kwargs: Any) -> T:
                return _run_with_timeout(
                    fn, self.get(tool_name), tool_name, args, kwargs
                )

            return wrapper

        return decorator

    def call(
        self, tool_name: str, fn: Callable[..., T], *args: Any, **kwargs: Any
    ) -> T:
        """Call *fn* under the timeout registered for *tool_name*."""
        limit = self.get(tool_name)
        return _run_with_timeout(fn, limit, tool_name, args, kwargs)


__all__ = ["ToolTimeoutError", "timeout", "with_timeout", "TimeoutRegistry"]
