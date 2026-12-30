from typing import Generator, Iterable, Sequence, Tuple, Union
from pathlib import Path
from .decorators import make_validator

_END = object()
_ONE_SHOT_MSG = "Argument can only be iterated once, checking it would use it up. Pass e.g. a list instead!"


@make_validator
def is_file(file: Union[str, Path]) -> None:
    """check if file is a file"""
    if not Path(file).resolve().is_file():
        raise TypeError(f"File {str(file)} does not exist!")


def _is_container_of(container: type, type_: Union[type, Tuple[type]]):
    @make_validator
    def check_fn(arg):
        if not isinstance(arg, container):
            raise TypeError("Argument has to be an iterable!")
        if isinstance(arg, Generator):
            raise TypeError(_ONE_SHOT_MSG)
        is_empty = True
        for a in arg:
            is_empty = False
            if not isinstance(a, type_):
                raise TypeError(
                    f"Argument has to be a sequence with elements of type {type_},"
                    + f"but an element with type {type(a)} occured"
                )
        # map, zip, files, ... are used up now, but some iterators start over on iter()
        if not is_empty and iter(arg) is arg and next(iter(arg), _END) is _END:
            raise TypeError(_ONE_SHOT_MSG)

    return check_fn


def is_iterable_of(type_: Union[type, Tuple[type]]):
    return _is_container_of(Iterable, type_)


def is_sequence_of(type_: Union[type, Tuple[type]]):
    return _is_container_of(Sequence, type_)


@make_validator
def is_num_as_str(number: str):
    """validator checking if argument is a number written as a string"""
    if not isinstance(number, str):
        raise TypeError(f"{number} is not of type str but of type {type(number)}")
    float(number)  # fails if not possible
