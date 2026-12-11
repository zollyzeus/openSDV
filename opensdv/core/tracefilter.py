"""Trace filter expressions and colour rules.

Syntax: conditions joined by `and` (binds tighter) and `or`. A condition is `<field> <op> <value>`.
Fields: id, name (DBC message), channel, protocol, data, dlc, sig.<SignalName> (decoded value).
Operators: == != > < >= <= contains.
Values: hex (0x123), decimal, or text. Example: `id == 0x123 and sig.RPM > 1000 or protocol == LIN`.
"""
import re

OPS = ("==", "!=", ">=", "<=", ">", "<", "contains")
_COND = re.compile(r"^\s*([A-Za-z_][\w.]*)\s*(==|!=|>=|<=|>|<|contains)\s*(.+?)\s*$")


class FilterError(ValueError):
    pass


def _value(text):
    text = text.strip().strip('"\'')
    try:
        return int(text, 0)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        return text


def compile_expr(expr):
    """Returns a predicate(frame_dict) -> bool. Empty expression matches everything."""
    expr = (expr or "").strip()
    if not expr:
        return lambda frame: True
    or_groups = []
    for or_part in re.split(r"\s+or\s+", expr):
        and_conds = []
        for and_part in re.split(r"\s+and\s+", or_part):
            m = _COND.match(and_part)
            if not m:
                raise FilterError(f"cannot read condition: {and_part!r}")
            field, op, raw = m.group(1), m.group(2), m.group(3)
            value = _value(raw)
            numeric = field in ("id", "dlc") or field.startswith("sig.")
            if numeric and isinstance(value, str) and op not in ("==", "!=", "contains"):
                raise FilterError(f"{field} needs a number, got {raw!r}")
            if numeric and isinstance(value, str) and op in ("==", "!="):
                raise FilterError(f"{field} needs a number, got {raw!r}")
            and_conds.append((field, op, value))
        or_groups.append(and_conds)
    return lambda frame: any(all(_test(frame, f, op, v) for f, op, v in group) for group in or_groups)


def _field_value(frame, field):
    if field.startswith("sig."):
        return (frame.get("signals") or {}).get(field[4:])
    if field == "id":
        return frame.get("id")
    if field == "data":
        return frame.get("data")
    if field == "dlc":
        return len(frame.get("data", "")) // 2
    if field == "name":
        return frame.get("message")
    return frame.get(field)


def _test(frame, field, op, want):
    have = _field_value(frame, field)
    if have is None:
        return op == "!="
    if op == "contains":
        return str(want).lower() in str(have).lower()
    if isinstance(want, str) or isinstance(have, str):
        have, want = str(have).lower(), str(want).lower()  # text comparisons are case-insensitive
        if op == "==":
            return have == want
        if op == "!=":
            return have != want
        return False
    return {"==": have == want, "!=": have != want, ">": have > want, "<": have < want,
            ">=": have >= want, "<=": have <= want}[op]


def apply(frames, expr):
    pred = compile_expr(expr)
    return [f for f in frames if pred(f)]


def colour_for(frame, rules):
    """First matching colour rule wins. rules: [{"expr": "...", "colour": "#rrggbb"}]."""
    for rule in rules:
        if compile_expr(rule["expr"])(frame):
            return rule["colour"]
    return None
