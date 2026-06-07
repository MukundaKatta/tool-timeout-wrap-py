"""Tests for tool-timeout-wrap-py."""

import time
import pytest
from tool_timeout_wrap import ToolTimeoutError, timeout, with_timeout, TimeoutRegistry


def test_fast_function_returns_normally():
    @timeout(5.0, tool_name="fast")
    def fast():
        return 42

    assert fast() == 42


def test_timeout_raises_on_slow_function():
    @timeout(0.1, tool_name="slow_fn")
    def slow():
        time.sleep(10)
        return "never"

    with pytest.raises(ToolTimeoutError) as exc_info:
        slow()
    assert exc_info.value.tool_name == "slow_fn"
    assert exc_info.value.timeout == 0.1
    assert "slow_fn" in str(exc_info.value)


def test_timeout_uses_function_name_as_default():
    @timeout(0.1)
    def my_tool():
        time.sleep(10)

    with pytest.raises(ToolTimeoutError) as exc_info:
        my_tool()
    assert exc_info.value.tool_name == "my_tool"


def test_timeout_passes_args():
    @timeout(5.0)
    def add(a, b):
        return a + b

    assert add(3, 4) == 7


def test_timeout_passes_kwargs():
    @timeout(5.0)
    def greet(name="World"):
        return f"Hello, {name}!"

    assert greet(name="Alice") == "Hello, Alice!"


def test_with_timeout_success():
    def compute():
        return 99

    result = with_timeout(compute, 5.0)
    assert result == 99


def test_with_timeout_raises():
    def slow():
        time.sleep(10)

    with pytest.raises(ToolTimeoutError):
        with_timeout(slow, 0.1)


def test_with_timeout_passes_args():
    def add(a, b):
        return a + b

    assert with_timeout(add, 5.0, 10, b=5) == 15


def test_timeout_error_is_timeout_error():
    err = ToolTimeoutError("my_tool", 2.0)
    assert isinstance(err, TimeoutError)


# TimeoutRegistry tests


def test_registry_default_timeout():
    reg = TimeoutRegistry(default_timeout=10.0)
    assert reg.get("unknown_tool") == 10.0


def test_registry_set_and_get():
    reg = TimeoutRegistry(default_timeout=10.0)
    reg.set("fast_tool", 2.0)
    assert reg.get("fast_tool") == 2.0
    assert reg.get("other_tool") == 10.0


def test_registry_set_chaining():
    reg = TimeoutRegistry()
    result = reg.set("a", 1.0).set("b", 2.0)
    assert result is reg
    assert reg.get("a") == 1.0
    assert reg.get("b") == 2.0


def test_registry_wrap_success():
    reg = TimeoutRegistry(default_timeout=5.0)

    @reg.wrap("search")
    def search():
        return "results"

    assert search() == "results"


def test_registry_wrap_raises():
    reg = TimeoutRegistry(default_timeout=5.0)
    reg.set("slow_op", 0.1)

    @reg.wrap("slow_op")
    def slow_op():
        time.sleep(10)

    with pytest.raises(ToolTimeoutError) as exc_info:
        slow_op()
    assert exc_info.value.timeout == 0.1


def test_registry_call_success():
    reg = TimeoutRegistry(default_timeout=5.0)

    def compute():
        return "done"

    assert reg.call("compute", compute) == "done"


def test_registry_call_raises():
    reg = TimeoutRegistry(default_timeout=5.0)
    reg.set("slow", 0.1)

    def slow():
        time.sleep(10)

    with pytest.raises(ToolTimeoutError) as exc_info:
        reg.call("slow", slow)
    assert exc_info.value.tool_name == "slow"


def test_registry_wrap_resolves_timeout_at_call_time():
    """Updating the registry after decoration must affect later calls."""
    reg = TimeoutRegistry(default_timeout=5.0)

    @reg.wrap("op")
    def op():
        time.sleep(10)
        return "never"

    # Tighten the limit *after* the function was wrapped.
    reg.set("op", 0.1)
    with pytest.raises(ToolTimeoutError) as exc_info:
        op()
    assert exc_info.value.tool_name == "op"
    assert exc_info.value.timeout == 0.1


# Non-positive timeout validation


def test_timeout_rejects_zero():
    @timeout(0)
    def fn():
        return 1

    with pytest.raises(ValueError):
        fn()


def test_with_timeout_rejects_negative():
    def fn():
        return 1

    with pytest.raises(ValueError):
        with_timeout(fn, -1.0)
