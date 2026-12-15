from __future__ import annotations

from collections import defaultdict, deque

from backend.core.contracts import ForeignKeyEdge


class JoinGraph:
    def __init__(self, edges: list[ForeignKeyEdge]) -> None:
        self._adj: dict[str, list[tuple[str, ForeignKeyEdge]]] = defaultdict(list)
        for edge in edges:
            src = edge.from_table.lower()
            dst = edge.to_table.lower()
            if src == dst:
                continue
            self._adj[src].append((dst, edge))
            self._adj[dst].append((src, edge))

    def shortest_path(
        self,
        start_table: str,
        target_table: str,
        max_hops: int = 4,
    ) -> list[ForeignKeyEdge] | None:
        src = start_table.lower()
        dst = target_table.lower()
        if src == dst:
            return []
        if src not in self._adj or dst not in self._adj:
            return None

        visited: set[str] = {src}
        queue: deque[tuple[str, list[ForeignKeyEdge]]] = deque([(src, [])])

        while queue:
            current, path = queue.popleft()
            if len(path) >= max_hops:
                continue
            for neighbor, edge in self._adj.get(current, ()):
                if neighbor in visited:
                    continue
                next_path = [*path, edge]
                if neighbor == dst:
                    return next_path
                visited.add(neighbor)
                queue.append((neighbor, next_path))

        return None

    def connect_tables(
        self,
        table_names: list[str],
        max_hops: int = 4,
    ) -> tuple[set[str], list[ForeignKeyEdge]]:
        normalized = list(dict.fromkeys(t.lower() for t in table_names))
        connected_tables: set[str] = set(normalized)
        seen_edges: set[tuple[str, str, str, str]] = set()
        result_edges: list[ForeignKeyEdge] = []

        if len(normalized) < 2:
            return connected_tables, result_edges

        anchor = normalized[0]
        for target in normalized[1:]:
            path = self.shortest_path(anchor, target, max_hops=max_hops)
            if not path:
                continue
            for edge in path:
                key = (
                    edge.from_table.lower(),
                    edge.from_column.lower(),
                    edge.to_table.lower(),
                    edge.to_column.lower(),
                )
                if key not in seen_edges:
                    seen_edges.add(key)
                    result_edges.append(edge)
                    connected_tables.add(edge.from_table.lower())
                    connected_tables.add(edge.to_table.lower())

        return connected_tables, result_edges
