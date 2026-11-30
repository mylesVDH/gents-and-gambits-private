"""Room types ("looks") of a floor's zones: which floor art each zone gets. Pure data plus pick_look; it uses its own
rng so the map generator's rng (and so every map for a seed) is untouched."""
import random


def _f(fight, hall, outdoor, secret, boss, plain, pylon=None):
    return dict(fight=fight.split(), hall=hall, outdoor=outdoor, secret=secret, boss=boss,
                pylon=pylon or plain, plain=plain)


LOOKS = {
    0: _f("classroom library cafeteria gym", "hallway", "schoolyard", "closet", "auditorium", "hallway"),
    1: _f("greathall armory dungeon", "corridor", "courtyard", "cells", "throne", "greathall"),
    2: _f("smugglers workshop mine cardroom", "tunnel", "grotto", "stash", "den", "smugglers"),
    3: _f("treasure pillars traps", "passage", "court", "niche", "sanctum", "pillars"),
    4: _f("islands monoliths crystals", "bridge", "islands", "rift", "final", "islands", pylon="pylon"),
    5: _f("gallery salon orchestra", "gallery", "salon", "cellar", "ballroom", "salon"),
}


def all_looks(floor_idx):
    d = LOOKS[floor_idx]
    out = set(d["fight"])
    out.update(d[k] for k in ("hall", "outdoor", "secret", "boss", "pylon", "plain"))
    return out


def pick_look(floor_idx, zone):
    d = LOOKS[floor_idx]
    k = zone.kind
    if k == "hall":
        return d["hall"]
    if k == "secret":
        return d["secret"]
    if k == "pylon":
        return d["pylon"]
    if k == "boss":
        return "final" if zone.boss == "celestial" else d["boss"]
    if k == "combat":
        if zone.style == "outdoor":
            return d["outdoor"]
        rng = random.Random(zone.id * 7919 + floor_idx * 131 + zone.rect.x)
        return rng.choice(d["fight"])
    return d["plain"]
