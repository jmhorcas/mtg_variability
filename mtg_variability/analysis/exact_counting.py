"""Exact number of configurations of a feature model, with every constraint.

``ExactCounter`` applies the tree, the domains of the Integer features and **all**
the cross-tree constraints: Boolean ones (a creature has power and toughness) and
arithmetic ones (the mana value is the sum of the cost; a card has at most N
abilities). It never enumerates configurations.

The idea is dynamic programming over the tree. The configurations of a subtree
are grouped by what the constraints still need to know about them, and only the
size of each group is kept. The constraints are written as clauses ("A or B or not C"),
of which every configuration must satisfy all, so what matters of a subtree is:

* which of the clauses not yet decided it already satisfies;
* the partial value of each sum that a pending clause compares.

Two features that no constraint tells apart fall in the same group, which is why
a space of 10^80 needs only a few thousand groups. A clause is decided as soon as the
subtree covers everything that it mentions: the groups that do not satisfy it are
removed, and it is then forgotten, so that groups merge again. At the root, clauses with
the same missing part are one before that: "the identity is still needed" is the same fact
whether the cost or the text requires it.

A group is stored as one integer: one bit per clause in the low part, one fixed-width
field per sum above them. Joining two subtrees is an "or" of the bits and adding the sums.

The numbers agree with the enumeration of the Z3 plugin (see the tests).
A constraint outside this language raises :class:`UnsupportedConstraint`: a wrong
count is worse than none.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace

from flamapy.core.models.ast import ASTOperation, Node, NodeType
from flamapy.metamodels.fm_metamodel.models.feature_model import Feature, FeatureModel

from mtg_variability.analysis.counting import domain_of_constraint

Groups = dict[int, int]     # key of the group -> number of configurations

_COMPARISONS: dict[ASTOperation, Callable[[int, int], bool]] = {
    ASTOperation.EQUALS: lambda a, b: a == b,
    ASTOperation.NOT_EQUALS: lambda a, b: a != b,
    ASTOperation.LOWER: lambda a, b: a < b,
    ASTOperation.LOWER_EQUALS: lambda a, b: a <= b,
    ASTOperation.GREATER: lambda a, b: a > b,
    ASTOperation.GREATER_EQUALS: lambda a, b: a >= b,
}
_BITS_OF_A_SUM = 4          # an unfinished sum has about 2^4 partial values; a clause, 2
_FIRST_ATTEMPT = 30_000     # products allowed at first to each order of the root

Literal = tuple[object, bool]           # (feature name or comparison, whether it must hold)
Clause = frozenset[Literal]


class UnsupportedConstraint(ValueError):
    """The constraint cannot be counted exactly."""


@dataclass
class _Sum:
    """A linear expression: what each selected feature adds to it."""

    fixed: dict[str, int]       # added when the feature is selected (attributes)
    factor: dict[str, int]      # multiplied by the value of the Integer feature
    shift: int = 0
    mask: int = 0
    limit: int | None = None    # larger partial sums can be discarded at once
    comparisons: list[tuple[ASTOperation, int]] = field(default_factory=list)

    @property
    def members(self) -> set[str]:
        return set(self.fixed) | set(self.factor)

    def value(self, name: str, number: int) -> int:
        return self.fixed.get(name, 0) + self.factor.get(name, 0) * number


@dataclass
class _Plan:
    """What can be settled in a part of the tree, given the features that it covers."""

    sums: int                                   # complete sums
    clauses: int                                # decided clauses
    facts: int = field(init=False, default=0)   # estimated size: bits to remember about it
    alike: list[int]                            # sets of started clauses that miss the same
    implied: list[tuple[int, int]]              # if one of the first set fails, the second one is not needed


@dataclass
class _Table:
    """Groups of configurations of a part of the tree. The sets are bits of an integer."""

    groups: Groups
    covered: int            # features
    sums: int = 0           # already turned into satisfied clauses
    clauses: int = 0        # already applied


class ExactCounter:
    """Count the configurations of ``root`` (the whole model by default).

    Given a ``root``, the constraints that also mention features outside of its
    subtree are left out, as in the count of the Z3 plugin for a variation point.
    """

    def __init__(self, model: FeatureModel, root: Feature | None = None) -> None:
        self._model = model
        self._root = root or model.root
        self._subtree: dict[str, frozenset[str]] = {}
        self._names = self._subtree_of(self._root)
        self._features = {f.name: f for f in model.get_features()}
        self._place = {name: 1 << i for i, name in enumerate(sorted(self._names))}
        self._cover: dict[str, int] = {}
        self._domains: dict[str, Iterable[int]] = {}
        self._sums: list[_Sum] = []
        self._clauses: list[Clause] = []
        self._tables: dict[str, _Table] = {}
        self._parts: dict[str, list[_Table]] = {}                   # table of each relation of a feature
        self._orders: dict[str, Iterable[int]] = {}                 # order to join them
        self._work: dict[str, int] = {}                             # products that it takes
        self._rests: dict[tuple[str, int], _Table | None] = {}      # all the relations but one, joined
        self._completions: list[Groups] = []                        # of each relation of the root
        self._absents: dict[str, int | None] = {}
        self._forbidden: str | None = None      # feature that no configuration may select
        self._read_constraints()
        self._place_sums()
        self._read_clauses()
        self._plans: dict[int, _Plan] = {}

    def count(self) -> int:
        return sum(self._table(self._root).groups.values())

    def counts_with(self, names: Iterable[str]) -> dict[str, int]:
        """Configurations that select each feature (those of the model minus those without it).

        Only the ancestors of the feature are computed again, up to the relation of the root
        that leads to it. The rest of the model is there as the number of ways to complete
        each group of that relation (``_completions``), the same for every feature. Siblings with
        the same table are interchangeable, so that one count is enough for all of them.
        """
        total = self.count()

        def relation_of_root(feature: Feature) -> int:
            while feature.parent.name != self._root.name:
                feature = feature.parent
            return next(i for i, r in enumerate(self._root.get_relations()) if feature in r.children)

        found: dict[str, int] = {}
        alike: dict[object, int] = {}
        for name in names:
            if name == self._root.name:
                found[name] = total
                continue
            feature = self._features[name]
            relation = next(i for i, r in enumerate(feature.parent.get_relations()) if feature in r.children)
            groups = frozenset(self._table(feature).groups.items())
            key = (feature.parent.name, relation, groups, self._absent(feature))
            if key not in alike:
                self._forbidden = name
                alike[key] = total - self._count_changed(relation_of_root(feature))
                self._forbidden = None
            found[name] = alike[key]
        return found

    def subtree_count(self, name: str) -> int:
        """Configurations of the subtree of a feature (0 if it does not exist)."""
        feature = self._features.get(name)
        return ExactCounter(self._model, feature).count() if feature is not None else 0

    def contributions(self) -> dict[str, int]:
        """Configurations of each child of the root, each counted on its own."""
        return {child.name: self.subtree_count(child.name) for child in self._root.get_children()}

    # -- constraints -------------------------------------------------------

    def _read_constraints(self) -> None:
        pending = []
        for constraint in self._model.get_constraints():
            domain = domain_of_constraint(constraint)
            if domain is not None:
                name, values = domain
                self._domains[name] = (
                    sorted(values.values) if values.values is not None else range(values.low, values.high + 1)
                )
            else:
                pending.append(constraint.ast.root)
        for node in pending:
            if self._scope(node) <= self._names:
                self._clauses.extend(self._as_clauses(node, True))
        # Without repeated clauses, nor those that a shorter one implies.
        unique = sorted(set(self._clauses), key=lambda c: (len(c), sorted(map(repr, c))))
        self._clauses = [c for i, c in enumerate(unique) if not any(other < c for other in unique[:i])]

    def _scope(self, node: Node | None) -> frozenset[str]:
        """Features that decide the truth of an expression."""
        if not isinstance(node, Node):
            return frozenset()
        if node.data is ASTOperation.SUM:
            return self._subtree_of(self._summed_root(node))
        if node.node_type == NodeType.FEATURE:
            return frozenset({node.data})
        return self._scope(node.left) | self._scope(node.right)

    def _summed_root(self, node: Node) -> Feature:
        """``sum(attribute, "Feature")``, or ``sum(attribute)`` for the whole model."""
        return self._features[node.right.data] if node.right is not None else self._model.root

    def _as_clauses(self, node: Node, holds: bool) -> list[Clause]:
        """Clauses that are all satisfied when the expression is true (or false, without ``holds``)."""
        operation, left, right = node.data, node.left, node.right
        if node.node_type == NodeType.FEATURE:
            return [frozenset({(node.data, holds)})]
        if operation is ASTOperation.NOT:
            return self._as_clauses(left if left is not None else right, not holds)
        if operation in _COMPARISONS:
            compared = self._comparison(node)
            if isinstance(compared, bool):
                return [] if compared is holds else [frozenset()]
            return [frozenset({(compared, holds)})]

        def both(a: bool, b: bool) -> list[Clause]:
            return self._as_clauses(left, a) + self._as_clauses(right, b)

        def either(a: bool, b: bool) -> list[Clause]:
            joined = (x | y for x in self._as_clauses(left, a) for y in self._as_clauses(right, b))
            return [c for c in joined if not any((fact, not true) in c for fact, true in c)]

        if operation is ASTOperation.AND:
            return both(True, True) if holds else either(False, False)
        if operation is ASTOperation.OR:
            return either(True, True) if holds else both(False, False)
        if operation in (ASTOperation.IMPLIES, ASTOperation.REQUIRES):
            return either(False, True) if holds else both(True, False)
        if operation is ASTOperation.EXCLUDES:
            return either(False, False) if holds else both(True, True)
        if operation in (ASTOperation.XOR, ASTOperation.EQUIVALENCE):
            different = holds is (operation is ASTOperation.XOR)
            return either(True, different) + either(False, not different)
        raise UnsupportedConstraint(f"Cannot count with the expression {node}")

    def _comparison(self, node: Node) -> object:
        """Name of the fact ``expression <op> expression`` (or its truth, if it is constant)."""
        fixed: dict[str, int] = defaultdict(int)
        factor: dict[str, int] = defaultdict(int)
        constant = -self._linear(node.left, 1, fixed, factor) - self._linear(node.right, -1, fixed, factor)
        fixed = {n: v for n, v in fixed.items() if v}
        factor = {n: v for n, v in factor.items() if v}

        if not fixed and not factor:
            return _COMPARISONS[node.data](0, constant)

        total = next((s for s in self._sums if s.fixed == fixed and s.factor == factor), None)
        if total is None:
            total = _Sum(fixed, factor)
            self._sums.append(total)
        index = next(i for i, s in enumerate(self._sums) if s is total)
        if (node.data, constant) not in total.comparisons:
            total.comparisons.append((node.data, constant))
        return index, node.data, constant

    def _linear(self, node: Node, sign: int, fixed: dict[str, int], factor: dict[str, int]) -> int:
        """Add ``sign * node`` to the sum and return its constant part."""
        if node.data is ASTOperation.ADD:
            return self._linear(node.left, sign, fixed, factor) + self._linear(node.right, sign, fixed, factor)
        if node.data is ASTOperation.SUB:
            return self._linear(node.left, sign, fixed, factor) + self._linear(node.right, -sign, fixed, factor)
        if node.data is ASTOperation.SUM:
            for name in self._subtree_of(self._summed_root(node)):
                for attribute in self._features[name].get_attributes():
                    if attribute.name == node.left.data:
                        fixed[name] += sign * int(attribute.default_value)
            return 0
        if node.node_type == NodeType.FEATURE and self._features[node.data].is_numerical():
            factor[node.data] += sign
            return 0
        if node.node_type == NodeType.LITERAL and float(node.data) == int(node.data):
            return sign * int(node.data)
        raise UnsupportedConstraint(f"Cannot count with the arithmetic expression {node}")

    # -- keys --------------------------------------------------------------

    def _values(self, name: str) -> Iterable[int]:
        if name not in self._domains:
            raise UnsupportedConstraint(f"The Integer feature {name!r} has no bounds")
        return self._domains[name]

    def _extremes(self, total: _Sum) -> list[int]:
        """Smallest and largest amounts that the members add."""
        amounts = [0]
        for name in total.members:
            values = self._values(name) if name in total.factor else (0,)
            amounts += [total.value(name, min(values)), total.value(name, max(values))]
        return amounts

    def _only_grows(self, total: _Sum) -> bool:
        return min(self._extremes(total)) >= 0

    def _place_sums(self) -> None:
        """Give each sum a field of the key, those with a limit first.

        A field may be negative and then borrows from the next one, so it is read
        from the lowest up. The fields with a limit never are, and can be read alone.
        """
        # A clause with only "sum <= constant" allows discarding larger partial sums.
        for clause in self._clauses:
            for fact, holds in clause if len(clause) == 1 else ():
                if holds and isinstance(fact, tuple) and fact[1] is ASTOperation.LOWER_EQUALS:
                    total = self._sums[fact[0]]
                    if self._only_grows(total):
                        total.limit = fact[2] if total.limit is None else min(total.limit, fact[2])

        shift = len(self._clauses)
        for total in sorted(self._sums, key=lambda s: s.limit is None):
            largest = sum(abs(a) for a in self._extremes(total)) + 1
            width = largest.bit_length() + 1
            total.shift, total.mask = shift, (1 << width) - 1
            shift += width
        self._reading_order = sorted(range(len(self._sums)), key=lambda i: self._sums[i].shift)
        self._limits = [(s.shift, s.mask, s.limit) for s in self._sums if s.limit is not None]

    def _read_clauses(self) -> None:
        """Clauses that each fact satisfies, when it is true and when it is false."""
        self._bits = (1 << len(self._clauses)) - 1
        self._satisfied: dict[Literal, int] = defaultdict(int)
        self._sum_cover = [self._places(s.members) for s in self._sums]
        self._literals: list[list[tuple[Literal, int]]] = []          # with the features that decide them
        for index, clause in enumerate(self._clauses):
            for literal in clause:
                self._satisfied[literal] |= 1 << index
            self._literals.append([
                (literal, self._sum_cover[literal[0][0]] if isinstance(literal[0], tuple) else self._place[literal[0]])
                for literal in clause
            ])

    def _places(self, names: Iterable[str]) -> int:
        return sum(self._place[name] for name in names)

    def _covered_by(self, feature: Feature) -> int:
        if feature.name not in self._cover:
            self._cover[feature.name] = self._places(self._subtree_of(feature))
        return self._cover[feature.name]

    def _plan(self, covered: int) -> _Plan:
        if covered in self._plans:
            return self._plans[covered]
        plan = _Plan(0, 0, [], [])
        for index, cover in enumerate(self._sum_cover):
            if not cover & ~covered:
                plan.sums |= 1 << index
            elif cover & covered:
                plan.facts += _BITS_OF_A_SUM
        missing: dict[Clause, int] = defaultdict(int)
        for index, literals in enumerate(self._literals):
            left = frozenset(literal for literal, cover in literals if cover & ~covered)
            if not left:
                plan.clauses |= 1 << index
            elif len(left) < len(literals):
                missing[left] |= 1 << index
        plan.alike = [clauses for clauses in missing.values() if clauses & clauses - 1]
        plan.implied = [(a, b) for one, a in missing.items() for other, b in missing.items() if one < other]
        plan.facts += len(missing)
        self._plans[covered] = plan
        return plan

    def _read_sums(self, key: int) -> list[int]:
        found = [0] * len(self._sums)
        for index in self._reading_order:
            total = self._sums[index]
            half = total.mask + 1 >> 1
            digit = ((key >> total.shift) + half & total.mask) - half
            found[index] = digit
            key -= digit << total.shift
        return found

    # -- tables ------------------------------------------------------------

    def _subtree_of(self, feature: Feature) -> frozenset[str]:
        if feature.name not in self._subtree:
            self._subtree[feature.name] = frozenset({feature.name}).union(
                *(self._subtree_of(child) for child in feature.get_children())
            )
        return self._subtree[feature.name]

    def _table(self, feature: Feature) -> _Table:
        """Configurations of the subtree of ``feature``, given that it is selected."""
        if self._forbidden is not None and self._forbidden in self._subtree_of(feature):
            if feature.name == self._forbidden:
                return replace(self._tables[feature.name], groups={})
            return self._new_table(feature)
        if feature.name not in self._tables:
            self._tables[feature.name] = self._new_table(feature)
        return self._tables[feature.name]

    def _new_table(self, feature: Feature) -> _Table:
        relations = feature.get_relations()
        if self._forbidden is None:
            parts = self._parts[feature.name] = [self._relation(r) for r in relations]
            return self._joined_first(feature, parts)

        # Only the relation that leads to the forbidden feature changes.
        self._table_of_all(feature)
        changed = next(
            i for i, r in enumerate(relations) if any(self._forbidden in self._subtree_of(c) for c in r.children)
        )
        parts = list(self._parts[feature.name])
        parts[changed] = self._relation(relations[changed])
        order, work = self._orders[feature.name], self._work[feature.name]
        key = (feature.name, changed)
        if key not in self._rests:
            # The others can need far more groups without this one (the colors without the
            # color identity that settles them). Then everything is joined every time.
            self._rests[key] = self._joined(feature, parts, [i for i in order if i != changed], 10 * work)[0]
        rest = self._rests[key]
        if rest is None or len(rest.groups) * len(parts[changed].groups) > work:
            table = self._joined(feature, parts, order)[0]
            assert table is not None
            return table
        return self._join(rest, parts[changed], False)

    def _count_changed(self, changed: int) -> int:
        """Configurations of the model without the forbidden feature, which is in this relation of the root."""
        if not self._completions:
            forbidden, self._forbidden = self._forbidden, None
            self._completions = self._ways_to_complete()
            self._forbidden = forbidden
        # Without a feature there are no new groups, only fewer configurations in them.
        ways = self._completions[changed]
        return sum(n * ways[key] for key, n in self._relation(self._root.get_relations()[changed]).groups.items())

    def _ways_to_complete(self) -> list[Groups]:
        """For each group of each relation of the root, the valid selections of all the others.

        The joins of the root are repeated, and then walked backwards: ``ahead`` is the number of
        ways to complete a group of the joined part with the relations that come later. It takes about
        as much as three counts, for all the relations together.
        """
        root = self._root
        self._table(root)
        parts, order = self._parts[root.name], list(self._orders[root.name])
        joined = [self._settle(self._own_groups(root), self._place[root.name], 0, 0)]
        for i in order:
            joined.append(self._join(joined[-1], parts[i], True))

        ways: list[Groups] = [{} for _ in parts]
        ahead: Groups = dict.fromkeys(joined[-1].groups, 1)
        for i, before in zip(reversed(order), reversed(joined[:-1])):
            other = parts[i]
            settled = self._settler(
                before.covered | other.covered, before.sums | other.sums, before.clauses | other.clauses, True
            )
            completed: Groups = {}          # the same as ``ahead``, by the key of the product
            ways[i] = dict.fromkeys(other.groups, 0)
            behind: Groups = {}
            for a, n in before.groups.items():
                total = 0
                for b, m in other.groups.items():
                    key = self._joined_key(a, b)
                    if key not in completed:
                        end = None if self._over_limit(key) else key if settled is None else settled(key)
                        completed[key] = 0 if end is None else ahead[end]
                    if found := completed[key]:
                        total += m * found
                        ways[i][b] += n * found
                behind[a] = total
            ahead = behind
        return ways

    def _joined_key(self, a: int, b: int) -> int:
        bits = self._bits
        return (a & bits | b & bits) + (a & ~bits) + (b & ~bits)

    def _over_limit(self, key: int) -> bool:
        return any(key >> shift & mask > limit for shift, mask, limit in self._limits)

    def _table_of_all(self, feature: Feature) -> None:
        """Make sure that the parts of ``feature`` without any forbidden feature are known."""
        if feature.name not in self._parts:
            forbidden, self._forbidden = self._forbidden, None
            self._table(feature)
            self._forbidden = forbidden

    def _join(self, one: _Table, other: _Table, reduce: bool) -> _Table:
        return self._settle(
            self._product(one.groups, other.groups), one.covered | other.covered,
            one.sums | other.sums, one.clauses | other.clauses, reduce,
        )

    def _joined_first(self, feature: Feature, parts: list[_Table]) -> _Table:
        """Join a feature and its relations, and remember a good order for the variants.

        The order does not change the result, only the work, by more than ten times at the
        root. There, one order per starting relation is tried, and each one is
        abandoned as soon as it takes more work than the best one so far.
        """
        starts: Iterable[int | None] = range(len(parts)) if feature is self._root and len(parts) > 2 else (None,)
        orders = list(dict.fromkeys(tuple(self._order(feature, parts, start)) for start in starts))
        most_work = _FIRST_ATTEMPT if len(orders) > 1 else None
        best = None
        while best is None:
            for order in orders:
                table, work = self._joined(feature, parts, order, most_work)
                if table is not None:
                    best, most_work = table, work
                    self._orders[feature.name], self._work[feature.name] = order, work
            if best is None and most_work is not None:
                most_work *= 3
        return best

    def _order(self, feature: Feature, parts: list[_Table], start: int | None) -> list[int]:
        """Next, always the part that leaves fewest facts to remember, and then the smallest."""
        order = [] if start is None else [start]
        covered = self._place[feature.name]
        for i in order:
            covered |= parts[i].covered
        waiting = [i for i in range(len(parts)) if i != start]
        while waiting:
            following = min(
                waiting, key=lambda i: (self._plan(covered | parts[i].covered).facts, len(parts[i].groups))
            )
            waiting.remove(following)
            order.append(following)
            covered |= parts[following].covered
        return order

    def _joined(
        self, feature: Feature, parts: list[_Table], order: Iterable[int], most_work: int | None = None
    ) -> tuple[_Table | None, int]:
        """Join a feature and its parts in this order, and count the products that it takes.

        There is no table if it would take ``most_work`` products or more.
        """
        table = self._settle(self._own_groups(feature), self._place[feature.name], 0, 0)
        work = 0
        for i in order:
            work += len(table.groups) * len(parts[i].groups)
            if most_work is not None and work >= most_work:
                return None, work
            table = self._join(table, parts[i], feature is self._root)
        return table, work

    def _own_groups(self, feature: Feature) -> Groups:
        name = feature.name
        involved = [s for s in self._sums if name in s.fixed or name in s.factor]
        base = self._satisfied.get((name, True), 0) + sum(s.fixed.get(name, 0) << s.shift for s in involved)
        if not feature.is_numerical():
            return {base: 1}
        values = self._values(name)
        involved = [s for s in involved if name in s.factor]
        if not involved:
            return {base: len(values)}
        return {base + sum(s.factor[name] * v << s.shift for s in involved): 1 for v in values}

    def _relation(self, relation) -> _Table:
        """Choose between ``card_min`` and ``card_max`` children."""
        highest = min(relation.card_max, len(relation.children))
        chosen: list[Groups] = [{0: 1}] + [{} for _ in range(highest)]
        covered = sums = clauses = 0

        for child in relation.children:
            table = self._table(child)
            absent = self._absent(child)
            covered |= table.covered
            sums |= table.sums
            clauses |= table.clauses
            for amount in range(highest, -1, -1):
                without = chosen[amount]
                if absent is None:
                    result: Groups = {}
                elif absent == 0:
                    result = without
                else:
                    result = self._product(without, {absent: 1})
                if amount:
                    result = dict(result)
                    for key, n in self._product(chosen[amount - 1], table.groups).items():
                        result[key] = result.get(key, 0) + n
                chosen[amount] = result

        joined: Groups = defaultdict(int)
        for groups in chosen[relation.card_min:]:
            for key, n in groups.items():
                joined[key] += n
        return self._settle(joined, covered, sums, clauses)

    def _absent(self, feature: Feature) -> int | None:
        """Key of the subtree when it is not selected (None if a constraint forbids it)."""
        if feature.name not in self._absents:
            without = 0
            for name in self._subtree_of(feature):
                without |= self._satisfied.get((name, False), 0)
            table = self._settle({without: 1}, self._covered_by(feature), 0, 0)
            self._absents[feature.name] = next(iter(table.groups), None)
        return self._absents[feature.name]

    def _product(self, left: Groups, right: Groups) -> Groups:
        joined: Groups = defaultdict(int)
        bits = self._bits
        split = [(b & bits, b & ~bits, m) for b, m in right.items()]
        for a, n in left.items():
            satisfied, sums = a & bits, a & ~bits
            for b, more, m in split:
                joined[(satisfied | b) + sums + more] += n * m
        for shift, mask, limit in self._limits:
            joined = {key: n for key, n in joined.items() if key >> shift & mask <= limit}
        return joined

    def _settle(self, groups: Groups, covered: int, sums: int, clauses: int, reduce: bool = False) -> _Table:
        """Decide what is already known in this part of the tree, and forget it.

        With ``reduce``, clauses that miss the same are also merged. A key then says what
        is still needed, no longer which clauses the part satisfies. That is only correct
        in one of the two tables of a join, so it is limited to the one of the root, where
        all the others, which are never reduced, are joined one by one.
        """
        plan = self._plan(covered)
        settled = self._settler(covered, sums, clauses, reduce)
        if settled is None:
            return _Table(groups, covered, plan.sums, plan.clauses)
        found: Groups = defaultdict(int)
        for key, n in groups.items():
            end = settled(key)
            if end is not None:
                found[end] += n
        return _Table(found, covered, plan.sums, plan.clauses)

    def _settler(self, covered: int, sums: int, clauses: int, reduce: bool) -> Callable[[int], int | None] | None:
        """How ``_settle`` changes a key (None if the key violates a constraint). None if no key changes."""
        plan = self._plan(covered)
        ready = [i for i in range(len(self._sums)) if plan.sums & ~sums & 1 << i]
        decided = plan.clauses & ~clauses
        alikes, implied = (plan.alike, plan.implied) if reduce else ([], [])
        if not ready and not decided and not alikes and not implied:
            return None

        def settled(key: int) -> int | None:
            if ready:
                values = self._read_sums(key)
                for index in ready:
                    total, value = self._sums[index], values[index]
                    key -= value << total.shift
                    for operation, constant in total.comparisons:
                        holds = _COMPARISONS[operation](value, constant)
                        key |= self._satisfied.get(((index, operation, constant), holds), 0)
            if decided & ~key:
                return None                                 # it violates a constraint
            key &= ~decided
            for alike in alikes:
                if alike & ~key:
                    key &= ~alike                           # one of them fails: the same is missing
            for one, other in implied:
                if one & ~key:
                    key |= other                            # what is missing for one satisfies the other
            return key

        return settled
