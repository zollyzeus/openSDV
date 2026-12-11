"""Derived / virtual signals: compute a signal value from an arithmetic expression
over other signals.

Each rule has:
  name    — the output signal name
  expr    — an arithmetic expression; signal names are variables
  enabled — bool

Supported in expressions: +  -  *  /  //  %  **  unary -/+
  numeric literals, and variable names that map to signal values.
  No function calls, no attribute access, no subscripts, no imports.
  This is enforced by an ast-whitelist visitor, so there is no eval() RCE surface.

Results are injected into the signal store and fired as signal_update events.
"""
import ast
import math
import operator
import secrets
import threading
import time


# ── safe AST evaluator ────────────────────────────────────────────────────────

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPS = {
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


class _ExprError(ValueError):
    pass


def _eval_node(node, ns):
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, ns)
    if isinstance(node, ast.Constant):
        if not isinstance(node.value, (int, float)):
            raise _ExprError("only numeric literals allowed")
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id not in ns:
            raise _ExprError(f"unknown variable {node.id!r}")
        return float(ns[node.id])
    if isinstance(node, ast.BinOp):
        op_fn = _BIN_OPS.get(type(node.op))
        if op_fn is None:
            raise _ExprError(f"unsupported operator {type(node.op).__name__}")
        return op_fn(_eval_node(node.left, ns), _eval_node(node.right, ns))
    if isinstance(node, ast.UnaryOp):
        op_fn = _UNARY_OPS.get(type(node.op))
        if op_fn is None:
            raise _ExprError(f"unsupported unary operator {type(node.op).__name__}")
        return op_fn(_eval_node(node.operand, ns))
    raise _ExprError(f"disallowed expression type {type(node).__name__}")


def _eval_expr(expr, ns):
    """Parse and evaluate a safe arithmetic expression. Returns float or raises."""
    tree = ast.parse(expr, mode="eval")
    return _eval_node(tree, ns)


def _compile_check(expr):
    """Raise ValueError if expr contains disallowed constructs."""
    _eval_expr(expr, {})  # unknown vars raise _ExprError which we rethrow as ValueError


# ── store ─────────────────────────────────────────────────────────────────────

class DerivedSignalStore:
    def __init__(self):
        self._rules = {}
        self._lock = threading.Lock()

    def add(self, spec):
        name = (spec.get("name") or "").strip()
        expr = (spec.get("expr") or "").strip()
        if not name:
            raise ValueError("name is required")
        if not expr:
            raise ValueError("expr is required")
        try:
            tree = ast.parse(expr, mode="eval")
        except SyntaxError as e:
            raise ValueError(f"invalid expression: {e}") from e
        # Walk the AST and reject disallowed node types (calls, attributes, etc.)
        for node in ast.walk(tree):
            if isinstance(node, (ast.Call, ast.Attribute, ast.Subscript, ast.Lambda,
                                 ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp,
                                 ast.Import, ast.ImportFrom)):
                raise ValueError(f"disallowed expression construct: {type(node).__name__}")
        rule = {
            "id": "ds_" + secrets.token_hex(4),
            "name": name,
            "expr": expr,
            "enabled": bool(spec.get("enabled", True)),
            "created": time.time(),
        }
        with self._lock:
            self._rules[rule["id"]] = rule
        return rule

    def set_enabled(self, rule_id, enabled):
        """Enable or disable a derived signal rule. Returns False if not found."""
        with self._lock:
            rule = self._rules.get(rule_id)
            if rule is None:
                return False
            rule["enabled"] = bool(enabled)
        return True

    def remove(self, rule_id):
        with self._lock:
            if rule_id not in self._rules:
                return False
            del self._rules[rule_id]
        return True

    def get(self, rule_id):
        with self._lock:
            r = self._rules.get(rule_id)
        return dict(r) if r else None

    def update(self, rule_id, patch):
        """Partially update a rule's expr, name, unit, label, or enabled. Returns None if not found."""
        with self._lock:
            rule = self._rules.get(rule_id)
            if rule is None:
                return None
            if "expr" in patch:
                expr = (patch["expr"] or "").strip()
                if not expr:
                    raise ValueError("expr cannot be empty")
                try:
                    tree = __import__("ast").parse(expr, mode="eval")
                except SyntaxError as e:
                    raise ValueError(f"invalid expression: {e}") from e
                import ast as _ast
                for node in _ast.walk(tree):
                    if isinstance(node, (_ast.Call, _ast.Attribute, _ast.Subscript, _ast.Lambda,
                                          _ast.ListComp, _ast.SetComp, _ast.DictComp,
                                          _ast.GeneratorExp, _ast.Import, _ast.ImportFrom)):
                        raise ValueError(f"disallowed construct: {type(node).__name__}")
                rule["expr"] = expr
            if "name" in patch:
                name = (patch["name"] or "").strip()
                if not name:
                    raise ValueError("name cannot be empty")
                rule["name"] = name
            if "enabled" in patch:
                rule["enabled"] = bool(patch["enabled"])
            if "unit" in patch:
                rule["unit"] = (patch.get("unit") or "").strip() or None
            if "label" in patch:
                rule["label"] = (patch.get("label") or "").strip() or None
        return dict(rule)

    def batch_add(self, specs):
        """Add multiple rules; returns {added: [...], errors: [...]}."""
        added, errors = [], []
        for i, spec in enumerate(specs):
            try:
                rule = self.add(spec)
                added.append(rule)
            except (ValueError, Exception) as e:
                errors.append({"index": i, "error": str(e)})
        return {"added": added, "errors": errors}

    def list_all(self):
        with self._lock:
            return list(self._rules.values())

    def preview(self, expr, values):
        """Evaluate expr against {name: number} values without creating a rule.

        Returns the float result. Raises ValueError on bad syntax, disallowed
        constructs, missing variables, or division by zero.
        """
        expr = (expr or "").strip()
        if not expr:
            raise ValueError("expr is required")
        try:
            tree = __import__("ast").parse(expr, mode="eval")
        except SyntaxError as e:
            raise ValueError(f"invalid expression: {e}") from e
        import ast as _ast
        for node in _ast.walk(tree):
            if isinstance(node, (_ast.Call, _ast.Attribute, _ast.Subscript, _ast.Lambda,
                                  _ast.ListComp, _ast.SetComp, _ast.DictComp,
                                  _ast.GeneratorExp, _ast.Import, _ast.ImportFrom)):
                raise ValueError(f"disallowed expression construct: {type(node).__name__}")
        ns = {str(k): float(v) for k, v in values.items()}
        return _eval_expr(expr, ns)

    def evaluate(self, snapshot):
        """Evaluate enabled rules against snapshot; return {name: value} for valid results."""
        with self._lock:
            rules = [r for r in self._rules.values() if r["enabled"]]
        ns = {k: v["value"] for k, v in snapshot.items()
              if isinstance(v, dict) and "value" in v}
        result = {}
        for rule in rules:
            try:
                val = _eval_expr(rule["expr"], ns)
                result[rule["name"]] = val
            except Exception:
                pass  # missing inputs or division by zero — skip silently
        return result
