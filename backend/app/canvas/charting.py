import ast
import math

MAX_CHART_POINTS = 100


class ChartExpressionError(ValueError):
    """Report an unsupported chart expression."""


def sample_expression(
    expression: str,
    *,
    start: float,
    end: float,
    samples: int,
) -> tuple[tuple[float, float], ...]:
    """Sample a validated expression across its domain."""
    if samples < 2 or samples > MAX_CHART_POINTS:
        raise ChartExpressionError(f"chart samples must be between two and {MAX_CHART_POINTS}")
    if not math.isfinite(start) or not math.isfinite(end) or start >= end:
        raise ChartExpressionError("chart domain must have finite start and end values with start below end")

    try:
        parsed = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise ChartExpressionError("chart expression has invalid syntax") from exc

    _validate_expression(parsed)
    interval = (end - start) / (samples - 1)
    points: list[tuple[float, float]] = []
    for index in range(samples):
        x = start + (interval * index)
        try:
            y = _evaluate_expression(parsed.body, x)
        except (ArithmeticError, OverflowError) as exc:
            raise ChartExpressionError(
                "chart expression cannot be sampled over its requested domain"
            ) from exc
        if not math.isfinite(y):
            raise ChartExpressionError("chart expression must produce finite numeric values")
        points.append((x, y))
    return tuple(points)


def _validate_expression(node: ast.AST) -> None:
    if isinstance(node, ast.Expression):
        _validate_expression(node.body)
        return
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, int | float):
            raise ChartExpressionError("chart expressions allow numeric constants only")
        if not math.isfinite(float(node.value)):
            raise ChartExpressionError("chart expressions require finite numeric constants")
        return
    if isinstance(node, ast.Name):
        if node.id != "x":
            raise ChartExpressionError("chart expressions may reference only x")
        return
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.UAdd | ast.USub):
        _validate_expression(node.operand)
        return
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add | ast.Sub | ast.Mult | ast.Div | ast.Pow):
        _validate_expression(node.left)
        _validate_expression(node.right)
        return
    raise ChartExpressionError("chart expression uses unsupported syntax")


def _evaluate_expression(node: ast.AST, x: float) -> float:
    if isinstance(node, ast.Constant):
        if isinstance(node.value, int | float) and not isinstance(node.value, bool):
            return float(node.value)
        raise ChartExpressionError("chart expressions allow numeric constants only")
    if isinstance(node, ast.Name):
        return x
    if isinstance(node, ast.UnaryOp):
        value = _evaluate_expression(node.operand, x)
        if isinstance(node.op, ast.UAdd):
            return value
        if isinstance(node.op, ast.USub):
            return -value
    if isinstance(node, ast.BinOp):
        left = _evaluate_expression(node.left, x)
        right = _evaluate_expression(node.right, x)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.Pow):
            return left**right
    raise ChartExpressionError("chart expression uses unsupported syntax")
