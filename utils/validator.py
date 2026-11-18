"""Deterministic product matching for model-proposed orders."""


def normalize(text):
    return " ".join(str(text or "").casefold().strip().split())


def find_product(products, product_name):
    """Return a product only when the proposed name identifies one safely.

    The model is instructed to return the exact catalogue name.  A small,
    unambiguous containment fallback makes normal punctuation variations work
    without silently turning a vague request into an order for the first
    matching product.
    """
    wanted = normalize(product_name)
    if not wanted:
        return None

    exact = [p for p in products if normalize(p["name"]) == wanted]
    if len(exact) == 1:
        return exact[0]

    candidates = [
        p for p in products
        if wanted in normalize(p["name"]) or normalize(p["name"]) in wanted
    ]
    return candidates[0] if len(candidates) == 1 else None
