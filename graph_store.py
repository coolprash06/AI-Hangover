"""All knowledge-graph code for AI-Hangover (NetworkX for now; only this file changes when we move to Neo4j).

Nodes are entities (e.g. "ahead", "postgres"). Edges are facts between them (e.g. ahead --uses--> postgres).
Each edge remembers which memory it came from, so forgetting a memory can remove its facts.
"""

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import networkx as nx

import config

DEFAULT_PATH = config.DATA_DIR / "graph.json"


def _key(name: str) -> str:
    """Basic entity resolution: "  Ahead " and "ahead" become the same node key."""
    return name.strip().lower()


class GraphStore:
    def __init__(self, path: Path | str | None = None):
        """Load the graph from a JSON file (tests pass a temp file), or start empty if it doesn't exist."""
        self.path = Path(path) if path else DEFAULT_PATH
        # MultiDiGraph: edges have a direction, and two nodes can have several edges (several facts).
        self.graph = nx.MultiDiGraph()
        self._mtime = None  # file's modified time when we last loaded or saved it (None = never)
        self._refresh()

    def _file_mtime(self):
        """The JSON file's modified time in nanoseconds, or None if the file doesn't exist yet."""
        return self.path.stat().st_mtime_ns if self.path.exists() else None

    def _refresh(self) -> None:
        """Reload the graph from the file if another process changed it since we last loaded or saved.
        Each Claude Code session runs its own server process, all sharing this one file, so without
        this a process could read stale facts or overwrite another process's changes."""
        mtime = self._file_mtime()
        if mtime is not None and mtime != self._mtime:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.graph = nx.node_link_graph(data, directed=True, multigraph=True, edges="links")
            self._mtime = mtime

    def _save(self) -> None:
        """Write the whole graph to the JSON file. Called after every change."""
        data = nx.node_link_data(self.graph, edges="links")
        self.path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        self._mtime = self._file_mtime()  # remember our own write, so we don't needlessly reload it

    def _edge_to_fact(self, subject_key, object_key, edge_key, attrs) -> dict:
        """Turn one edge into a readable fact dict, using the original labels."""
        return {
            "subject": self.graph.nodes[subject_key]["label"],
            "relation": attrs["relation"],
            "object": self.graph.nodes[object_key]["label"],
            "memory_id": attrs["memory_id"],
            "created_at": attrs["created_at"],
            "edge_key": edge_key,  # lets improve() remove this exact edge
        }

    def add_facts(self, facts: list[dict], memory_id: str) -> None:
        """Add (subject, relation, object) facts that came from one memory."""
        self._refresh()  # pick up changes made by other server processes
        now = datetime.now(timezone.utc).isoformat()
        for fact in facts:
            subject, obj = _key(fact["subject"]), _key(fact["object"])
            # Add nodes only if new, so an existing node keeps its first label.
            for key, label in ((subject, fact["subject"]), (obj, fact["object"])):
                if key not in self.graph:
                    self.graph.add_node(key, label=label.strip())
            self.graph.add_edge(subject, obj, relation=fact["relation"], memory_id=memory_id, created_at=now)
        self._save()

    def facts_about(self, entity: str) -> list[dict]:
        """All facts where the entity is the subject (out edges) or the object (in edges)."""
        self._refresh()  # pick up changes made by other server processes
        key = _key(entity)
        if key not in self.graph:
            return []
        edges = list(self.graph.out_edges(key, keys=True, data=True))
        edges += list(self.graph.in_edges(key, keys=True, data=True))
        return [self._edge_to_fact(u, v, k, attrs) for u, v, k, attrs in edges]

    def find_entities(self, text: str) -> list[str]:
        """Known entities whose name appears in the text (case-insensitive, whole words only,
        so the entity "go" does not match inside "good")."""
        self._refresh()  # pick up changes made by other server processes
        text = text.lower()
        return [key for key in self.graph.nodes if re.search(r"\b" + re.escape(key) + r"\b", text)]

    def remove_memory(self, memory_id: str) -> int:
        """Remove every edge that came from this memory, then drop nodes left with no edges.
        Returns how many edges were removed."""
        self._refresh()  # pick up changes made by other server processes
        to_remove = [
            (u, v, k) for u, v, k, attrs in self.graph.edges(keys=True, data=True)
            if attrs["memory_id"] == memory_id
        ]
        self._remove_edges(to_remove)
        return len(to_remove)

    def remove_facts(self, facts: list[dict]) -> None:
        """Remove specific facts (as returned by facts_about / all_facts), e.g. outdated ones found by improve()."""
        self._refresh()  # pick up changes made by other server processes
        self._remove_edges([(_key(f["subject"]), _key(f["object"]), f["edge_key"]) for f in facts])

    def _remove_edges(self, edges: list[tuple]) -> None:
        """Remove specific (subject_key, object_key, edge_key) edges, then drop orphan nodes."""
        for u, v, k in edges:
            if self.graph.has_edge(u, v, k):
                self.graph.remove_edge(u, v, k)
        orphans = [node for node in self.graph.nodes if self.graph.degree(node) == 0]
        self.graph.remove_nodes_from(orphans)
        self._save()

    def all_facts(self) -> list[dict]:
        """Every fact in the graph."""
        self._refresh()  # pick up changes made by other server processes
        return [self._edge_to_fact(u, v, k, attrs) for u, v, k, attrs in self.graph.edges(keys=True, data=True)]


def format_fact(fact: dict) -> str:
    """One fact as a short line: subject —relation→ object."""
    return f"{fact['subject']} —{fact['relation']}→ {fact['object']}"


if __name__ == "__main__":
    # Quick manual test: python graph_store.py (uses a temp file, so the real graph is untouched)
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        store = GraphStore(Path(tmp) / "test_graph.json")
        store.add_facts(
            [
                {"subject": "Ahead", "relation": "uses", "object": "Postgres"},
                {"subject": "Ahead", "relation": "built_with", "object": "FastAPI"},
            ],
            memory_id="mem-1",
        )
        store.add_facts([{"subject": "ahead", "relation": "has_deadline", "object": "December 20"}], memory_id="mem-2")

        print("facts_about('ahead'):")
        for fact in store.facts_about("ahead"):
            print(f"  {format_fact(fact)}  (from {fact['memory_id']})")
        print("find_entities('what does AHEAD use?'):", store.find_entities("what does AHEAD use?"))

        store.remove_memory("mem-1")
        print("After remove_memory('mem-1'):")
        for fact in store.all_facts():
            print(f"  {format_fact(fact)}  (from {fact['memory_id']})")
        print("Nodes left:", list(store.graph.nodes))

        # Reload from disk to show the graph was saved.
        print("Reloaded facts:", [format_fact(f) for f in GraphStore(store.path).all_facts()])
