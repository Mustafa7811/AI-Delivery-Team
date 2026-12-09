"""A small JSON Schema validator.

The same schema is used twice:
1. It is given to Claude as the input schema of the agent's "submit_work" tool,
   so Claude returns structured JSON instead of free text.
2. It is used here to check that what Claude returned really matches,
   before a human ever sees it.

Only the parts of JSON Schema this project needs are supported:
type (object, array, string, integer, number, boolean), properties,
required, items, enum, minItems, minLength, minimum and maximum.
"""

TYPE_CHECKS = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
}


def validate(value, schema, path="output"):
    """Return a list of error messages. An empty list means the value is valid."""
    errors = []
    expected = schema.get("type")

    if expected and not TYPE_CHECKS[expected](value):
        return [f"{path} should be of type {expected}"]

    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path} must be one of {schema['enum']}")

    if expected == "string":
        if len(value.strip()) < schema.get("minLength", 0):
            errors.append(f"{path} is too short")

    if expected in ("integer", "number"):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path} must be at least {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path} must be at most {schema['maximum']}")

    if expected == "object":
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}.{key} is missing")
        for key, sub_schema in schema.get("properties", {}).items():
            if key in value:
                errors.extend(validate(value[key], sub_schema, f"{path}.{key}"))

    if expected == "array":
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{path} needs at least {schema['minItems']} item(s)")
        item_schema = schema.get("items")
        if item_schema:
            for index, item in enumerate(value):
                errors.extend(validate(item, item_schema, f"{path}[{index}]"))

    return errors
