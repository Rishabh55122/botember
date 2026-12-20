"""The ``@tool`` decorator: turn a Python function into an AI tool.

Schema is generated from type hints + docstring. Supported types:
``str``, ``int``, ``float``, ``bool``, ``list[T]``, ``dict[str, T]``,
``Optional[T]``, ``Literal[...]``, ``Enum`` subclasses and ``Any``.
Sync and async functions both work.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import re
import threading
from enum import Enum
from typing import Any, Callable, Literal, Union, get_args, get_origin, get_type_hints

from .errors import ToolValidationError

_NoneType = type(None)


def _is_optional(hint: Any) -> tuple[bool, Any]:
    """Return (is_optional, inner_hint) for Optional[X] / X | None."""
    origin = get_origin(hint)
    # types.UnionType covers `X | None` on Python 3.10+
    if origin is Union or str(origin) == "types.UnionType" or _is_union_type(hint):
        args = [a for a in get_args(hint) if a is not _NoneType]
        if len(args) < len(get_args(hint)):
            inner = args[0] if len(args) == 1 else Union[tuple(args)]  # type: ignore[valid-type]
            return True, inner
    return False, hint


def _is_union_type(hint: Any) -> bool:
    import types

    return isinstance(hint, types.UnionType)


def _schema_for(hint: Any) -> dict[str, Any]:
    """JSON Schema for one type hint."""
    optional, inner = _is_optional(hint)
    if optional:
        return _schema_for(inner)
    if hint is Any or hint is inspect.Parameter.empty:
        return {}
    if hint is str:
        return {"type": "string"}
    if hint is bool:
        return {"type": "boolean"}
    if hint is int:
        return {"type": "integer"}
    if hint is float:
        return {"type": "number"}
    if isinstance(hint, type) and issubclass(hint, Enum):
        return {"type": "string", "enum": [str(m.value) for m in hint]}
    origin = get_origin(hint)
    if origin is Literal:
        values = list(get_args(hint))
        schema: dict[str, Any] = {"enum": values}
        if values and all(isinstance(v, str) for v in values):
            schema["type"] = "string"
        return schema
    if origin in (list, tuple, set) or hint in (list, tuple, set):
        args = get_args(hint)
        schema = {"type": "array"}
        if args:
            schema["items"] = _schema_for(args[0])
        return schema
    if origin is dict or hint is dict:
        args = get_args(hint)
        schema = {"type": "object"}
        if len(args) == 2:
            schema["additionalProperties"] = _schema_for(args[1])
        return schema
    if origin is Union or _is_union_type(hint):
        return {"anyOf": [_schema_for(a) for a in get_args(hint)]}
    return {}


def _type_name(hint: Any) -> str:
    optional, inner = _is_optional(hint)
    if optional:
        return f"{_type_name(inner)} or null"
    origin = get_origin(hint)
    if origin is Literal:
        return "one of " + ", ".join(repr(v) for v in get_args(hint))
    if origin in (list, tuple, set):
        args = get_args(hint)
        return f"list of {_type_name(args[0])}" if args else "list"
    if origin is dict:
        return "object"
    return getattr(hint, "__name__", str(hint))


def _validate(name: str, value: Any, hint: Any) -> Any:
    """Validate/coerce ``value`` against ``hint`` or raise a friendly error."""
    optional, inner = _is_optional(hint)
    if value is None:
        if optional or hint is Any:
            return None
        raise ToolValidationError(
            f"Argument '{name}' must be {_type_name(hint)}, got null."
        )
    if optional:
        return _validate(name, value, inner)
    if hint is Any or hint is inspect.Parameter.empty:
        return value
    if hint is bool:
        if isinstance(value, bool):
            return value
        raise ToolValidationError(
            f"Argument '{name}' must be a boolean (true/false), got {value!r}."
        )
    if hint is int:
        if isinstance(value, bool):
            pass  # bool is an int subclass — reject below
        elif isinstance(value, int):
            return value
        elif isinstance(value, float) and value.is_integer():
            return int(value)
        elif isinstance(value, str) and re.fullmatch(r"-?\d+", value.strip()):
            return int(value)
        raise ToolValidationError(
            f"Argument '{name}' must be an integer, got {value!r}."
        )
    if hint is float:
        if isinstance(value, bool):
            pass
        elif isinstance(value, (int, float)):
            return float(value)
        elif isinstance(value, str):
            try:
                return float(value)
            except ValueError:
                pass
        raise ToolValidationError(
            f"Argument '{name}' must be a number, got {value!r}."
        )
    if hint is str:
        if isinstance(value, str):
            return value
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return str(value)
        raise ToolValidationError(
            f"Argument '{name}' must be a string, got {value!r}."
        )
    if isinstance(hint, type) and issubclass(hint, Enum):
        for member in hint:
            if value == member.value or value == member.name:
                return member
        allowed = ", ".join(repr(m.value) for m in hint)
        raise ToolValidationError(
            f"Argument '{name}' must be one of {allowed}, got {value!r}."
        )
    origin = get_origin(hint)
    if origin is Literal:
        if value in get_args(hint):
            return value
        raise ToolValidationError(
            f"Argument '{name}' must be {_type_name(hint)}, got {value!r}."
        )
    if origin in (list, tuple, set) or hint in (list, tuple, set):
        if not isinstance(value, list):
            raise ToolValidationError(
                f"Argument '{name}' must be {_type_name(hint)}, got {value!r}."
            )
        args = get_args(hint)
        if args:
            return [_validate(f"{name}[{i}]", v, args[0]) for i, v in enumerate(value)]
        return value
    if origin is dict or hint is dict:
        if not isinstance(value, dict):
            raise ToolValidationError(
                f"Argument '{name}' must be an object, got {value!r}."
            )
        args = get_args(hint)
        if len(args) == 2:
            return {k: _validate(f"{name}.{k}", v, args[1]) for k, v in value.items()}
        return value
    if origin is Union or _is_union_type(hint):
        errors = []
        for option in get_args(hint):
            try:
                return _validate(name, value, option)
            except ToolValidationError as exc:
                errors.append(str(exc))
        raise ToolValidationError(
            f"Argument '{name}' must be {_type_name(hint)}, got {value!r}."
        )
    return value


def _param_descriptions(docstring: str) -> dict[str, str]:
    """Parse a Google-style ``Args:`` section for parameter descriptions."""
    descriptions: dict[str, str] = {}
    in_args = False
    for line in docstring.splitlines():
        stripped = line.strip()
        if stripped.lower() in {"args:", "arguments:", "parameters:"}:
            in_args = True
            continue
        if in_args:
            match = re.match(r"(\w+)(?:\s*\([^)]*\))?\s*:\s*(.+)", stripped)
            if match:
                descriptions[match.group(1)] = match.group(2).strip()
            elif stripped and not line.startswith((" ", "\t")):
                in_args = False
    return descriptions


class Tool:
    """A Python function wrapped as an AI-callable tool.

    Created by the :func:`tool` decorator; you rarely construct it directly.
    The wrapped function stays callable as normal Python.
    """

    def __init__(
        self,
        func: Callable[..., Any],
        *,
        name: str | None = None,
        description: str | None = None,
        needs_approval: bool = False,
    ) -> None:
        self.func = func
        self.name = name or func.__name__
        self.needs_approval = needs_approval
        doc = inspect.getdoc(func) or ""
        self.description = description or (doc.split("\n\n")[0].replace("\n", " ").strip())
        if not self.description:
            self.description = f"Call the {self.name} function."
        self._param_docs = _param_descriptions(doc)
        try:
            hints = get_type_hints(func)
        except Exception:
            hints = dict(getattr(func, "__annotations__", {}))
        self._params: list[tuple[str, Any, Any]] = []  # (name, hint, default)
        for param in inspect.signature(func).parameters.values():
            if param.kind in (param.VAR_POSITIONAL, param.VAR_KEYWORD):
                continue
            if param.name in {"self", "cls"}:
                continue
            hint = hints.get(param.name, param.annotation)
            self._params.append((param.name, hint, param.default))
        self.is_async = inspect.iscoroutinefunction(func)

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self.func(*args, **kwargs)

    def schema(self) -> dict[str, Any]:
        """OpenAI-compatible function-tool schema for this tool."""
        properties: dict[str, Any] = {}
        required: list[str] = []
        for pname, hint, default in self._params:
            prop = _schema_for(hint)
            if pname in self._param_docs:
                prop["description"] = self._param_docs[pname]
            properties[pname] = prop
            if default is inspect.Parameter.empty:
                required.append(pname)
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            },
        }

    def validate_arguments(self, arguments: dict[str, Any]) -> dict[str, Any]:
        """Validate raw model-supplied arguments; returns clean kwargs.

        Raises :class:`ToolValidationError` with a message written for the
        model, so it can fix its own call on the next step.
        """
        if not isinstance(arguments, dict):
            raise ToolValidationError(
                f"Arguments for '{self.name}' must be a JSON object, "
                f"got {type(arguments).__name__}."
            )
        known = {pname for pname, _, _ in self._params}
        unknown = sorted(set(arguments) - known)
        if unknown:
            raise ToolValidationError(
                f"Unknown argument(s) for '{self.name}': {', '.join(unknown)}. "
                f"Valid arguments: {', '.join(sorted(known)) or '(none)'}."
            )
        clean: dict[str, Any] = {}
        for pname, hint, default in self._params:
            if pname in arguments:
                clean[pname] = _validate(pname, arguments[pname], hint)
            elif default is inspect.Parameter.empty:
                raise ToolValidationError(
                    f"Missing required argument '{pname}' "
                    f"({_type_name(hint)}) for '{self.name}'."
                )
        return clean

    def run(self, arguments: dict[str, Any]) -> str:
        """Validate and execute; returns the result as a string for the model."""
        kwargs = self.validate_arguments(arguments)
        result = self.func(**kwargs)
        if inspect.isawaitable(result):
            result = _run_awaitable(result)
        if isinstance(result, str):
            return result
        try:
            return json.dumps(result, default=str, ensure_ascii=False)
        except (TypeError, ValueError):
            return str(result)


def _run_awaitable(awaitable: Any) -> Any:
    """Run a coroutine from sync code, even inside a running event loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(awaitable)
    # Already in an event loop (e.g. Jupyter): run in a helper thread.
    outcome: dict[str, Any] = {}

    def _target() -> None:
        try:
            outcome["value"] = asyncio.run(awaitable)
        except BaseException as exc:  # noqa: BLE001 - re-raised below
            outcome["error"] = exc

    thread = threading.Thread(target=_target, daemon=True)
    thread.start()
    thread.join()
    if "error" in outcome:
        raise outcome["error"]
    return outcome.get("value")


def tool(
    func: Callable[..., Any] | None = None,
    *,
    name: str | None = None,
    description: str | None = None,
    needs_approval: bool = False,
) -> Tool | Callable[[Callable[..., Any]], Tool]:
    """Decorator that turns a function into an AI tool.

    Usage::

        @tool
        def get_order_status(order_id: str) -> str:
            \"\"\"Check delivery status of an order.\"\"\"
            ...

        @tool(needs_approval=True)
        def refund(order_id: str, amount: float) -> str:
            \"\"\"Refund a customer. A human approves before it runs.\"\"\"
            ...
    """

    def wrap(fn: Callable[..., Any]) -> Tool:
        return Tool(fn, name=name, description=description, needs_approval=needs_approval)

    if func is not None:
        return wrap(func)
    return wrap
