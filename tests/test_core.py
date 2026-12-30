"""Edge cases of check_types: signatures, supported hints and overrides"""

import asyncio
import inspect
import unittest
from typing import Any, Callable, Dict, List, Literal, NewType, Optional, Protocol, Tuple, TypeVar, Union

from decorator_validation import SkipTypeCheck, check_types
from decorator_validation.std_validators import is_iterable_of

T = TypeVar("T")
UserId = NewType("UserId", int)


class NotRuntime(Protocol):
    def method(self):
        ...


def with_hint(hint):
    def foo(a):
        return a

    foo.__annotations__ = {"a": hint}
    return check_types(foo)


class TestHints(unittest.TestCase):
    def test_supported(self):
        # hint, valid values, invalid values
        cases = [
            (int, [1, True], ["x", None]),
            (Any, [1, None], []),
            (None, [None], [0]),
            (List[int], [[1], ["not looked at"]], [(1,)]),
            (Dict, [{}], [[]]),
            (Tuple[int, ...], [(1,)], [[1]]),
            (Callable[[int], int], [abs], [1]),
            (Optional[int], [None, 1], ["x"]),
            (Union[List[int], str], [[1], "x"], [1]),
            (Union[Any, int], ["x"], []),
            (Literal["x", 1], ["x", 1], ["y", True, 1.0]),
            (Optional[Literal["x"]], ["x", None], ["y"]),
            (UserId, [1], ["x"]),
            ((int, str), [1, "x"], [1.0]),
            ("int", [1], ["x"]),
            ("Optional[List[int]]", [None, [1]], ["x"]),
            (List["Missing"], [[1]], [1]),  # noqa: F821
            (Union["int", None], [1, None], ["x"]),
        ]
        for hint, valid, invalid in cases:
            with self.subTest(hint=hint):
                try:
                    foo = with_hint(hint)
                except TypeError as e:
                    self.fail(e)
                for value in valid:
                    self.assertEqual(foo(value), value)
                    self.assertEqual(foo(a=value), value)
                for value in invalid:
                    with self.assertRaisesRegex(TypeError, "for Parameter a"):
                        foo(value)
                    with self.assertRaisesRegex(TypeError, "for Parameter a"):
                        foo(a=value)

    def test_unsupported_raises_when_decorating(self):
        for hint in (T, NotRuntime, 5, "not valid python"):
            with self.subTest(hint=hint), self.assertRaisesRegex(TypeError, "Cannot check parameter a"):
                with_hint(hint)

    def test_unsupported_can_be_overridden(self):
        @check_types(a=SkipTypeCheck, b=int)
        def foo(a: T, b: T):
            return a

        self.assertEqual(foo("x", 1), "x")

    def test_own_class_as_string(self):
        class Unrelated:
            pass

        self.assertTrue(Node().link(Node()))
        with self.assertRaisesRegex(TypeError, "for Parameter other"):
            Node().link(Unrelated())

    def test_name_that_never_exists(self):
        @check_types
        def foo(a: int, b: "Missing" = None):  # noqa: F821
            return a

        self.assertEqual(foo(1), 1)
        with self.assertRaisesRegex(TypeError, "Cannot check parameter b"):
            foo(1, 2)


class Node:
    @check_types
    def link(self, other: "Node"):
        return True


class TestSignatures(unittest.TestCase):
    def test_var_keyword(self):
        @check_types
        def foo(a: str = "", **options: int):
            return options

        self.assertEqual(foo(b=1), {"b": 1})
        for kwargs in ({"b": "x"}, {"options": "x"}, {"a": 1}):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(TypeError, "for Parameter"):
                foo(**kwargs)

    def test_override_inside_var_keyword(self):
        @check_types(b=int)
        def foo(**options):
            return options

        self.assertEqual(foo(b=1, c="x"), {"b": 1, "c": "x"})
        with self.assertRaisesRegex(TypeError, "for Parameter b"):
            foo(b="x")

    def test_positional_only_name_reused_in_var_keyword(self):
        @check_types
        def foo(a: int, /, **options: str):
            return a, options

        self.assertEqual(foo(1, a="x"), (1, {"a": "x"}))

    def test_annotations_of_wrapped_and_callable_objects(self):
        @check_types
        class Point:
            def __init__(self, x: "int"):
                self.x = x

        self.assertEqual(Point(1).x, 1)
        with self.assertRaisesRegex(TypeError, "for Parameter x"):
            Point("1")

    def test_first_var_positional_is_checked(self):
        @check_types
        def foo(*args: int):
            return args

        self.assertEqual(foo(1, 2), (1, 2))
        with self.assertRaisesRegex(TypeError, "for Parameter args"):
            foo("x")

    def test_unknown_keyword(self):
        @check_types
        def foo(a: int):
            return a

        with self.assertRaisesRegex(TypeError, "unexpected keyword argument 'b'"):
            foo(1, b=2)

    def test_async(self):
        @check_types
        async def foo(a: int):
            return a

        self.assertTrue(inspect.iscoroutinefunction(foo))
        self.assertEqual(asyncio.run(foo(1)), 1)
        with self.assertRaisesRegex(TypeError, "for Parameter a"):
            asyncio.run(foo("x"))

    def test_metadata_is_kept(self):
        @check_types
        def foo(a: int) -> int:
            """doc"""
            return a

        self.assertEqual((foo.__name__, foo.__doc__), ("foo", "doc"))
        self.assertEqual(list(inspect.signature(foo).parameters), ["a"])


class TestOverrides(unittest.TestCase):
    def test_unknown_name(self):
        with self.assertRaisesRegex(TypeError, "typo"):

            @check_types(typo=int)
            def foo(a: int):
                return a

    def test_empty(self):
        with self.assertRaisesRegex(TypeError, "parameter a is empty"):

            @check_types(a=())
            def foo(a: int):
                return a

    def test_falsy_validator_is_used(self):
        class Rules(list):
            def __call__(self, value):
                return value > 0

        @check_types(a=Rules())
        def foo(a: int):
            return a

        for call in (lambda: foo(-1), lambda: foo(a=-1)):
            with self.assertRaisesRegex(TypeError, "for Parameter a"):
                call()

    def test_parameters_named_like_internals(self):
        @check_types(func=callable, self=int, cls=int)
        def foo(func, self, cls):
            return "called"

        self.assertEqual(foo(abs, 1, 1), "called")
        with self.assertRaises(TypeError):
            foo(1, 1, 1)

    def test_skipped(self):
        for override in (None, SkipTypeCheck, (SkipTypeCheck,), (int, SkipTypeCheck), Any):
            with self.subTest(override=override):

                @check_types(a=override)
                def foo(a: int):
                    return a

                self.assertEqual(foo("x"), "x")
                self.assertEqual(foo(a="x"), "x")

    def test_union(self):
        @check_types(a=Union[int, str])
        def foo(a):
            return a

        self.assertEqual(foo(1), 1)
        with self.assertRaisesRegex(TypeError, "for Parameter a"):
            foo(1.0)

    def test_validator_result_and_exception(self):
        def positive(value):
            if value == 0:
                raise ValueError("zero")
            return value > 0

        @check_types(a=positive)
        def foo(a: int):
            return a

        self.assertEqual(foo(1), 1)
        with self.assertRaisesRegex(TypeError, "for Parameter a"):
            foo(-1)
        with self.assertRaisesRegex(ValueError, "zero"):
            foo(0)


class TestOneShotIterables(unittest.TestCase):
    def test_rejected(self):
        for one_shot in ((i for i in range(3)), (i for i in ()), map(int, "12"), iter([1])):
            with self.subTest(one_shot=one_shot), self.assertRaisesRegex(TypeError, "iterated once"):
                is_iterable_of(int)(one_shot)

    def test_reusable(self):
        for reusable in ([1], (), {1}, range(3), {1: 2}.keys()):
            with self.subTest(reusable=reusable):
                self.assertTrue(is_iterable_of(int)(reusable))


if __name__ == "__main__":
    unittest.main()
