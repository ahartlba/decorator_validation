"""Turns type hints and overrides into check functions, once per decorated function"""

import inspect
import sys
from functools import lru_cache
from typing import Any, Callable, Dict, ForwardRef, List, Literal, Tuple, Union, get_args, get_origin

from .types import SkipTypeCheck

Check = Callable[[Any], Any]
CheckInfo = Tuple[Check, Any]  # check and what it requires, for the error message

_UNIONS: List[Any] = [Union]
_SIGNATURE_OPTIONS: Dict[str, Any] = {}
if sys.version_info >= (3, 10):
    from types import UnionType

    _UNIONS.append(UnionType)
if sys.version_info >= (3, 14):
    from annotationlib import Format

    # annotations are lazy and may name things that do not exist yet
    _SIGNATURE_OPTIONS["annotation_format"] = Format.FORWARDREF


def _accept(value: Any) -> bool:
    return True


def _compile(hint: Any, namespace: Dict[str, Any]) -> Check:
    """Build the check for a hint, raises if that is not possible"""
    origin = get_origin(hint)
    if isinstance(hint, str):
        return _compile(eval(hint, namespace), namespace)
    if isinstance(hint, ForwardRef):
        if sys.version_info >= (3, 14):
            return _compile(hint.evaluate(globals=namespace), namespace)
        return _compile(hint.__forward_arg__, namespace)
    if hint is Any:
        return _accept
    if hasattr(hint, "__metadata__"):  # Annotated[X, ...]
        return _compile(hint.__origin__, namespace)
    if hasattr(hint, "__supertype__"):  # NewType
        return _compile(hint.__supertype__, namespace)
    if isinstance(hint, tuple) or origin in _UNIONS:
        checks = [_compile(member, namespace) for member in (hint if isinstance(hint, tuple) else get_args(hint))]
        return lambda value: any(check(value) for check in checks)
    if origin is Literal:
        # compare types too, since 1 == True == 1.0
        return lambda value: any(type(value) is type(arg) and value == arg for arg in get_args(hint))

    # list[int] is checked as list, elements are not looked at
    cls = type(None) if hint is None else origin or hint
    isinstance(None, cls)  # raises TypeError if cls does not support isinstance
    return lambda value: isinstance(value, cls)


def _check_hint(name: str, hint: Any, namespace: Dict[str, Any], defer: bool = True) -> Check:
    try:
        return _compile(hint, namespace)
    except Exception as e:
        if defer and isinstance(e, (NameError, AttributeError)):
            # the name may be defined later, e.g. a method annotated with its own class: resolve on first use
            resolve = lru_cache(maxsize=None)(lambda: _check_hint(name, hint, namespace, defer=False))
            return lambda value: resolve()(value)
        raise TypeError(
            f"Cannot check parameter {name}: unsupported type hint {hint!r} ({e}). "
            "Override it with a type or a validator, or use SkipTypeCheck."
        ) from None


def _check_override(name: str, override: Any, namespace: Dict[str, Any]) -> Check:
    if override == ():
        raise TypeError(f"Override of parameter {name} is empty, so it would reject every value")
    if override is None or override is SkipTypeCheck or isinstance(override, tuple) and SkipTypeCheck in override:
        return _accept
    is_hint = override is Any or isinstance(override, (type, tuple)) or get_origin(override) is not None
    if callable(override) and not is_hint:
        return override
    return _check_hint(name, override, namespace)


def build_checks(func: Callable, overrides: Dict[str, Any]) -> Tuple[List[Tuple[str, CheckInfo]], Dict, CheckInfo]:
    """Returns the checks in order of the signature, the checks for keyword arguments
    by name, and the check for all other keyword arguments"""
    params = inspect.signature(func, **_SIGNATURE_OPTIONS).parameters
    unwrapped = inspect.unwrap(func)
    module = sys.modules.get(getattr(unwrapped, "__module__", None))
    namespace = getattr(unwrapped, "__globals__", None) or getattr(module, "__dict__", {})

    infos: Dict[str, CheckInfo] = {}
    for name, override in overrides.items():
        required = (override,) if isinstance(override, type) else override
        infos[name] = (_check_override(name, override, namespace), required)
    for name, param in params.items():
        if name not in infos:
            hint = param.annotation
            infos[name] = (_accept if hint is param.empty else _check_hint(name, hint, namespace), hint)

    # with **kwargs, overrides may name arguments that are not in the signature
    unknown = [name for name in overrides if name not in params]
    var_keyword = [name for name, param in params.items() if param.kind is param.VAR_KEYWORD]
    if unknown and not var_keyword:
        raise TypeError(f"Cannot override unknown parameter(s) {', '.join(unknown)} of {func!r}")

    keywords = [name for name, p in params.items() if p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)]
    return (
        [(name, infos[name]) for name in params],
        {name: infos[name] for name in keywords + unknown},
        infos[var_keyword[0]] if var_keyword else (_accept, None),
    )
