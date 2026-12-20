"""Read-only allocation proposals. The API rechecks constraints inside its write transaction."""

from collections import deque
from dataclasses import dataclass
from time import perf_counter


def remaining(request: dict) -> int:
    return request["quantity"] - request["committed"] - request["delivered"]


def available(s: dict) -> int:
    return max(0, s["quantity"] - s["committed"])


def limit(row: dict, maximum: int) -> int:
    cap = row.get("capacity")
    return maximum if cap is None else min(cap, maximum)


def validate(request: dict, stock: dict, quantity: int) -> str | None:
    if request["org_id"] != stock["org_id"]:
        return "Different relief organizations"
    if request["status"] not in {"approved", "partial"}:
        return "Human approval required"
    if not request["accessible"]:
        return "Access has not been verified"
    if request["item"].strip().casefold() not in {
        x.strip().casefold() for x in [stock["item"], *stock.get("compatible_with", [])]
    }:
        return "No compatible supplies"
    if stock["travel_minutes"] > request["max_minutes"]:
        return "Travel time exceeds the deadline"
    if quantity < 1 or quantity > remaining(request):
        return "Quantity is outside outstanding demand"
    if quantity > available(stock):
        return "Not enough uncommitted stock"
    if quantity > limit(stock, quantity) or quantity > limit(request, quantity):
        return "Trip capacity exceeded"
    return None


@dataclass
class Edge:
    to: int
    back: int
    capacity: int


def _optimize(stock, requests, matrix):
    # Integral max-flow with progressive demand ceilings. Reverse edges let a
    # flexible request change supplier in order to accommodate a constrained one.
    n, m = len(stock), len(requests)
    sink = n + m + 1
    graph = [[] for _ in range(sink + 1)]

    def add(a, b, cap):
        edge = Edge(b, len(graph[b]), cap)
        graph[a].append(edge)
        graph[b].append(Edge(a, len(graph[a]) - 1, 0))
        return edge

    for j, s in enumerate(stock):
        add(0, j + 1, limit(s, available(s)))
    routes = {
        (i, j): add(j + 1, n + i + 1, maximum) for (i, j), maximum in matrix.items()
    }
    demand = [add(n + i + 1, sink, 0) for i in range(m)]
    prior = [0] * m
    # Five coverage bands. Each round preserves previously achieved coverage.
    for stage in range(1, 6):
        for i, r in enumerate(requests):
            goal = limit(r, (remaining(r) * stage + 4) // 5)
            demand[i].capacity += goal - prior[i]
            prior[i] = goal
        # Dinic blocking flows with explicit paths avoid both recursive walks
        # and a full graph traversal per request in a large, sparse workload.
        while True:
            depth = [-1] * (sink + 1)
            depth[0] = 0
            queue = deque([0])
            while queue and depth[sink] < 0:
                a = queue.popleft()
                for e in graph[a]:
                    if e.capacity > 0 and depth[e.to] < 0:
                        depth[e.to] = depth[a] + 1
                        queue.append(e.to)
            if depth[sink] < 0:
                break
            cursor = [0] * (sink + 1)
            nodes = [0]
            while nodes:
                a = nodes[-1]
                if a == sink:
                    path = [graph[v][cursor[v]] for v in nodes[:-1]]
                    delta = min(e.capacity for e in path)
                    for e in path:
                        e.capacity -= delta
                        graph[e.to][e.back].capacity += delta
                    nodes = [0]
                    continue
                while cursor[a] < len(graph[a]):
                    e = graph[a][cursor[a]]
                    if e.capacity and depth[e.to] == depth[a] + 1:
                        nodes.append(e.to)
                        break
                    cursor[a] += 1
                else:
                    nodes.pop()
                    if nodes:
                        cursor[nodes[-1]] += 1
    return {key: matrix[key] - e.capacity for key, e in routes.items()}


def plan(stock: list[dict], requests: list[dict]) -> dict:
    """Compare first-come, fastest-compatible supply against a fairer max flow."""
    start = perf_counter()
    stock = sorted(stock, key=lambda s: (s["travel_minutes"], s["id"]))
    requests = sorted(requests, key=lambda r: (r.get("created_at", ""), r["id"]))
    free = [limit(s, available(s)) for s in stock]
    matrix = {}
    greedy = {}
    issues = []
    for i, r in enumerate(requests):
        reasons = set()
        need = limit(r, remaining(r))
        for j, s in enumerate(stock):
            reason = validate(r, s, 1)
            if reason:
                reasons.add(reason)
                continue
            matrix[i, j] = min(limit(r, remaining(r)), limit(s, available(s)))
            greedy[i, j] = min(need, free[j])
            free[j] -= greedy[i, j]
            need -= greedy[i, j]
        issues.append(sorted(reasons))
    midpoint = perf_counter()
    optimized = _optimize(stock, requests, matrix)
    end = perf_counter()

    def summarize(allocation):
        rows = []
        shares = []
        for i, r in enumerate(requests):
            accepted = [
                (s["id"], allocation[i, j])
                for j, s in enumerate(stock)
                if allocation.get((i, j))
            ]
            total = sum(q for _, q in accepted)
            need = remaining(r)
            if need:
                shares.append(total / need)
            unmet = need - total
            if not accepted:
                accepted = [(None, 0)]
            for k, (sid, q) in enumerate(accepted):
                last = k == len(accepted) - 1
                reason = "Compatible, accessible and within time and capacity limits"
                if unmet and last:
                    if any((i, j) in matrix for j in range(len(stock))):
                        reason = "Shortage after shared stock and trip capacity limits"
                    else:
                        reason = ", ".join(issues[i]) or "No stock listed"
                rows.append(
                    {
                        "request_id": r["id"],
                        "stock_id": sid,
                        "quantity": q,
                        "unmet": unmet if last else 0,
                        "reason": reason,
                    }
                )
        denominator = len(shares) * sum(x * x for x in shares)
        return rows, {
            "unmet": sum(row["unmet"] for row in rows),
            "jain_fulfillment": round(sum(shares) ** 2 / denominator, 5)
            if denominator
            else None,
        }

    baseline, bm = summarize(greedy)
    best, om = summarize(optimized)
    return {
        "greedy": baseline,
        "optimized": best,
        "metrics": {
            "greedy": dict(bm, runtime_ms=round((midpoint - start) * 1000, 3)),
            "optimized": dict(om, runtime_ms=round((end - midpoint) * 1000, 3)),
        },
    }
