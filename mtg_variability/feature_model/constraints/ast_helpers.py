"""Small helpers to build flamapy AST constraints readably."""

from __future__ import annotations

from collections.abc import Sequence

from flamapy.core.models.ast import AST, ASTOperation, Node, NodeType
from flamapy.metamodels.fm_metamodel.models.feature_model import Constraint


def feature(name: str) -> Node:
    return Node(name, node_type=NodeType.FEATURE)


def literal(value: int | float) -> Node:
    return Node(value, node_type=NodeType.LITERAL)


def _binary(operation: ASTOperation, left: Node, right: Node) -> Node:
    return AST.create_binary_operation(operation, left, right).root


def _fold(operation: ASTOperation, operands: Sequence[Node]) -> Node:
    if not operands:
        raise ValueError("At least one operand is required.")
    result = operands[0]
    for operand in operands[1:]:
        result = _binary(operation, result, operand)
    return result


def negate(node: Node) -> Node:
    return AST.create_unary_operation(ASTOperation.NOT, node).root


def implies(left: Node, right: Node) -> Node:
    return _binary(ASTOperation.IMPLIES, left, right)


def disjunction(operands: Sequence[Node]) -> Node:
    return _fold(ASTOperation.OR, operands)


def conjunction(operands: Sequence[Node]) -> Node:
    return _fold(ASTOperation.AND, operands)


def addition(operands: Sequence[Node]) -> Node:
    return _fold(ASTOperation.ADD, operands)


def equals(left: Node, right: Node) -> Node:
    return _binary(ASTOperation.EQUALS, left, right)


def greater_equals(left: Node, right: Node) -> Node:
    return _binary(ASTOperation.GREATER_EQUALS, left, right)


def greater(left: Node, right: Node) -> Node:
    return _binary(ASTOperation.GREATER, left, right)


def lower_equals(left: Node, right: Node) -> Node:
    return _binary(ASTOperation.LOWER_EQUALS, left, right)


def attribute_sum(attribute: str, root: str) -> Node:
    """``sum(attribute, "root")``: total of an attribute over the *selected* features below ``root``."""
    return _binary(ASTOperation.SUM, feature(attribute), feature(root))


def constraint(name: str, root: Node) -> Constraint:
    ast = AST(root)
    return Constraint(name, ast)


def feature_names(node) -> set[str]:
    """Names of the features mentioned by an AST."""
    found: set[str] = set()
    stack = [node]
    while stack:
        current = stack.pop()
        if isinstance(current, Node):
            if current.data is ASTOperation.SUM:
                stack.append(current.right)       # the left side names an attribute
                continue
            if current.node_type == NodeType.FEATURE:
                found.add(current.data)
            stack.extend([current.left, current.right])
    return found
