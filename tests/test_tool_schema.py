from enum import Enum
from typing import Literal, Optional

import pytest

from botember import ToolValidationError, tool


@tool
def get_order_status(order_id: str, priority: int = 1) -> str:
    """Check delivery status of an order.

    Args:
        order_id: The order number.
    """
    return f"{order_id}:{priority}"


def test_schema_basic_types_and_required():
    schema = get_order_status.schema()
    fn = schema["function"]
    assert schema["type"] == "function"
    assert fn["name"] == "get_order_status"
    assert fn["description"] == "Check delivery status of an order."
    props = fn["parameters"]["properties"]
    assert props["order_id"] == {"type": "string", "description": "The order number."}
    assert props["priority"] == {"type": "integer"}
    assert fn["parameters"]["required"] == ["order_id"]


def test_tool_stays_callable_as_python():
    assert get_order_status("123") == "123:1"


class Colour(Enum):
    RED = "red"
    BLUE = "blue"


@tool
def paint(colour: Colour, coats: int, glossy: bool,
          tags: list[str], meta: dict[str, int],
          finish: Literal["matte", "satin"] = "matte",
          note: Optional[str] = None) -> str:
    """Paint something."""
    return f"{colour.value}/{coats}/{glossy}/{tags}/{meta}/{finish}/{note}"


def test_schema_enum_literal_optional_collections():
    props = paint.schema()["function"]["parameters"]["properties"]
    assert props["colour"] == {"type": "string", "enum": ["red", "blue"]}
    assert props["glossy"] == {"type": "boolean"}
    assert props["tags"] == {"type": "array", "items": {"type": "string"}}
    assert props["meta"] == {"type": "object", "additionalProperties": {"type": "integer"}}
    assert props["finish"] == {"enum": ["matte", "satin"], "type": "string"}
    assert props["note"] == {"type": "string"}


def test_validation_coerces_and_converts_enum():
    clean = paint.validate_arguments(
        {"colour": "blue", "coats": "2", "glossy": True,
         "tags": ["a"], "meta": {"x": 1.0}}
    )
    assert clean["colour"] is Colour.BLUE
    assert clean["coats"] == 2
    assert clean["meta"] == {"x": 1}


def test_validation_missing_required_is_friendly():
    with pytest.raises(ToolValidationError, match="Missing required argument 'order_id'"):
        get_order_status.validate_arguments({})


def test_validation_wrong_type_is_friendly():
    with pytest.raises(ToolValidationError, match="must be an integer"):
        get_order_status.validate_arguments({"order_id": "1", "priority": "high"})


def test_validation_unknown_argument():
    with pytest.raises(ToolValidationError, match="Unknown argument"):
        get_order_status.validate_arguments({"order_id": "1", "bogus": 2})


def test_validation_bool_is_not_int():
    with pytest.raises(ToolValidationError, match="must be an integer"):
        get_order_status.validate_arguments({"order_id": "1", "priority": True})


def test_validation_literal_and_enum_reject_bad_values():
    base = {"colour": "red", "coats": 1, "glossy": False, "tags": [], "meta": {}}
    with pytest.raises(ToolValidationError, match="must be one of"):
        paint.validate_arguments({**base, "finish": "gloss"})
    with pytest.raises(ToolValidationError, match="must be one of"):
        paint.validate_arguments({**base, "colour": "green"})


def test_run_returns_json_for_non_string():
    @tool
    def stats() -> dict:
        """Return stats."""
        return {"orders": 3}

    assert stats.run({}) == '{"orders": 3}'


def test_async_tool_runs():
    @tool
    async def fetch(city: str) -> str:
        """Fetch weather."""
        return f"sunny in {city}"

    assert fetch.run({"city": "Kurukshetra"}) == "sunny in Kurukshetra"


def test_needs_approval_flag_and_custom_name():
    @tool(needs_approval=True, name="do_refund")
    def refund(order_id: str) -> str:
        """Refund."""
        return "done"

    assert refund.needs_approval is True
    assert refund.name == "do_refund"
