"""Draw the knowledge graph as an interactive web page: python visualize.py

Reads every fact through graph_store.GraphStore and writes data/graph.html.
The page uses the vis-network JavaScript library (loaded from a CDN), so no extra Python packages are needed.
Open the file in a browser: drag nodes around, scroll to zoom, hover an arrow to see where the fact came from.
"""

import json

import config
from graph_store import GraphStore, _key

OUTPUT_PATH = config.DATA_DIR / "graph.html"

SUBJECT_COLOUR = "#4C8BF5"  # blue: entity is the subject of at least one fact (e.g. a project)
OBJECT_COLOUR = "#F5A142"   # orange: entity only ever appears as an object (e.g. a tool or a date)

# The page template. __NODES__ and __EDGES__ are replaced with JSON data below.
HTML_TEMPLATE = """<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <title>AI-Hangover knowledge graph</title>
  <script src="https://unpkg.com/vis-network@9.1.9/standalone/umd/vis-network.min.js"></script>
  <style>
    body { margin: 0; font-family: sans-serif; }
    #graph { width: 100vw; height: 100vh; }
    #legend { position: absolute; top: 10px; left: 10px; background: white; padding: 8px;
              border: 1px solid #ccc; border-radius: 4px; font-size: 14px; }
    .dot { display: inline-block; width: 12px; height: 12px; border-radius: 50%; margin-right: 6px; }
    div.vis-tooltip { white-space: pre-line; }  /* show the line break between memory_id and date */
  </style>
</head>
<body>
  <div id="legend">
    <div><span class="dot" style="background: __SUBJECT_COLOUR__"></span>subject of a fact</div>
    <div><span class="dot" style="background: __OBJECT_COLOUR__"></span>only ever an object</div>
  </div>
  <div id="graph"></div>
  <script>
    const nodes = new vis.DataSet(__NODES__);
    const edges = new vis.DataSet(__EDGES__);
    const options = {
      physics: { solver: "forceAtlas2Based", stabilization: { iterations: 200 } },  // nodes spread out and can be dragged
      edges: { arrows: "to", font: { align: "middle", size: 12 }, smooth: { type: "dynamic" } },
      nodes: { shape: "dot", size: 16, font: { size: 16 } },
      interaction: { hover: true }
    };
    new vis.Network(document.getElementById("graph"), { nodes, edges }, options);
  </script>
</body>
</html>
"""


def build_html(facts: list[dict]) -> str:
    """Turn a list of facts (from GraphStore.all_facts) into the HTML page."""
    # Which node keys are ever a subject? Everything else is "only ever an object".
    subjects = {_key(f["subject"]) for f in facts}

    # One node per entity, keyed the same way as in graph_store, showing the original label.
    nodes = {}
    for fact in facts:
        for label in (fact["subject"], fact["object"]):
            key = _key(label)
            if key not in nodes:
                colour = SUBJECT_COLOUR if key in subjects else OBJECT_COLOUR
                nodes[key] = {"id": key, "label": label, "color": colour}

    # One arrow per fact, labelled with the relation; the hover text shows its origin.
    edges = [
        {
            "from": _key(f["subject"]),
            "to": _key(f["object"]),
            "label": f["relation"],
            "title": f"memory_id: {f['memory_id']}\ncreated_at: {f['created_at'][:10]}",  # just the date part
        }
        for f in facts
    ]

    # json.dumps makes the data valid JavaScript; replacing "</" stops a label like "</script>" breaking the page.
    def to_js(data):
        return json.dumps(data).replace("</", "<\\/")

    return (
        HTML_TEMPLATE.replace("__NODES__", to_js(list(nodes.values())))
        .replace("__EDGES__", to_js(edges))
        .replace("__SUBJECT_COLOUR__", SUBJECT_COLOUR)
        .replace("__OBJECT_COLOUR__", OBJECT_COLOUR)
    )


if __name__ == "__main__":
    facts = GraphStore().all_facts()
    OUTPUT_PATH.write_text(build_html(facts), encoding="utf-8")
    print(f"Wrote {len(facts)} facts to {OUTPUT_PATH.resolve()}")
