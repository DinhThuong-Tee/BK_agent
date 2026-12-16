"""Reading the study profile: the nodes and edges matching a query (``query_local_graph``; the profile table, the
agent's read tool) and deadlines due in the next three days, derived when read and never stored.

The store is ``private_graph``, read as ``private_graph.<name>``: a test that patches ``private_graph.schedule`` or
``DB_PATH`` changes what is read here too.
"""
import json
from datetime import datetime, timedelta

from app.core.clock import LOCAL_TZ
from app.core.codes import normalize_code
from mcp_servers.services.study_profile import private_graph
from mcp_servers.services.study_profile.schedule_times import readable_occurrences

UPCOMING = "SẮP_ĐẾN_HẠN"


def _contains(text):
    """A LIKE pattern matching ``text`` literally: % and _ in a query are characters, not wildcards (plan item P3)."""
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def upcoming_deadline_edges(current):
    """Deadlines due in the next three days, derived when read and never stored (a stored copy goes stale, and the
    read path had to delete and rewrite it on every query)."""
    edges = []
    for event in private_graph.schedule():
        if event.get("event_kind") != "deadline":
            continue
        due = readable_occurrences(event, current, current + timedelta(days=3))
        if any(current <= start <= current + timedelta(days=3) for start, _ in due):
            edges.append({"src": "event:" + event["id"], "relation": UPCOMING, "dst": "time:" + event["id"],
                          "source": "derived", "recorded_at": None, "effective_status": "active"})
    return edges


def query_local_graph(query=""):
    current = datetime.now(LOCAL_TZ)
    try:
        canonical_query = normalize_code(query) if query else ''
    except ValueError:
        canonical_query = query.upper()
    ids = []
    with private_graph.connection() as conn:
        rows = conn.execute("SELECT * FROM nodes WHERE label LIKE ? ESCAPE '\\' OR id LIKE ? ESCAPE '\\' "
                            "OR kind LIKE ? ESCAPE '\\' LIMIT 100",
                            (_contains(query), _contains(canonical_query), _contains(query))).fetchall()
        if query and rows:
            ids = [row['id'] for row in rows]
            placeholders = ','.join('?' for _ in ids)
            edges = conn.execute(f'SELECT * FROM edges WHERE src IN ({placeholders}) OR dst IN ({placeholders}) LIMIT 500', (*ids, *ids)).fetchall()
            neighbor_ids = ({edge['src'] for edge in edges} | {edge['dst'] for edge in edges}) - set(ids)
            if neighbor_ids:
                neighbors = sorted(neighbor_ids)[:200]
                rows.extend(conn.execute('SELECT * FROM nodes WHERE id IN (' + ','.join('?' for _ in neighbors) + ')', neighbors).fetchall())
        elif query:
            edges = []
        else:
            edges = conn.execute("SELECT * FROM edges LIMIT 500").fetchall()
    stored = [dict(edge) for edge in edges if edge["relation"] != UPCOMING]  # copies older versions stored are stale
    derived = [edge for edge in upcoming_deadline_edges(current) if not query or edge["src"] in ids or edge["dst"] in ids]
    return {"nodes": [{**dict(row), "data": json.loads(row["data"])} for row in rows], "edges": stored + derived}
