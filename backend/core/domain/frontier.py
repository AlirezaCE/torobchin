"""Port of src/lib/domain/frontier.ts."""


def pareto_frontier(builds: list) -> list:
    """Sort by total asc (score desc on ties); keep a build only if its score
    beats every cheaper kept build."""
    sorted_builds = sorted(builds, key=lambda b: (b["total"], -b["score"]))
    frontier = []
    max_score = float("-inf")
    for b in sorted_builds:
        if b["score"] > max_score:
            frontier.append(b)
            max_score = b["score"]
    return frontier
