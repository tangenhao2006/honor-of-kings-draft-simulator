"""Core data structure: directed weighted graph of hero relationships.

This module defines HeroNode (a single hero) and HeroGraph (the graph storing
counter and pair edges between heroes). This is the central data structure
for the Honor of Kings drafting assistant.
"""
from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class HeroNode:
    """A node in the hero graph representing a single hero.

    Instance Attributes:
        - ename: numeric hero ID (used for icon filenames)
        - id_name: pinyin name used as the primary display name and graph key
        - cname: Chinese name (used for search matching)
        - roles: list of role type integers (1=Fighter, 2=Mage, 3=Tank,
          4=Assassin, 5=Marksman, 6=Support)
        - positions: set of lane position strings (supports multi-label flex picks)
        - ban_rate: hero's ban rate as a float
        - eng_name: English name representation
    """
    ename: int
    id_name: str
    cname: str
    roles: list[int] = field(default_factory=list)
    positions: set[str] = field(default_factory=set)
    ban_rate: float = 0.0
    eng_name: str = ''


class HeroGraph:
    """A directed weighted graph storing hero counter and pair relationships.

    The graph has three edge sets:
        - counter edges (directed): A -> B means A counters B, weight = counter_index
        - countered-by edges (directed): reverse index of counter edges
        - pair edges (undirected): A <-> B means they synergize, stores (pair_index, pair_wr)

    Representation Invariants:
        - Every key in _counter_edges and _countered_by_edges is also in _nodes
        - If _counter_edges[a][b] == w, then _countered_by_edges[b][a] == w
        - If _pair_edges[a][b] == (pi, pw), then _pair_edges[b][a] == (pi, pw)
    """
    _nodes: dict[str, HeroNode]
    _counter_edges: dict[str, dict[str, float]]
    _countered_by_edges: dict[str, dict[str, float]]
    _pair_edges: dict[str, dict[str, tuple[float, float]]]

    def __init__(self) -> None:
        """Initialize an empty hero graph."""
        self._nodes = {}
        self._counter_edges = {}
        self._countered_by_edges = {}
        self._pair_edges = {}

    def add_node(self, node: HeroNode) -> None:
        """Add a hero node to the graph.

        Preconditions:
            - node.id_name != ''
        """
        self._nodes[node.id_name] = node
        self._counter_edges.setdefault(node.id_name, {})
        self._countered_by_edges.setdefault(node.id_name, {})
        self._pair_edges.setdefault(node.id_name, {})

    def get_node(self, id_name: str) -> HeroNode | None:
        """Return the hero node with the given id_name, or None if not found."""
        return self._nodes.get(id_name)

    def get_all_nodes(self) -> dict[str, HeroNode]:
        """Return a dictionary of all hero nodes keyed by id_name."""
        return self._nodes

    def add_counter_edge(self, source: str, target: str, counter_index: float) -> None:
        """Add a directed counter edge: source counters target with given strength."""
        self._counter_edges[source][target] = counter_index
        self._countered_by_edges[target][source] = counter_index

    def add_pair_edge(self, hero1: str, hero2: str, pair_index: float,
                      pair_wr: float) -> None:
        """Add an undirected pair/synergy edge between hero1 and hero2."""
        self._pair_edges[hero1][hero2] = (pair_index, pair_wr)
        self._pair_edges[hero2][hero1] = (pair_index, pair_wr)

    def get_counters(self, id_name: str) -> dict[str, float]:
        """Return heroes that id_name counters, as {target: counter_index}."""
        return self._counter_edges.get(id_name, {})

    def get_countered_by(self, id_name: str) -> dict[str, float]:
        """Return heroes that counter id_name, as {source: counter_index}."""
        return self._countered_by_edges.get(id_name, {})

    def get_pairs(self, id_name: str) -> dict[str, tuple[float, float]]:
        """Return synergy partners of id_name, as {partner: (pair_index, pair_wr)}."""
        return self._pair_edges.get(id_name, {})

    def get_nodes_by_role(self, role: int) -> list[HeroNode]:
        """Return all hero nodes that have the given role (primary or secondary)."""
        return [node for node in self._nodes.values() if role in node.roles]

    def get_nodes_by_position(self, position: str) -> list[HeroNode]:
        """Updated query logic: uses set operations for multi-position search."""
        target_pos = position.lower().strip()
        return [node for node in self._nodes.values() if target_pos in node.positions]


if __name__ == '__main__':
    import python_ta
    python_ta.check_all(config={
        'max-line-length': 100,
        'extra-imports': [],
        'allowed-io': [],
    })