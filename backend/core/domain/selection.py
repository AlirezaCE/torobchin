"""Price-ordered part selection shared by the build generator and the upgrade
engine.

`by_price` is a STABLE sort on the best offer price, so equal prices keep the
catalog (product pk) order — the same tie-breaking the old per-call
`sorted(...)` + first-match helpers had. The catalog sorts every category once
when it is built (`catalog["byPrice"]`); a sub-list filtered from a sorted list
keeps that order, so `cheapest()` is just a first-match scan.
"""


def price_of(p: dict):
    return p["best"]["priceToman"]


def by_price(products: list) -> list:
    return sorted(products, key=price_of)


def priced_by_category(products: list) -> dict[str, list]:
    """{category: [priced products, cheapest first]} (stable within a price)."""
    out: dict[str, list] = {}
    for p in products:
        if p.get("best") is not None:
            out.setdefault(p["category"], []).append(p)
    return {cat: by_price(lst) for cat, lst in out.items()}


def sorted_categories(products: list, by_price_cat: dict | None = None) -> dict[str, list]:
    """The precomputed catalog lists when given, else computed from `products`."""
    return by_price_cat if by_price_cat is not None else priced_by_category(products)


def cheapest(sorted_lst: list, pred):
    """First product of a price-sorted list that satisfies pred (None if none)."""
    for p in sorted_lst:
        if pred(p):
            return p
    return None


def cheapest_platform(cpu_model: dict, mobos: list, rams: list, ram_min_gb: int, mem_types=None):
    """Cheapest motherboard + RAM pair for a CPU over its supported memory types
    (in `memorySupport` order; a later type wins only when strictly cheaper).
    `mobos` / `rams` must be price-sorted. Returns {mobo, ram, cost} or None."""
    best_option = None
    for mem_type in (mem_types if mem_types is not None else cpu_model["memorySupport"].split(",")):
        mobo = cheapest(mobos, lambda m: m.get("socket") == cpu_model["socket"] and m.get("memoryType") == mem_type)
        ram = cheapest(rams, lambda r: r.get("memoryType") == mem_type and (r.get("capacityGb") or 0) >= ram_min_gb)
        if mobo and ram:
            cost = price_of(mobo) + price_of(ram)
            if best_option is None or cost < best_option["cost"]:
                best_option = {"mobo": mobo, "ram": ram, "cost": cost}
    return best_option
