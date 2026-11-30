"""First-time tips: a short hint the first time something comes up, once per save (Settings > Game turns them off
and can show them again).

Hints only look at what every machine can see (the room, the enemies, your own player), so they work the same on
the host and on co-op clients, each from their own save. Key names come from the player's own bindings, or the
controller's buttons when that is what they are playing with.
"""
import pygame
from .settings import W, H


def _foes(w):
    return [e for e in w.enemies if not e.dead and getattr(e, "active", True) and getattr(e, "spawn_t", 0) <= 0]


def _others_down(w, me):
    return [p for p in w.visible_players() if p is not me and getattr(p, "downed", False) and not p.dead]


def _mixed(me):
    t = me.boon_choice.get("types") or ()
    return "item" in t and "boon" in t


def _level_hint(me):
    if "item" not in (me.boon_choice.get("types") or ["item"]):
        return "Level up! Kills fill the blue bar under your HP. Your first level lets you pick a god's blessing."
    return "Level up! Kills fill the blue bar under your HP, and every level you pick one item."


def _zone_kind(w, me):
    """The kind of map zone you stand in (None off the map)."""
    lv = getattr(w, "level", None)
    z = lv.zone_at(me.pos) if lv is not None and me is not None else None
    return z.kind if z is not None else None


def _interactable(w, cls_name):
    return any(type(it).__name__ == cls_name and getattr(it, "alive", True)
               for it in getattr(w.room, "interactables", []))


# key, when it shows (world, me), text (controls, controller?, world, me). Earlier ones win when several are due.
HINTS = [
    ("move", lambda w, me: True,
     lambda c, pad, w, me: (f"Move with {c.move_label(pad)}, aim with the right stick and hold {c.label('fire', pad)} "
                            "to shoot." if pad else
                            f"Move with {c.move_label(pad)}, aim with the mouse and hold {c.label('fire', pad)} "
                            "to shoot.")),
    ("level", lambda w, me: bool(me.boon_choice) and me.boon_choice.get("kind") == "level" and not _mixed(me),
     lambda c, pad, w, me: (_level_hint(me) + " Point at it with the left stick and press A." if pad else
                            _level_hint(me) + " Click it twice, or press 1, 2 or 3.")),
    # the first level picker is blessings only; from the second on, every card set is two items and a blessing
    ("level_cards", lambda w, me: bool(me.boon_choice) and me.boon_choice.get("kind") == "level" and _mixed(me),
     lambda c, pad, w, me: ("Level up! Kills fill the blue bar under your HP, and every level you pick one card: "
                            "two items and a god's blessing." +
                            (" Point at it with the left stick and press A." if pad else
                             " Click it twice, or press 1, 2 or 3."))),
    ("ability_card", lambda w, me: bool(me.boon_choice) and me.boon_choice.get("kind") == "level"
     and "ability" in (me.boon_choice.get("types") or ()),
     lambda c, pad, w, me: "A teal ability card upgrades your special (or your Heal Gun or blade). "
                           "It goes up to Lv 3 and shows what the next rank does."),
    ("boon", lambda w, me: bool(me.boon_choice) and me.boon_choice.get("kind") not in ("level", "quests"),
     lambda c, pad, w, me: ("Pick one upgrade: point at it with the left stick and press A." if pad else
                            "Pick one upgrade: click it twice, or press 1, 2 or 3.")),
    ("downed", lambda w, me: getattr(me, "downed", False),
     lambda c, pad, w, me: "You're down! A teammate standing next to you can bring you back."),
    ("revive", lambda w, me: bool(_others_down(w, me)),
     lambda c, pad, w, me: f"{_others_down(w, me)[0].name} is down. Stand next to them to revive them."),
    ("fight", lambda w, me: bool(_foes(w)),
     lambda c, pad, w, me: (f"{c.label('dash', pad)} dashes: nothing can hit you mid-dash. "
                            f"{c.label('special', pad)} is your character's special.")),
    ("patrol", lambda w, me: any(getattr(e, "mode", "") == "patrol" for e in _foes(w)),
     lambda c, pad, w, me: "Enemies patrol their rooms. Get close or shoot one and its whole room comes for you."),
    ("boss", lambda w, me: any(e.boss for e in _foes(w)),
     lambda c, pad, w, me: "A boss! The name of each attack flashes above it just before it comes."),
    ("elite", lambda w, me: any(getattr(e, "elite", None) for e in _foes(w)),
     lambda c, pad, w, me: "Elites glow in their colour: they are tougher and have an extra trick."),
    ("blank", lambda w, me: getattr(me, "blanks", 0) > 0 and len(_foes(w)) >= 3
     and sum(1 for b in w.bullets if getattr(b, "owner", "") == "enemy") >= 12,
     lambda c, pad, w, me: f"In a tight spot? {c.label('blank', pad)} uses a blank: it clears the bullets around you."),
    ("low", lambda w, me: not me.downed and me.hp < me.max_hp * 0.35,
     lambda c, pad, w, me: "Low on health! Some rooms leave hearts when you clear them, and fountains heal."),
    ("item", lambda w, me: sum(getattr(me, "items", {}).values()) > 0,
     lambda c, pad, w, me: (f"Items stack with each other. Hold {c.label('stats', pad)} to see your items and "
                            "stats.")),
    ("active", lambda w, me: bool(getattr(me, "active", None)),
     lambda c, pad, w, me: f"You have an active item: {c.label('active', pad)} uses it, then it recharges."),
    ("weapons", lambda w, me: len(getattr(me, "weapons", [])) > 1,
     lambda c, pad, w, me: ("A second gun! Switch with the D-pad." if pad else
                            "A second gun! Switch with the number keys.")),
    ("zoom", lambda w, me: getattr(w, "level", None) is not None and w.time > 20,
     lambda c, pad, w, me: "Scroll the mouse wheel to zoom the view in and out."),
    ("shop", lambda w, me: _zone_kind(w, me) == "shop",
     lambda c, pad, w, me: f"A shop: walk up to something and press {c.label('interact', pad)} to buy it."),
    ("altar", lambda w, me: any(type(it).__name__ == "BossAltar" and getattr(it, "alive", True)
                                and it.pos.distance_to(me.pos) < 450 for it in getattr(w.room, "interactables", [])),
     lambda c, pad, w, me: (f"A boss altar: {c.label('interact', pad)} starts the fight and the room locks."
                            + (" Everyone has to be at the altar." if w.multiplayer else ""))),
    ("exit", lambda w, me: _zone_kind(w, me) == "exit",
     lambda c, pad, w, me: "The exit opens with 3 Boss Keys. Every boss you beat drops one."),
]
SHOW = 7.0   # seconds a tip stays up
GAP = 1.2    # seconds between tips
FIRST = 0.8  # the first tip waits until the room has faded in


class Hints:
    def __init__(self, app):
        self.app = app
        self.cur = None   # [key, text, time left]
        self.gap = FIRST

    def enabled(self):
        return self.app.meta.settings.get("hints", True)

    def update(self, dt, w, frozen=False):
        """frozen: paused / the map is open (the tip waits)."""
        me = getattr(w, "player", None)
        if me is None or not self.enabled():
            self.cur = None
            return
        if frozen:
            return
        if self.cur is not None:
            self.cur[2] -= dt
            if self.cur[2] <= 0:
                self.cur = None
                self.gap = GAP
            return
        self.gap -= dt
        if self.gap > 0 or getattr(w, "fade", 0) > 0:
            return
        meta = self.app.meta
        seen = meta.hints_seen
        for key, when, text in HINTS:
            if key in seen:
                continue
            try:
                due = when(w, me)
            except (AttributeError, TypeError, IndexError, KeyError):
                due = False
            if not due:
                continue
            try:
                msg = text(self.app.controls, self.app.pad.active, w, me)
            except (AttributeError, TypeError, IndexError, KeyError):
                continue
            seen.append(key)
            meta.save()
            self.cur = [key, msg, SHOW]
            return

    def draw(self, surf):
        if self.cur is None or not self.enabled():
            return
        from . import theme as T
        key, msg, t = self.cur
        k = max(0.0, min(1.0, t / 0.35, (SHOW - t) / 0.25))
        f = T.body(16)
        lines = T.wrap(f, msg, 500)[:3]
        wd = max(f.size(ln)[0] for ln in lines) + 96
        h = 22 + 24 * len(lines)
        r = pygame.Rect(0, 0, max(300, wd), h)
        r.midbottom = (W // 2, H - 10)  # the bottom edge, between the health and gun panels
        r.y += int((1 - k) * 12)
        panel = pygame.Surface(r.size, pygame.SRCALPHA)
        panel.fill((*T.BG_DEEP, int(225 * k)))
        surf.blit(panel, r)
        pygame.draw.rect(surf, T.GOLD, (r.x, r.y, 4, r.height))
        pygame.draw.rect(surf, T.LINE_HI, r, 1)
        T.caps(surf, "TIP", (r.x + 20, r.y + 13), T.GOLD, 13)
        for i, ln in enumerate(lines):
            T.text(surf, f, ln, (r.x + 72, r.y + 11 + i * 24), T.TEXT, "topleft", int(255 * k))
