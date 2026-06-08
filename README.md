# tool-timeout-wrap-py

Per-tool timeout enforcement for LLM tool calls. Wrap tool functions and raise a
clear `ToolTimeoutError` if they exceed their time limit, so a single slow or
hung tool can't stall your agent loop.

- No third-party dependencies — pure standard library.
- Works on any synchronous callable: HTTP calls, shell commands, DB queries, etc.
- Three entry points: a `@timeout` decorator, a `with_timeout` one-shot helper,
  and a `TimeoutRegistry` for managing limits centrally.

## Install

```bash
pip install tool-timeout-wrap-py
```

Requires Python 3.9+.

## Usage

### Decorator

```python
import time
from tool_timeout_wrap import timeout, ToolTimeoutError

@timeout(5.0, tool_name="search_web")
def search_web(query: str) -> str:
    time.sleep(10)          # pretend this hangs
    return "results"

try:
    results = search_web("python typing")
except ToolTimeoutError as e:
    print(f"{e.tool_name} timed out after {e.timeout}s")
    # -> search_web timed out after 5.0s
```

If `tool_name` is omitted, the wrapped function's `__name__` is used in the error
message.

### One-shot call

Use `with_timeout` when you don't want to decorate the function ahead of time —
for example when the callable is chosen at runtime:

```python
from tool_timeout_wrap import with_timeout

result = with_timeout(some_fn, 5.0, "arg1", keyword="value")
```

### Registry

`TimeoutRegistry` lets you manage per-tool limits in one place and resolve them at
call time, which is convenient when tool names come from an LLM:

```python
from tool_timeout_wrap import TimeoutRegistry

registry = TimeoutRegistry(default_timeout=30.0)
registry.set("slow_tool", 60.0).set("fast_tool", 2.0)

# As a decorator — the limit is looked up on every call, so updating the
# registry later is honored.
@registry.wrap("slow_tool")
def slow_tool():
    ...

# Or dispatch dynamically by name:
output = registry.call("fast_tool", my_fn, arg1, kwarg=value)

# Tools with no explicit limit fall back to default_timeout.
registry.get("unregistered_tool")  # -> 30.0
```

## API

| Object | Description |
| --- | --- |
| `timeout(seconds, tool_name="")` | Decorator enforcing a per-call timeout. Raises `ToolTimeoutError` if the call exceeds `seconds`. |
| `with_timeout(fn, seconds, *args, **kwargs)` | Run `fn(*args, **kwargs)` under a timeout and return its result. |
| `TimeoutRegistry(default_timeout=30.0)` | Central store of per-tool limits. Methods: `set(name, seconds)` (chainable), `get(name)`, `wrap(name)` (decorator), `call(name, fn, *args, **kwargs)`. |
| `ToolTimeoutError` | Subclass of the built-in `TimeoutError`. Exposes `.tool_name` and `.timeout` attributes. |

All timeouts must be **positive**; passing `0` or a negative value raises
`ValueError` when the wrapped function is invoked.

## How it works & caveats

Each wrapped call runs the target function in a **daemon thread** and waits up to
`seconds` for a result. This means:

- Exceptions raised inside the function propagate to the caller unchanged.
- On timeout, `ToolTimeoutError` is raised, but the underlying thread is **not
  forcibly killed** — Python provides no safe way to do so. If the function is
  stuck in pure-Python CPU-bound work that ignores cooperative cancellation, the
  thread keeps running in the background until it finishes on its own. The
  timeout is therefore most effective for I/O-bound tool calls (network, disk,
  subprocess) that release the GIL.
- Because the work runs in a separate thread, the wrapped function should be
  thread-safe.

## Development

Run the test suite with the standard library (no third-party deps required):

```bash
python -m unittest discover -s tests -v
```

## License

MIT
