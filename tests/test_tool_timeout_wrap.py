"""Tests for tool-timeout-wrap-py.

These tests use only the Python standard library (``unittest``) so they can be
run without installing any third-party dependencies::

    python3 -m unittest discover -s tests
"""

import os
import sys
import time
import unittest

# Make ``src/`` importable when the tests are run directly from a source
# checkout (i.e. without first installing the package).
_SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
if os.path.isdir(_SRC) and _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from tool_timeout_wrap import (  # noqa: E402
    ToolTimeoutError,
    TimeoutRegistry,
    timeout,
    with_timeout,
)


class TimeoutDecoratorTests(unittest.TestCase):
    def test_fast_function_returns_normally(self):
        @timeout(5.0, tool_name="fast")
        def fast():
            return 42

        self.assertEqual(fast(), 42)

    def test_timeout_raises_on_slow_function(self):
        @timeout(0.1, tool_name="slow_fn")
        def slow():
            time.sleep(10)
            return "never"

        with self.assertRaises(ToolTimeoutError) as ctx:
            slow()
        self.assertEqual(ctx.exception.tool_name, "slow_fn")
        self.assertEqual(ctx.exception.timeout, 0.1)
        self.assertIn("slow_fn", str(ctx.exception))

    def test_timeout_uses_function_name_as_default(self):
        @timeout(0.1)
        def my_tool():
            time.sleep(10)

        with self.assertRaises(ToolTimeoutError) as ctx:
            my_tool()
        self.assertEqual(ctx.exception.tool_name, "my_tool")

    def test_timeout_passes_args(self):
        @timeout(5.0)
        def add(a, b):
            return a + b

        self.assertEqual(add(3, 4), 7)

    def test_timeout_passes_kwargs(self):
        @timeout(5.0)
        def greet(name="World"):
            return f"Hello, {name}!"

        self.assertEqual(greet(name="Alice"), "Hello, Alice!")

    def test_timeout_returns_none_when_function_returns_none(self):
        @timeout(5.0)
        def nothing():
            return None

        self.assertIsNone(nothing())

    def test_timeout_propagates_inner_exception(self):
        @timeout(5.0)
        def boom():
            raise ValueError("kaboom")

        with self.assertRaises(ValueError) as ctx:
            boom()
        self.assertEqual(str(ctx.exception), "kaboom")

    def test_timeout_preserves_function_metadata(self):
        @timeout(5.0)
        def documented():
            """A docstring."""
            return 1

        self.assertEqual(documented.__name__, "documented")
        self.assertEqual(documented.__doc__, "A docstring.")

    def test_timeout_rejects_zero(self):
        @timeout(0)
        def fn():
            return 1

        with self.assertRaises(ValueError):
            fn()

    def test_timeout_rejects_negative(self):
        @timeout(-2.5)
        def fn():
            return 1

        with self.assertRaises(ValueError):
            fn()


class WithTimeoutTests(unittest.TestCase):
    def test_with_timeout_success(self):
        def compute():
            return 99

        self.assertEqual(with_timeout(compute, 5.0), 99)

    def test_with_timeout_raises(self):
        def slow():
            time.sleep(10)

        with self.assertRaises(ToolTimeoutError):
            with_timeout(slow, 0.1)

    def test_with_timeout_passes_args(self):
        def add(a, b):
            return a + b

        self.assertEqual(with_timeout(add, 5.0, 10, b=5), 15)

    def test_with_timeout_uses_function_name(self):
        def my_fn():
            time.sleep(10)

        with self.assertRaises(ToolTimeoutError) as ctx:
            with_timeout(my_fn, 0.1)
        self.assertEqual(ctx.exception.tool_name, "my_fn")

    def test_with_timeout_rejects_negative(self):
        def fn():
            return 1

        with self.assertRaises(ValueError):
            with_timeout(fn, -1.0)


class ToolTimeoutErrorTests(unittest.TestCase):
    def test_timeout_error_is_timeout_error(self):
        err = ToolTimeoutError("my_tool", 2.0)
        self.assertIsInstance(err, TimeoutError)

    def test_timeout_error_attributes(self):
        err = ToolTimeoutError("search", 3.5)
        self.assertEqual(err.tool_name, "search")
        self.assertEqual(err.timeout, 3.5)
        self.assertIn("search", str(err))
        self.assertIn("3.5", str(err))


class TimeoutRegistryTests(unittest.TestCase):
    def test_registry_default_timeout(self):
        reg = TimeoutRegistry(default_timeout=10.0)
        self.assertEqual(reg.get("unknown_tool"), 10.0)

    def test_registry_default_timeout_is_30(self):
        reg = TimeoutRegistry()
        self.assertEqual(reg.default_timeout, 30.0)

    def test_registry_set_and_get(self):
        reg = TimeoutRegistry(default_timeout=10.0)
        reg.set("fast_tool", 2.0)
        self.assertEqual(reg.get("fast_tool"), 2.0)
        self.assertEqual(reg.get("other_tool"), 10.0)

    def test_registry_set_chaining(self):
        reg = TimeoutRegistry()
        result = reg.set("a", 1.0).set("b", 2.0)
        self.assertIs(result, reg)
        self.assertEqual(reg.get("a"), 1.0)
        self.assertEqual(reg.get("b"), 2.0)

    def test_registry_instances_have_independent_state(self):
        reg1 = TimeoutRegistry()
        reg2 = TimeoutRegistry()
        reg1.set("tool", 1.0)
        self.assertEqual(reg1.get("tool"), 1.0)
        # reg2 must not see reg1's registration.
        self.assertEqual(reg2.get("tool"), reg2.default_timeout)

    def test_registry_wrap_success(self):
        reg = TimeoutRegistry(default_timeout=5.0)

        @reg.wrap("search")
        def search():
            return "results"

        self.assertEqual(search(), "results")

    def test_registry_wrap_raises(self):
        reg = TimeoutRegistry(default_timeout=5.0)
        reg.set("slow_op", 0.1)

        @reg.wrap("slow_op")
        def slow_op():
            time.sleep(10)

        with self.assertRaises(ToolTimeoutError) as ctx:
            slow_op()
        self.assertEqual(ctx.exception.timeout, 0.1)

    def test_registry_call_success(self):
        reg = TimeoutRegistry(default_timeout=5.0)

        def compute():
            return "done"

        self.assertEqual(reg.call("compute", compute), "done")

    def test_registry_call_raises(self):
        reg = TimeoutRegistry(default_timeout=5.0)
        reg.set("slow", 0.1)

        def slow():
            time.sleep(10)

        with self.assertRaises(ToolTimeoutError) as ctx:
            reg.call("slow", slow)
        self.assertEqual(ctx.exception.tool_name, "slow")

    def test_registry_call_passes_args(self):
        reg = TimeoutRegistry(default_timeout=5.0)

        def add(a, b):
            return a + b

        self.assertEqual(reg.call("add", add, 2, b=3), 5)

    def test_registry_wrap_resolves_timeout_at_call_time(self):
        """Updating the registry after decoration must affect later calls."""
        reg = TimeoutRegistry(default_timeout=5.0)

        @reg.wrap("op")
        def op():
            time.sleep(10)
            return "never"

        # Tighten the limit *after* the function was wrapped.
        reg.set("op", 0.1)
        with self.assertRaises(ToolTimeoutError) as ctx:
            op()
        self.assertEqual(ctx.exception.tool_name, "op")
        self.assertEqual(ctx.exception.timeout, 0.1)


if __name__ == "__main__":
    unittest.main()
