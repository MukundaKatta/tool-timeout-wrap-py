# tool-timeout-wrap-py

Per-tool timeout enforcement for LLM tool calls. Wraps tool functions and raises a clear `ToolTimeoutError` if they exceed their time limit.

## Install

```bash
pip install tool-timeout-wrap-py
```

## Usage

```python
from tool_timeout_wrap import timeout, with_timeout, ToolTimeoutError, TimeoutRegistry

# Decorator
@timeout(5.0, tool_name="search_web")
def search_web(query: str) -> list[str]:
    return requests.get("...").json()

# Raises ToolTimeoutError after 5 seconds
try:
    results = search_web("python typing")
except ToolTimeoutError as e:
    print(f"{e.tool_name} timed out after {e.timeout}s")

# One-shot call with timeout
result = with_timeout(search_web, 5.0, "python typing")

# Registry — manage timeouts centrally
registry = TimeoutRegistry(default_timeout=30.0)
registry.set("slow_tool", 60.0)
registry.set("fast_tool", 2.0)

@registry.wrap("slow_tool")
def slow_tool():
    ...

# Direct call through registry
registry.call("fast_tool", my_fn, arg1, kwarg=val)
```

## License

MIT
