"""The memory lifecycle: connects llm.py (fact extraction), vector_store.py (meaning search)
and graph_store.py (how facts connect) into remember / recall / forget."""

import re
import sys
import uuid

import llm
import vector_store
from graph_store import GraphStore, format_fact

# The knowledge graph (data/graph.json). Tests replace this with a temp-file graph.
graph = GraphStore()

# Recall settings.
MIN_SCORE = 0.3     # ignore vector matches less similar than this
MAX_CHARS = 1500    # hard cap on recall output, to save the agent's tokens

# Guardrail: patterns that look like secrets. Memory is sent to an LLM and a cloud DB, so secrets must never get in.
SECRET_PATTERNS = [
    # Known API key prefixes: OpenAI (sk-), Groq (gsk_), GitHub (ghp_, github_pat_), AWS (AKIA), Google (AIza), Slack (xox?-)
    re.compile(r"\b(sk-|gsk_|ghp_|github_pat_|AKIA|AIza|xox[abp]-)[A-Za-z0-9_\-]{8,}"),
    # Long random-looking strings: 32+ letters/digits with at least one of each.
    re.compile(r"\b(?=[A-Za-z0-9]*\d)(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{32,}\b"),
    # A secret-type word followed by a value, e.g. "password: hunter2", "api_key=abc", "api key is xyz".
    re.compile(
        r"\b(password|passwd|pwd|api[_ -]?key|secret[_ -]?key|access[_ -]?token|auth[_ -]?token|private[_ -]?key)"
        r"\s*(is|=|:)\s*\S+",
        re.IGNORECASE,
    ),
]


def looks_like_secret(text: str) -> bool:
    """True if any secret pattern matches the text."""
    return any(pattern.search(text) for pattern in SECRET_PATTERNS)


def remember(text: str, project: str | None = None) -> dict:
    """Store a memory: text -> vector DB, extracted facts -> knowledge graph."""
    if looks_like_secret(text):
        return {"stored": False, "reason": "Text looks like it contains a secret (API key, token or password). Not stored."}

    metadata = {"project": project} if project else {}
    memory_id = vector_store.add_memory(text, metadata)

    # If the LLM is unavailable, keep the memory (it is still searchable) but with no graph facts.
    try:
        facts = llm.extract_facts(text)
    except Exception as error:
        print(f"[memory] fact extraction failed ({type(error).__name__}); stored text only", file=sys.stderr)
        facts = []
    graph.add_facts(facts, memory_id)
    return {"stored": True, "id": memory_id, "facts": facts}


def recall(query: str, limit: int = 5) -> str:
    """Find memories by meaning, plus related graph facts, as compact text for an AI agent."""
    # 1. Vector search: memories closest in meaning, keeping only good enough matches.
    hits = [hit for hit in vector_store.search(query, limit) if hit["score"] >= MIN_SCORE]
    hit_ids = {hit["id"] for hit in hits}

    # 2. Entities to look up: those named in the query, plus subjects/objects of facts from the found memories.
    entities = set(graph.find_entities(query))
    for fact in graph.all_facts():
        if fact["memory_id"] in hit_ids:
            entities.add(fact["subject"].lower())
            entities.add(fact["object"].lower())

    # 3. One hop in the graph: every fact touching those entities, without duplicates.
    facts, seen = [], set()
    for entity in sorted(entities):
        for fact in graph.facts_about(entity):
            triple = (fact["subject"].lower(), fact["relation"], fact["object"].lower())
            if triple not in seen:
                seen.add(triple)
                facts.append(fact)

    if not hits and not facts:
        return "No relevant memories found."

    # 4. Build the output, two sections.
    lines = ["Memories:"]
    lines += [f"[{hit['id']}] {hit['text']} ({hit['created_at'][:10]})" for hit in hits] or ["(none)"]
    lines += ["", "Related facts:"]
    lines += [format_fact(fact) for fact in facts] or ["(none)"]

    # 5. Hard cap on length: add whole lines until the next one would go over the limit.
    output = ""
    for line in lines:
        if len(output) + len(line) + 1 > MAX_CHARS:
            return output + "...(truncated)"
        output += line + "\n"
    return output.rstrip()


def forget(memory_id: str) -> str:
    """Delete one memory from BOTH the vector DB and the graph."""
    try:
        uuid.UUID(memory_id)  # Qdrant ids are UUIDs; reject anything else with a clear message
    except ValueError:
        return f"'{memory_id}' is not a valid memory id (ids are shown in brackets in recall output)."
    vector_store.delete_memories([memory_id])
    removed = graph.remove_memory(memory_id)
    return f"Forgot memory {memory_id} (and {removed} graph facts)."


DUPLICATE_THRESHOLD = 0.95  # memories at least this similar are treated as the same memory


def _cosine(a: list[float], b: list[float]) -> float:
    """Cosine similarity: 1.0 = same direction (same meaning), 0 = unrelated."""
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(y * y for y in b) ** 0.5
    return dot / (norm_a * norm_b)


def improve(project: str | None = None) -> str:
    """Maintain memory: merge near-duplicate memories and resolve contradicting graph facts.
    If project is given, only that project's memories are checked for duplicates. Returns a short report."""
    report = []

    # 1. Duplicates: compare every pair of memories; keep the newest of each near-identical pair.
    memories = vector_store.get_all(with_vectors=True)
    if project:
        memories = [m for m in memories if m.get("project") == project]
    memories.sort(key=lambda m: m["created_at"], reverse=True)  # newest first
    to_forget = set()
    for i, newer in enumerate(memories):
        if newer["id"] in to_forget:
            continue  # already marked as a duplicate of something even newer
        for older in memories[i + 1:]:
            if older["id"] not in to_forget and _cosine(newer["vector"], older["vector"]) >= DUPLICATE_THRESHOLD:
                to_forget.add(older["id"])
                report.append(f"Duplicate: removed \"{older['text']}\" (kept newer \"{newer['text']}\")")
    for memory_id in to_forget:
        forget(memory_id)

    # 2. Contradictions: group facts by (subject, relation); a group with different objects may conflict.
    groups = {}
    for fact in graph.all_facts():
        groups.setdefault((fact["subject"].lower(), fact["relation"]), []).append(fact)
    for (subject, relation), facts in groups.items():
        objects = sorted({fact["object"] for fact in facts})
        if len(objects) < 2:
            continue  # all facts agree, nothing to check
        try:
            conflict = llm.facts_conflict(facts[0]["subject"], relation, objects)
        except Exception as error:
            report.append(f"Skipped {subject} {relation}: LLM check failed ({type(error).__name__})")
            continue
        if conflict:
            facts.sort(key=lambda f: f["created_at"], reverse=True)  # newest first
            newest, older = facts[0], facts[1:]
            graph.remove_facts(older)
            removed = ", ".join(f["object"] for f in older)
            report.append(f"Contradiction: {format_fact(newest)} kept; removed older: {removed}")

    if not report:
        return "Memory is clean: no duplicates or contradictions found."
    return "\n".join(report)


if __name__ == "__main__":
    # Quick manual test: python memory.py (temp graph file + deletes its test memories at the end)
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        graph = GraphStore(Path(tmp) / "test_graph.json")  # never touch the real graph
        test_ids = []
        try:
            for sentence in [
                "Zephyr is a weather dashboard built with Svelte and Go.",
                "Zephyr stores its readings in TimescaleDB.",
                "The Zephyr team decided to deploy on Fly.io.",
            ]:
                result = remember(sentence, project="zephyr-test")
                test_ids.append(result["id"])
                print(f"Remembered: {sentence}  -> {len(result['facts'])} facts")

            print("\n--- recall('What is Zephyr built with?') ---")
            print(recall("What is Zephyr built with?"))

            print("\n--- Guardrail test ---")
            print(remember("my key is gsk_abc123def456ghi789"))
        finally:
            print("\n--- Cleanup ---")
            for memory_id in test_ids:
                print(forget(memory_id))

        # improve() test: only touches memories tagged "zephyr-test", and the graph is still the temp one.
        print("\n--- improve() test ---")
        test_ids = []
        try:
            for sentence in [
                "Zephyr uses TimescaleDB to store sensor readings.",
                "Zephyr uses TimescaleDB for storing sensor readings.",  # near-duplicate of the line above
                "Zephyr deadline is Jan 5.",
                "Zephyr deadline moved to Jan 9.",  # newer fact that replaces Jan 5
            ]:
                result = remember(sentence, project="zephyr-test")
                test_ids.append(result["id"])
                print(f"Remembered: {sentence}  -> {[(f['relation'], f['object']) for f in result['facts']]}")

            print("\nReport:")
            print(improve(project="zephyr-test"))
            print("\nFacts left:", [format_fact(f) for f in graph.all_facts()])
        finally:
            print("\n--- Cleanup ---")
            for memory_id in test_ids:
                print(forget(memory_id))  # forgetting an already-removed duplicate is harmless
