import inspect
from functools import wraps
from typing import Any, Callable

from .helpers import build_checks


def check_types(func=None, /, **override_kwargs):
    """Decorator to automatically check input types of a function based on type annotation

    Can be used as ``@check_types`` or ``@check_types(param=override)``. An override replaces
    the type hint of a parameter and is a type, a tuple of types, a validator function, or
    ``SkipTypeCheck`` / ``None`` to accept every value.

    Raises
    ------
    TypeError
        when decorating, if an override is empty or names an unknown parameter, or if a type
        hint cannot be checked. When calling (for async functions: when awaiting), if an
        argument is not valid.
    """

    def decorate(func):
        positional, keyword, other_keyword = build_checks(func, override_kwargs)

        def fail(name, value, required):
            raise TypeError(
                f"TypeError for Parameter {name}: input_type: {type(value)}: required: {required}\n"
                + "Make sure your custom validator did not fail if you used one!"
            )

        def verify(args, kwargs):
            for (name, (check, required)), value in zip(positional, args):
                if not check(value):
                    fail(name, value, required)
            for name, value in kwargs.items():
                check, required = keyword.get(name, other_keyword)
                if not check(value):
                    fail(name, value, required)

        if inspect.iscoroutinefunction(func):
            # has to be a coroutine function itself to be recognised as one
            @wraps(func)
            async def inner(*args, **kwargs):
                verify(args, kwargs)
                return await func(*args, **kwargs)

        else:

            @wraps(func)
            def inner(*args, **kwargs):
                verify(args, kwargs)
                return func(*args, **kwargs)

        return inner

    return decorate if func is None else decorate(func)


def make_validator(func: Callable[[Any], None]) -> Callable[[Any], bool]:
    """takes in function that raises error for wrong type and makes it return
    True if no exception occurs"""

    @wraps(func)
    def inner(*args, **kwargs):
        func(*args, **kwargs)
        return True

    return inner
