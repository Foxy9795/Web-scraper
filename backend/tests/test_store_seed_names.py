import collections

from app.services.store_registry import CANONICAL_STORES


def test_registry_slugs_and_domains_are_unique_and_names_can_be_made_unique():
    # `stores.name` is unique in the database; main.py names a repeated brand with its domain, so only slug and domain must be unique in the registry itself
    assert not [k for k, n in collections.Counter(s["slug"] for s in CANONICAL_STORES).items() if n > 1]
    assert not [k for k, n in collections.Counter(s["domain"] for s in CANONICAL_STORES).items() if n > 1]
    used, names = set(), []
    for s in CANONICAL_STORES:
        name = s["name"] if s["name"] not in used else f'{s["name"]} ({s["domain"]})'
        used.add(name)
        names.append(name)
    assert len(set(names)) == len(CANONICAL_STORES)
