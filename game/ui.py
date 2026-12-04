"""HUD, minimap, upgrade picker, pause and the M map/upgrades screen (void-arcade theme, see theme.py)."""
import math
import pygame
from .settings import W, H, ROOM, ROOM_OUTER, BOON_RARITY, RARITY_COL, VIEW_INNER, VIEW
from .util import draw_text
from .entities import draw_item_icon
from . import content as C
from . import abilities as AB
from . import theme as T

BAND_H = ROOM_OUTER.top - 2  # the strip above the room


def panel(surf, rect, alpha=220, edge=None, radius=0):
    T.box(surf, rect, T.SURF, edge or T.LINE, 2, alpha)


def bar(surf, rect, frac, col, back=T.BG):
    T.meter(surf, rect, frac, col, back, width=0)


def _engine(run):
    return getattr(run, "final", None) or getattr(run, "final_view", None)


def _hp_block(surf, run, p):
    """Bottom-left: portrait, HP bar, Celestial shields, resources."""
    a = run.assets
    x0, y1 = 20, H - 16
    port = pygame.Rect(x0, y1 - 62, 62, 62)
    T.box(surf, port, T.SURF_HI, T.GOLD, 2, 235)
    tok = T.portrait(a, p.sprite, 58)
    surf.blit(tok, tok.get_rect(center=port.center))
    hp = pygame.Rect(port.right + 12, port.y + 2, 270, 24)
    total = p.max_hp + p.stats["shield"]
    pygame.draw.rect(surf, T.BG, hp)
    inner = hp.inflate(-4, -4)
    hp_w = int(inner.width * p.max_hp / total)
    r = pygame.Rect(inner.x, inner.y, int(hp_w * max(0, p.hp) / p.max_hp), inner.h)
    pygame.draw.rect(surf, T.HP_RED, r)
    if p.stats["shield"] > 0:
        sw = int((inner.width - hp_w) * min(1.0, p.shield_hp / p.stats["shield"]))
        pygame.draw.rect(surf, (90, 160, 255), (inner.x + hp_w, inner.y, sw, inner.h))
    if p.barrier > 0:
        pygame.draw.rect(surf, T.GOLD, (inner.x, inner.y, int(inner.width * min(1, p.barrier / total)), 4))
    pygame.draw.rect(surf, T.LINE_HI, hp, 2)
    txt = f"{int(max(0, p.hp))} / {p.max_hp}" + (f"  +{int(p.shield_hp)}" if p.stats["shield"] or p.shield_hp >= 1 else "")
    T.text(surf, T.body(14, True), txt, hp.center, T.TEXT, "center")
    for i in range(getattr(p, "hit_shield", 0)):
        cx, cy = hp.right + 14 + i * 22, hp.centery
        pts = [(cx, cy - 11), (cx + 9, cy - 6), (cx + 7, cy + 10), (cx - 7, cy + 10), (cx - 9, cy - 6)]
        pygame.draw.polygon(surf, T.PINK, pts)
        pygame.draw.polygon(surf, (255, 221, 244), pts, 2)
    # XP bar: kills fill it; every level is an item pick ("+1" while a pick is waiting)
    need = getattr(p, "need", None) or C.need_xp(getattr(p, "level", 1))
    xb = pygame.Rect(hp.x, hp.bottom + 4, hp.width - 58, 7)
    pygame.draw.rect(surf, T.BG, xb)
    pygame.draw.rect(surf, (120, 230, 255), (xb.x, xb.y, int(xb.width * min(1.0, getattr(p, "xp", 0) / need)), xb.h))
    pygame.draw.rect(surf, (60, 110, 140), xb, 1)
    lv = f"LV {getattr(p, 'level', 1)}"
    lr = T.text(surf, T.body(13, True), lv, (xb.right + 8, xb.centery), (120, 230, 255), "midleft")
    if getattr(p, "level_bank", 0) > 0:
        pulse = 0.5 + 0.5 * math.sin(pygame.time.get_ticks() / 140)
        T.text(surf, T.body(13, True), f"+{p.level_bank}", (lr.right + 5, xb.centery),
               (255, int(200 + 40 * pulse), 90), "midleft")
    res = [(T.GOLD, "circle", p.gold), ((207, 199, 220), "square", p.keys), ((140, 200, 255), "blank", p.blanks),
           (T.VIOLET, "diamond", p.essence)]
    if p.defiance:
        res.append((T.RED, "heart", p.defiance))
    x, y = hp.x, hp.bottom + 15
    f = T.body(16, True)
    for col, shape, val in res:
        c = (x + 7, y + 10)
        if shape == "circle":
            pygame.draw.circle(surf, col, c, 7)
        elif shape == "square":
            pygame.draw.rect(surf, col, (c[0] - 6, c[1] - 6, 12, 12))
        elif shape == "blank":
            pygame.draw.circle(surf, col, c, 7, 3)
        elif shape == "diamond":
            pygame.draw.polygon(surf, col, [(c[0], c[1] - 8), (c[0] + 7, c[1]), (c[0], c[1] + 8), (c[0] - 7, c[1])])
        else:
            pygame.draw.polygon(surf, col, [(c[0], c[1] + 7), (c[0] - 7, c[1] - 1), (c[0] - 4, c[1] - 6),
                                            (c[0], c[1] - 3), (c[0] + 4, c[1] - 6), (c[0] + 7, c[1] - 1)])
        rr = T.text(surf, f, str(val), (x + 18, y), T.TEXT)
        x = rr.right + 16
    return port.y


def _ability_tile(surf, rect, frac_ready, key, name, icon=None, col=T.ORANGE):
    T.box(surf, rect, T.BG, T.LINE_HI if frac_ready < 1 else col, 2, 225)
    if icon is not None:
        surf.blit(icon, icon.get_rect(center=(rect.centerx, rect.centery - 6)))
    else:
        T.text(surf, T.display(20), name[:2].upper(), (rect.centerx, rect.centery - 6), col, "center")
    T.text(surf, T.body(11), T.fit(T.body(11), name, rect.width - 6), (rect.centerx, rect.bottom - 5), T.TEXT_2,
           "midbottom")
    if frac_ready < 1:
        sh = pygame.Surface((rect.width - 4, int((rect.height - 4) * (1 - frac_ready))), pygame.SRCALPHA)
        sh.fill((8, 5, 12, 170))
        surf.blit(sh, (rect.x + 2, rect.y + 2))
    T.key_badge(surf, (rect.right - 3, rect.y + 3), key, T.GOLD, 17, "topright")


def _abilities(surf, run, p, top):
    """Above the HP block: special (RMB), active item (Q) and dash charges."""
    a = run.assets
    y = top - 12 - 64
    sp = C.SPECIALS[p.special]
    from .controls import hud
    _ability_tile(surf, pygame.Rect(20, y, 64, 64), max(0.0, min(1.0, 1 - p.special_cd / p.special_cd_for(p.special))), hud("special"), sp["name"])
    x = 96
    if p.active:
        ad = C.ACTIVES[p.active]
        icon = pygame.Surface((36, 36), pygame.SRCALPHA)
        draw_item_icon(icon, a, p.active, (18, 18), 30)
        _ability_tile(surf, pygame.Rect(x, y, 64, 64), 1 - p.active_cd / ad["cd"], hud("active"), ad["name"], icon,
                      T.RED)
        x += 76
    T.caps(surf, "DASH", (x, y + 30), T.MUTED, 12, 0.12)
    for i in range(int(p.stats["dash"])):
        fill = min(1.0, max(0.0, p.dash_charges - i))
        r = pygame.Rect(x + i * 28, y + 48, 24, 10)
        pygame.draw.rect(surf, T.LINE, r)
        if fill > 0:
            rr = r.copy()
            rr.width = int(r.width * fill)
            pygame.draw.rect(surf, T.CYAN if fill >= 1 else (70, 120, 140), rr)


def _weapon_block(surf, run, p):
    a = run.assets
    w = p.weapon
    wr = pygame.Rect(W - 20 - 240, H - 16 - 72, 240, 72)
    T.box(surf, wr, T.BG, T.LINE_HI, 2, 225)
    T.text(surf, T.display(19), T.fit(T.display(19), w.name, 150), (wr.x + 14, wr.y + 10), T.TEXT)
    mag_n = w.mag_size(p)
    reserve = "∞" if w.ammo is None else str(w.ammo)
    pips = pygame.Rect(wr.x + 14, wr.y + 40, wr.width - 28, 8)
    if not w.d.get("melee"):  # a blade has no magazine: no ammo count, no pips
        T.text(surf, T.body(14), f"{w.mag_left} / {mag_n} · {reserve}", (wr.right - 12, wr.y + 13), T.TEXT_2, "topright")
        n = max(1, min(mag_n, 24))
        gap = 3
        pw = (pips.width - gap * (n - 1)) / n
        filled = round(w.mag_left * n / max(1, mag_n))
        for i in range(n):
            pygame.draw.rect(surf, T.GOLD if i < filled else T.LINE_HI, (int(pips.x + i * (pw + gap)), pips.y,
                                                                            max(2, int(pw)), 8))
    if w.reload_t > 0:
        T.meter(surf, (wr.x + 14, wr.bottom - 14, pips.width, 6), 1 - w.reload_t / w.d["reload"], T.TEXT,
                T.LINE, 0)
        T.text(surf, T.display(13), "RELOADING", (wr.right - 12, wr.bottom - 18), T.ORANGE, "bottomright")
    for i, _ in enumerate(p.weapons):
        pygame.draw.rect(surf, T.GOLD if i == p.cur else T.LINE_HI, (wr.x + 14 + i * 14, wr.bottom - 12, 10, 4))
    # god upgrades owned, as coloured squares above the weapon
    gods = []
    for bid in getattr(p, "boons", {}):
        g = C.BOONS.get(bid, {}).get("god")
        if g and g not in gods:
            gods.append(g)
    for i, g in enumerate(gods[:8]):
        col = C.GODS[g]["color"]
        r = pygame.Rect(wr.right - 26 - i * 32, wr.y - 34, 26, 26)
        T.box(surf, r, tuple(c // 5 for c in col), col, 2)
        tok = T.portrait(run.assets, C.GODS[g]["sprite"], 22)
        surf.blit(tok, tok.get_rect(center=r.center))


def _boss_bar(surf, run, bosses):
    eng = _engine(run)
    marks, phase_txt = [], None
    if eng is not None and type(eng).__name__ == "CelestialEngine":
        marks = [0.85, 0.55, 0.30]
        phase_txt = {1: "phase 1", 2: "phase 1.2", 3: "phase 1.6", 4: "phase 2"}.get(getattr(eng, "phase", 1))
    elif eng is not None and getattr(eng, "phase", None):
        phase_txt = f"phase {eng.phase}"
    n = len(bosses)
    total_w = 640
    gap = 24
    bw = (total_w - gap * (n - 1)) // n
    x = W // 2 - total_w // 2
    for b in bosses:
        r = pygame.Rect(x, 44, bw, 16)
        name = T.caps(surf, b.name, (r.centerx, 14), T.TEXT, 17 if n == 1 else 14, 0.12, "midtop")
        if phase_txt and n == 1:
            T.text(surf, T.body(13), phase_txt, (name.right + 12, name.y + 3), T.PINK_SOFT)
        col = T.PINK if eng is not None and type(eng).__name__ == "CelestialEngine" else T.HP_RED
        weak = getattr(b, "weak_t", 0) > 0
        T.meter(surf, r, b.hp / max(1, b.max_hp), col, T.BG, T.GOLD if weak else T.LINE_HI, 3 if weak else 2)
        from .enemies import resistance, draw_res_shield
        if weak:  # its weak stage: a gold edge and a tag, hit it now
            T.text(surf, T.body(14, True), "WEAK", (r.x, r.y - 4), T.GOLD, "bottomleft")
        elif b.key != "boss:celestial":  # guarded: it takes only GUARD_MULT (60%) of what you deal
            draw_res_shield(surf, r.x - 12, r.centery, 6, T.TEXT_2)
        res = resistance(b, run)
        if res:
            rr = T.text(surf, T.body(13, True), f"RES {res}%", (r.right, r.y - 4), T.CYAN, "bottomright")
            draw_res_shield(surf, rr.x - 10, rr.centery - 1, 5, T.CYAN)
        for m in marks:
            mx = r.x + int(r.width * m)
            pygame.draw.line(surf, T.TEXT, (mx, r.y - 4), (mx, r.bottom + 3), 2)
        x += bw + gap


def _depth_panel(surf, run, in_final):
    lab = run.diff_label()
    dr = pygame.Rect(W - 20 - 232, 6, 232, BAND_H - 10)
    T.box(surf, dr, T.BG, T.GOLD, 2, 235)
    depth = "FINAL" if in_final else run.depth_text()
    T.text(surf, T.display(22), depth, (dr.x + 12, dr.y + 4), T.TEXT)
    T.text(surf, T.display(14), lab[1], (dr.right - 12, dr.y + 9), lab[2], "topright")
    name = "ALI SHALILEH" if in_final else run.floor_def["name"]
    sub = "" if in_final else f" · Keys {min(3, getattr(run, 'boss_keys', 0))}/3"
    T.text(surf, T.body(12), T.fit(T.body(12), name + sub + (f" · L{run.loop}" if run.loop else ""), dr.width - 24),
           (dr.x + 12, dr.y + 31), T.TEXT_2)
    nf, ns = len(C.FLOORS), 3  # each floor: its 3 Boss Keys
    cur = run.floor_idx * ns + min(2, getattr(run, "boss_keys", 0))
    seg = (dr.width - 24 - (nf - 1) * 4) / nf
    for fi in range(nf):
        fx = dr.x + 12 + fi * (seg + 4)
        for si in range(ns):
            idx = fi * ns + si
            col = T.GOLD if idx < cur else (T.PINK if idx == cur else T.LINE_HI)
            if idx == cur and int(pygame.time.get_ticks() / 400) % 2:
                col = T.PINK_SOFT
            sw = (seg - 2 * (ns - 1)) / ns
            pygame.draw.rect(surf, col, (int(fx + si * (sw + 2)), dr.bottom - 11, max(2, int(sw)), 5))


def draw_offscreen(surf, w):
    """Arrows at the edge of the view for what you can't see: enemies that are after you (red; elites in their
    colour; not the ones still patrolling their rooms), bosses (bigger, gold, pulsing) and teammates (their colour). Drawn over the HUD so a corner panel
    never hides one; nearer ones are drawn bigger."""
    off = getattr(w, "view_off", None)
    if off is None:
        return
    zf = getattr(w, "view_zoom", 1.0)  # the view is drawn zoomed: world -> screen goes through it
    off = (off[0], off[1])
    box = VIEW.inflate(-44, -44)   # where the arrows sit
    seen = VIEW.inflate(-8, -8)    # what counts as on screen
    t = pygame.time.get_ticks() / 1000
    marks = []
    for e in w.enemies:
        if e.dead or not getattr(e, "active", True):
            continue
        if getattr(e, "mode", "alert") != "alert":  # patrolling / walking home / asleep: no arrow, only what's after you
            continue
        if "Shadow Ginkel" in str(getattr(e, "sprite", "")):  # the Blackout's stalker: no arrow either
            continue
        sx, sy = (e.pos.x + off[0]) * zf, (e.pos.y + off[1] - getattr(e, "height", 60) * 0.35) * zf
        if seen.collidepoint(sx, sy):
            continue
        if e.boss:
            marks.append((sx, sy, T.GOLD, 15 + 3 * math.sin(t * 6), True))
        elif e.elite and e.elite in C.ELITES:
            marks.append((sx, sy, C.ELITES[e.elite]["color"], 13, False))
        else:
            marks.append((sx, sy, (255, 70, 90), 11, False))
    if w.multiplayer:
        me = w.player
        for p in w.visible_players():
            if p is me or p.dead:
                continue
            sx, sy = (p.pos.x + off[0]) * zf, (p.pos.y + off[1] - 30) * zf
            if not seen.collidepoint(sx, sy):
                marks.append((sx, sy, p.color, 12, False))
    cx, cy = box.center
    for sx, sy, col, size, boss in marks:
        dx, dy = sx - cx, sy - cy
        if abs(dx) < 1e-3 and abs(dy) < 1e-3:
            continue
        k = min(box.width / 2 / abs(dx) if dx else 1e9, box.height / 2 / abs(dy) if dy else 1e9)
        ex, ey = cx + dx * k, cy + dy * k
        dist = math.hypot(sx - ex, sy - ey)
        size *= 1.35 if dist < 260 else (1.0 if dist < 700 else 0.8)
        a = math.atan2(dy, dx)
        pts = [(ex + math.cos(a) * size, ey + math.sin(a) * size),
               (ex + math.cos(a + 2.45) * size, ey + math.sin(a + 2.45) * size),
               (ex - math.cos(a) * size * 0.3, ey - math.sin(a) * size * 0.3),
               (ex + math.cos(a - 2.45) * size, ey + math.sin(a - 2.45) * size)]
        # a white rim and a dark edge: readable on the cream marble, the void and busy bullet patterns alike
        pygame.draw.polygon(surf, (12, 8, 16), [(x + (x - ex) * 0.45, y + (y - ey) * 0.45) for x, y in pts])
        pygame.draw.polygon(surf, (255, 255, 255), [(x + (x - ex) * 0.22, y + (y - ey) * 0.22) for x, y in pts])
        pygame.draw.polygon(surf, col, pts)
        if boss:
            pygame.draw.circle(surf, col, (int(ex - math.cos(a) * size * 1.2), int(ey - math.sin(a) * size * 1.2)),
                               4)


def draw_hud(surf, run):
    a = run.assets
    p = run.player
    in_final = getattr(run.room, "kind", "") == "final"
    # top band
    pygame.draw.rect(surf, T.BG_DEEP, (0, 0, W, BAND_H))
    pygame.draw.line(surf, T.LINE, (0, BAND_H - 1), (W, BAND_H - 1))
    bosses = [e for e in run.enemies if e.boss and not e.dead and e.spawn_t <= 0
              and "Shadow Ginkel" not in str(getattr(e, "sprite", ""))]  # (the Blackout's stalker has no bar)
    pylon = next((it for it in getattr(run.room, "interactables", []) if getattr(it, "surv", 0)
                  and not getattr(it, "done", 0)), None)
    if pylon is not None:
        r = pygame.Rect(W // 2 - 320, 44, 640, 16)
        name = T.caps(surf, "THE PYLON", (r.centerx, 14), T.TEXT, 17, 0.12, "midtop")
        T.text(surf, T.body(13), "stand in the ring · survive", (name.right + 12, name.y + 3), T.PINK_SOFT)
        T.meter(surf, r, pylon.charge / pylon.need(), T.PINK, T.BG, T.LINE_HI, 2)
    elif bosses:
        _boss_bar(surf, run, bosses[:3])
    else:
        T.caps(surf, run.floor_def["name"] if not in_final else "THE BALL ROOM · FINAL", (W // 2, 28), T.MUTED, 15,
               0.2, "midtop")
    from .controls import hud
    T.key_badge(surf, (32, 30), hud("map"), T.GOLD, 20)
    T.text(surf, T.body(13), "map & upgrades", (48, 30), T.MUTED, "midleft")
    _depth_panel(surf, run, in_final)
    if not in_final:
        mm = pygame.Rect(W - 20 - 232, VIEW.top + 8, 232, 110)
        draw_minimap(surf, run, mm, small=True)
        T.key_badge(surf, (mm.right - 12, mm.bottom - 12), hud("map"), T.GOLD, 18)

    from .void_enemies import draw_operator
    draw_operator(surf, p)
    top = _hp_block(surf, run, p)
    _abilities(surf, run, p, top)
    _weapon_block(surf, run, p)

    # toasts
    ty = VIEW_INNER.top + 14
    f = T.display(20)
    for text, col, t in p.toasts:
        T.text(surf, f, text, (W // 2, ty), col, "midtop", int(255 * max(0.0, min(1, t / 0.4))))
        ty += 28
    if p.item_toast:
        name, desc, col, t = p.item_toast
        alpha = int(255 * max(0.0, min(1, t / 0.4, (3.0 - t) / 0.2 + 0.2)))
        fn, fd = T.display(22), T.body(15)
        wtxt = fn.size("+ " + name)[0] + 14 + fd.size(desc)[0]
        x, cy = W // 2 - wtxt // 2, VIEW_INNER.top + 93
        for dx, dy in ((2, 2), (1, 2), (2, 1)):  # no box: a dark drop shadow keeps it readable on any floor
            rr = T.text(surf, fn, "+ " + name, (x + dx, cy + dy), (0, 0, 0), "midleft", alpha)
            T.text(surf, fd, desc, (rr.right + 14, cy + dy), (0, 0, 0), "midleft", alpha)
        rr = T.text(surf, fn, "+ " + name, (x, cy), col, "midleft", alpha)
        T.text(surf, fd, desc, (rr.right + 14, cy), T.TEXT, "midleft", alpha)
    if run.banner_data:
        title, sub, t = run.banner_data
        k = max(0.0, min(1.0, t / 0.5, (2.6 - t) / 0.3))
        band = pygame.Surface((W, 120), pygame.SRCALPHA)
        band.fill((*T.BG_DEEP, int(200 * k)))
        surf.blit(band, (0, H // 2 - 80))
        T.text(surf, T.display(60), title, (W // 2, H // 2 - 32), (255, 240, 200), "center", int(255 * k))
        if sub:
            T.text(surf, T.body(22), sub, (W // 2, H // 2 + 18), (220, 200, 255), "center", int(255 * k))
    if p.screen_flash:
        col, t, t0 = p.screen_flash
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        s.fill((*col, int(90 * max(0, t) / max(0.01, t0))))
        surf.blit(s, (0, 0))
    if run.fade > 0:
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        s.fill((0, 0, 0, int(255 * min(1, run.fade / 0.25))))
        surf.blit(s, (0, 0))
    if p.downed:
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        s.fill((60, 0, 0, 110))
        surf.blit(s, (0, 0))
        T.text(surf, T.display(48), "YOU ARE DOWN", (W // 2, H // 2 - 120), T.RED, "center")
        T.text(surf, T.body(20), "A teammate can revive you by standing next to you", (W // 2, H // 2 - 80),
               T.TEXT, "center")
    if not p.downed and p.hp < p.max_hp * 0.3:
        k = 0.5 + 0.5 * math.sin(run.time * 6)
        pygame.draw.rect(surf, (200, 20, 30), (0, 0, W, H), int(6 + 6 * k))


# ------------------------------------------------------------------ minimap / map screen
ROOM_COL = {"start": T.MUTED, "combat": T.LINE_HI, "boss": T.PINK, "treasure": T.GOLD, "shop": T.GREEN,
            "shrine": T.VIOLET, "challenge": T.ORANGE, "sacrifice": T.RED, "fountain": (120, 200, 255),
            "armory": (150, 180, 220)}
ROOM_LABEL = {"start": "START", "combat": "FIGHT", "boss": "BOSS", "treasure": "CHEST", "shop": "SHOP",
              "shrine": "SHRINE", "challenge": "CHALLENGE", "sacrifice": "ALTAR", "fountain": "FOUNTAIN",
              "armory": "ARMORY"}


def _known(run):
    known = set()
    if run.player.items.get("qmap"):  # Pathfinder's Map: the holder's own minimap shows the whole floor (every machine alike)
        return set(run.rooms)
    for c, r in run.rooms.items():
        if r.visited:
            known.add(c)
            known.update(r.doors.values())
    return known


# ------------------------------------------------------------------ the floor map (one tile = one pixel)
_TILE_COL = {1: (70, 62, 92, 255), 2: (150, 132, 172, 255), 3: (14, 10, 20, 255), 4: (230, 70, 80, 255),
             5: (255, 205, 90, 255), 6: (60, 110, 190, 255), 7: (130, 96, 60, 255), 8: (96, 70, 44, 255),
             9: (150, 132, 172, 255)}  # water, bridge, crate; a cracked wall looks like any wall
_FURN_COL = (56, 48, 72, 255)
SPECIAL_MARK = {"shop": ("$", T.GREEN), "treasure": ("T", T.GOLD), "shrine": ("?", T.VIOLET),
                "challenge": ("!", T.ORANGE), "sacrifice": ("A", T.RED), "fountain": ("F", (120, 200, 255)),
                "armory": ("W", (150, 180, 220)), "start": ("S", T.MUTED), "secret": ("?", T.GOLD)}


def _map_image(run):
    """The team's map, one pixel a tile: what has been seen (everything, with the Pathfinder's Map). Kept up to
    date from the tiles the map's look() queues."""
    lv = run.level
    full = bool(run.player is not None and run.player.items.get("qmap"))
    c = run.__dict__.get("_mapimg")
    if c is None or c[0] is not lv or c[2] != full:
        img = pygame.Surface((lv.w, lv.h), pygame.SRCALPHA)
        img.fill((0, 0, 0, 0))
        c = run._mapimg = [lv, img, full]
        todo = range(lv.w * lv.h) if full else [i for i, v in enumerate(lv.seen) if v]
        lv.fresh.clear()
    else:
        todo = lv.fresh
    img, w, grid, zid = c[1], lv.w, lv.grid, lv.zid
    for i in todo:
        k = grid[i]
        if k:
            img.set_at((i % w, i // w), _FURN_COL if k == 2 and zid[i] >= 0 else _TILE_COL[k])
    if todo is lv.fresh:
        lv.fresh.clear()
    for z in lv.zones:  # gates open and shut
        for (tx, ty) in z.gates:
            if full or lv.seen[ty * w + tx]:
                img.set_at((tx, ty), _TILE_COL.get(lv.get(tx, ty), _TILE_COL[1]))
    return img


def draw_level_map(surf, run, area, center=None, span=None, labels=True):
    """The floor map in `area`: the whole map (center None), or a window of span tiles round center. Seen tiles,
    rooms with enemies left tinted red, specials / bosses / the exit marked, players as dots."""
    from .tilemap import TILE
    lv = run.level
    img = _map_image(run)
    if center is None:  # what has been explored (and where everyone is), with a margin
        full = run.player is not None and run.player.items.get("qmap")
        rs = [z.rect for z in lv.zones if z.seen or full] +             [pygame.Rect(int(p.pos.x), int(p.pos.y), 1, 1) for p in run.players if not getattr(p, "dead", False)]
        box = rs[0].unionall(rs[1:]) if rs else lv.rect
        win = pygame.Rect(box.x // TILE, box.y // TILE, box.w // TILE + 1, box.h // TILE + 1).inflate(16, 12)
        aspect = area.width / max(1, area.height)
        if win.width < 70:
            win.inflate_ip(70 - win.width, 0)
        if win.width / max(1, win.height) < aspect:
            win.inflate_ip(int(win.height * aspect) - win.width, 0)
        else:
            win.inflate_ip(0, int(win.width / aspect) - win.height)
    else:
        sw, sh = span
        win = pygame.Rect(int(center.x // TILE - sw / 2), int(center.y // TILE - sh / 2), int(sw), int(sh))
    k = min(area.width / max(1, win.width), area.height / max(1, win.height))
    dw, dh = int(win.width * k), int(win.height * k)
    dest = pygame.Rect(0, 0, dw, dh)
    dest.center = area.center
    src = win.clip(pygame.Rect(0, 0, lv.w, lv.h))
    if src.width > 0 and src.height > 0:
        part = pygame.transform.scale(img.subsurface(src), (max(1, int(src.width * k)), max(1, int(src.height * k))))
        surf.blit(part, (dest.x + (src.x - win.x) * k, dest.y + (src.y - win.y) * k))

    def to(px, py):  # world px -> screen
        return dest.x + (px / TILE - win.x) * k, dest.y + (py / TILE - win.y) * k
    clip = surf.get_clip()
    surf.set_clip(dest.clip(area))
    full = img is not None and run.player is not None and run.player.items.get("qmap")
    board_zones = {id(lv.zone_at(i.pos)) for i in run.room.interactables if type(i).__name__ == "QuestBoard"}
    f = T.display(max(9, min(15, int(k * 7))))
    for z in lv.zones:
        if not (z.seen or full) or z.kind == "hall":
            continue
        x0, y0 = to(z.rect.left, z.rect.top)
        x1, y1 = to(z.rect.right, z.rect.bottom)
        zr = pygame.Rect(int(x0), int(y0), max(2, int(x1 - x0)), max(2, int(y1 - y0)))
        if z.kind == "combat" and not z.cleared and z.visited:
            tint = pygame.Surface(zr.size, pygame.SRCALPHA)
            tint.fill((200, 60, 80, 70))
            surf.blit(tint, zr.topleft)
        mark = None
        if z.kind in ("boss", "pylon"):
            mark = ("✓" if z.beaten else "!", T.GOLD if z.beaten else T.PINK)
        elif z.kind == "exit":
            mark = (f"{min(3, getattr(run, 'boss_keys', 0))}/3", T.GOLD)
        elif z.kind in SPECIAL_MARK:
            mark = SPECIAL_MARK[z.kind]
        if mark and labels:
            rad = max(6, int(k * 5))
            pygame.draw.circle(surf, (15, 12, 22), zr.center, rad + 2)
            pygame.draw.circle(surf, mark[1], zr.center, rad)
            T.text(surf, f, mark[0], zr.center, (20, 16, 26), "center")
        if id(z) in board_zones:
            draw_quest_badge(surf, pygame.Rect(zr.right - 14, zr.top + 2, 12, 12))
    fn = T.display(11)
    for p in sorted(run.players, key=lambda q: q is run.player):  # you on top
        if getattr(p, "dead", False):
            continue
        x, y = to(p.pos.x, p.pos.y)
        me = p is run.player
        col = getattr(p, "color", T.TEXT)
        if not dest.inflate(-8, -8).collidepoint(x, y) and not me:  # off the shown part: pinned to its edge
            x = max(dest.left + 8, min(dest.right - 8, x))
            y = max(dest.top + 8, min(dest.bottom - 8, y))
        rad = 7 if me else 6
        pygame.draw.circle(surf, (15, 12, 22), (int(x), int(y)), rad + 2)
        pygame.draw.circle(surf, col, (int(x), int(y)), rad)
        if me:
            pygame.draw.circle(surf, (255, 255, 255), (int(x), int(y)), rad, 2)
        elif getattr(p, "name", ""):
            T.text(surf, fn, p.name[0].upper(), (int(x), int(y)), (15, 12, 22), "center")
            if labels and k >= 1.2:
                T.text(surf, T.body(11), p.name, (int(x), int(y) - rad - 2), col, "midbottom")
    surf.set_clip(clip)
    return dest


def draw_minimap(surf, run, rect, small=True):
    if getattr(run, "level", None) is not None and type(run.room).__name__ == "Level":
        s = pygame.Surface(rect.size, pygame.SRCALPHA)
        s.fill((*T.BG, 215))
        surf.blit(s, rect.topleft)
        me = run.player
        span = (64, 40) if small else (110, 100)
        draw_level_map(surf, run, rect.inflate(-6, -6), me.pos if me is not None else None, span, labels=True)
        pygame.draw.rect(surf, T.LINE_HI, rect, 2)
        return
    rooms = run.rooms
    known = _known(run)
    if not known:
        return
    s = pygame.Surface(rect.size, pygame.SRCALPHA)
    s.fill((*T.BG, 215))
    xs = [c[0] for c in rooms]
    ys = [c[1] for c in rooms]
    cw = min(rect.width / (max(xs) - min(xs) + 1.5), rect.height / (max(ys) - min(ys) + 1.5), 44 if not small else 24)
    ch = cw * 0.7
    ox = rect.width / 2 - (min(xs) + max(xs)) / 2 * cw
    oy = rect.height / 2 - (min(ys) + max(ys)) / 2 * ch
    for c in known:
        r = rooms[c]
        rr = pygame.Rect(0, 0, cw - 4, ch - 4)
        rr.center = (ox + c[0] * cw, oy + c[1] * ch)
        if r.visited:
            col = (78, 66, 96) if r.kind in ("combat", "start") else ROOM_COL[r.kind]
            if not r.cleared:
                col = (200, 90, 110)
            pygame.draw.rect(s, col, rr)
        else:
            col = (70, 62, 88) if r.kind in ("combat", "start") else ROOM_COL[r.kind]
            pygame.draw.rect(s, col, rr, 1)
        if r is run.room:
            pygame.draw.rect(s, T.GOLD, rr.inflate(4, 4), 2)
        if getattr(r, "quest_board", False):
            draw_quest_badge(s, rr)
    surf.blit(s, rect.topleft)
    pygame.draw.rect(surf, T.LINE_HI, rect, 2)


def draw_map_screen(surf, run, mouse=(0, 0), scroll=0):
    """The M screen: every upgrade on the left (scrollable), the floor map in the middle.
    Returns {'close': rect, 'list': rect, 'max_scroll': px}."""
    a = run.assets
    p = run.player
    T.dim(surf, T.BG_DEEP, 238)
    # ---- left: upgrades (scrolls with the mouse wheel)
    lp = pygame.Rect(32, 28, 360, H - 56)
    T.box(surf, lp, T.SURF, T.LINE, 2)
    T.text(surf, T.display(20), "UPGRADES", (lp.x + 18, lp.y + 14), T.TEXT)
    pygame.draw.line(surf, T.LINE, (lp.x, lp.y + 50), (lp.right - 1, lp.y + 50))
    view = pygame.Rect(lp.x + 2, lp.y + 52, lp.width - 4, lp.height - 54)
    L = pygame.Surface((view.width, 4000), pygame.SRCALPHA)
    fn, fd = T.body(15, True), T.body(13)
    x0 = 16

    def row(y, icon_draw, name, desc, border=T.LINE_HI, tag=None, tag_col=T.MUTED):
        ic = pygame.Rect(x0, y, 34, 34)
        T.box(L, ic, T.BG, border, 2)
        icon_draw(ic)
        nr = T.text(L, fn, T.fit(fn, name, 200), (ic.right + 12, y - 1), T.TEXT)
        if tag:
            T.text(L, T.body(12), T.fit(T.body(12), tag, view.width - 12 - nr.right - 6), (nr.right + 6, y + 2),
                   tag_col)
        width = view.width - 14 - (ic.right + 12)
        lines = T.wrap(fd, desc, width)
        if len(lines) > 3:  # three lines at most; say so when there was more
            lines = lines[:2] + [T.fit(fd, lines[2] + " " + lines[3], width)]
        for j, ln in enumerate(lines):
            T.text(L, fd, ln, (ic.right + 12, y + 19 + j * 17), T.TEXT_2)
        return y + max(40, 22 + 17 * len(lines)) + 6

    def section(y, title):
        T.caps(L, title, (x0, y), T.MUTED, 12, 0.14)
        return y + 22

    y = section(12, "STATS")
    sl = [("Max HP", f"{int(p.max_hp)}")] + stat_lines(p)
    colw = (view.width - 2 * x0 - 12) // 2
    for i, (k, v) in enumerate(sl):
        cx = x0 + (i % 2) * (colw + 12)
        cy = y + (i // 2) * 21
        T.text(L, T.body(13), k, (cx, cy), T.MUTED)
        T.text(L, T.body(13, True), v, (cx + colw, cy), T.GOLD if "(max)" in v else T.TEXT, "topright")
    y += ((len(sl) + 1) // 2) * 21 + 14
    y = section(y, "ABILITIES")
    sp = C.SPECIALS[p.special]
    from .controls import hud
    y = row(y, lambda r: T.text(L, T.display(13), hud("special"), r.center, T.ORANGE, "center"), sp["name"],
            f"Special · {p.special_cd_for(p.special):.3g} s cooldown", T.ORANGE)
    if p.active:
        ad = C.ACTIVES[p.active]
        y = row(y, lambda r: draw_item_icon(L, a, p.active, r.center, 28), ad["name"],
                f"{ad['desc']} · {ad['cd']:g} s", T.GOLD)
    boons = list(getattr(p, "boons", {}).items())
    if boons:
        y = section(y + 6, f"GOD UPGRADES · {len(boons)}")
        for bid, (val, lvl, ri) in boons:
            d = C.BOONS[bid]
            g = C.GODS[d["god"]]

            def ic(r, g=g):
                tok = T.portrait(a, g["sprite"], 30)
                L.blit(tok, tok.get_rect(center=r.center))
            y = row(y, ic, d["name"], d["desc"].format(v=f"{val:g}"), g["color"], f"{g['name']} · Lv{lvl}",
                    g["color"])
    items = list(p.item_order)
    if items:
        y = section(y + 6, f"ITEMS · {sum(p.items.values())}")
        for iid in items:
            d = C.ITEMS[iid]
            n = p.items.get(iid, 0)

            def ic(r, iid=iid, n=n):
                draw_item_icon(L, a, iid, r.center, 28)
                if n > 1:
                    T.text(L, T.body(11, True), f"×{n}", (r.right - 2, r.bottom - 1), T.TEXT, "bottomright")
            y = row(y, ic, d["name"], d["desc"], RARITY_COL.get(d["rarity"], T.LINE_HI))
    syns = C.synergies_for(getattr(p, "items", {}))
    if syns:  # pairs of items that work together
        y = section(y + 6, f"SYNERGIES · {len(syns)}")
        for sd in syns:
            def sic(r, sd=sd):
                draw_item_icon(L, a, sd["items"][0], (r.centerx - 6, r.centery - 5), 20)
                draw_item_icon(L, a, sd["items"][1], (r.centerx + 6, r.centery + 5), 20)
            names = " + ".join(C.ITEMS[i]["name"] for i in sd["items"])
            y = row(y, sic, sd["name"], f"{sd['desc']} ({names})", T.GOLD)
    if not boons and not items:
        T.text(L, T.body(14), "Nothing yet — clear rooms, open chests,", (x0, y + 8), T.MUTED)
        T.text(L, T.body(14), "visit shops and shrines.", (x0, y + 28), T.MUTED)
        y += 50
    content_h = y + 8
    max_scroll = max(0, content_h - view.height)
    scroll = max(0, min(max_scroll, scroll))
    surf.blit(L, view.topleft, pygame.Rect(0, scroll, view.width, view.height))
    if max_scroll:
        track = pygame.Rect(lp.right - 7, view.y + 6, 3, view.height - 12)
        pygame.draw.rect(surf, T.LINE, track)
        th = max(30, int(track.height * view.height / content_h))
        ty = track.y + int((track.height - th) * scroll / max_scroll)
        pygame.draw.rect(surf, T.GOLD, (track.x, ty, 3, th))
        if scroll < max_scroll:
            T.text(surf, T.body(12, True), "scroll for more ↓", (lp.right - 16, lp.bottom - 8), T.MUTED,
                   "bottomright")

    # ---- right: map
    mx = lp.right + 28
    head_y = 34
    T.text(surf, T.display(32), "MAP", (mx, head_y - 4), T.TEXT)
    in_final = getattr(run.room, "kind", "") == "final"
    sub = "The Ball Room · the final encounter" if in_final else \
        f"{run.floor_def['name']} · {run.depth_text()} · Boss Keys {min(3, getattr(run, 'boss_keys', 0))}/3"
    T.text(surf, T.body(15), sub, (mx + 86, head_y + 8), T.TEXT_2)
    close = pygame.Rect(W - 32 - 130, head_y - 6, 130, 44)
    hover = close.collidepoint(mouse)
    T.box(surf, close, T.SURF_HI if hover else T.SURF, T.GOLD if hover else T.LINE_HI, 2)
    T.text(surf, T.display(15), "CLOSE", (close.x + 18, close.centery), T.TEXT, "midleft")
    T.key_badge(surf, (close.right - 24, close.centery), "M", T.GOLD, 22)
    area = pygame.Rect(mx, head_y + 52, W - 32 - mx - 300 - 16, H - 28 - 40 - (head_y + 52))
    draw_quest_panel(surf, pygame.Rect(area.right + 16, area.y, 300, area.height), getattr(run, "quest_view", None))
    T.grid_bg(surf, area, T.BG, (23, 18, 31), 40)
    pygame.draw.rect(surf, T.LINE, area, 2)
    rooms = run.rooms
    known = _known(run) if rooms else set()
    if getattr(run, "level", None) is not None and not in_final and type(run.room).__name__ == "Level":
        draw_level_map(surf, run, area.inflate(-20, -20))
        keys = min(3, getattr(run, "boss_keys", 0))
        T.text(surf, T.display(18), f"BOSS KEYS {keys}/3", (area.x + 14, area.y + 10), T.GOLD)
    elif known and not in_final:
        xs = [c[0] for c in known]
        ys = [c[1] for c in known]
        cols, rows_ = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
        cw = min(128, (area.width - 60) / cols)
        rh = min(104, (area.height - 60) / rows_)
        bw, bh = cw * 0.8, rh * 0.62
        ox = area.centerx - (min(xs) + max(xs)) / 2 * cw
        oy = area.centery - (min(ys) + max(ys)) / 2 * rh

        def ctr(c):
            return ox + c[0] * cw, oy + c[1] * rh
        drawn = set()
        for c in known:
            for d in rooms[c].doors.values():
                if d in known and (d, c) not in drawn:
                    drawn.add((c, d))
                    x1, y1 = ctr(c)
                    x2, y2 = ctr(d)
                    pygame.draw.line(surf, T.LINE_HI, (x1, y1), (x2, y2), 4)
        lf = T.display(max(10, min(14, int(bh * 0.26))))
        for c in known:
            r = rooms[c]
            rr = pygame.Rect(0, 0, bw, bh)
            rr.center = ctr(c)
            here = r is run.room
            if r.kind == "boss":
                fill, border, fg = (42, 15, 36), T.PINK, T.PINK_SOFT
            elif here:
                fill, border, fg = T.GOLD_DIM, T.GOLD, T.GOLD
            elif r.visited:
                fill, border, fg = (T.SURF_HI if r.cleared else (60, 24, 34)), T.LINE_HI, T.TEXT_2
            else:
                fill, border, fg = T.BG, None, T.MUTED
            pygame.draw.rect(surf, fill, rr)
            if border:
                pygame.draw.rect(surf, border, rr, 3 if here else 2)
            else:
                T.dashed_rect(surf, rr, (90, 78, 108), 7, 5, 2)
            if here and r.kind == "boss":
                pygame.draw.rect(surf, T.GOLD, rr.inflate(8, 8), 2)
            label = ROOM_LABEL.get(r.kind, "?") if (r.visited or r.kind != "combat") else "?"
            T.text(surf, lf, label, (rr.centerx, rr.centery - (6 if here else 0)), fg, "center")
            if here:
                pygame.draw.circle(surf, T.GOLD, (rr.centerx, rr.centery + 12), 5)
            if r.visited and not r.cleared and not here:
                pygame.draw.circle(surf, T.RED, (rr.right - 8, rr.y + 8), 4)
            if getattr(r, "quest_board", False):
                draw_quest_badge(surf, rr)
    elif in_final:
        T.text(surf, T.display(22), "NO WAY OUT BUT THROUGH", area.center, T.PINK_SOFT, "center")
    # legend
    lx, ly = mx, area.bottom + 14
    f = T.body(13)
    for kind, label in (("here", "You are here"), ("cleared", "Cleared"), ("unknown", "Unexplored"),
                        ("boss", "Boss"), ("hot", "Enemies left"), ("quest", "Quest board")):
        sw = pygame.Rect(lx, ly + 3, 18, 13)
        if kind == "quest":
            draw_quest_badge(surf, pygame.Rect(sw.x + 4, sw.y + 3, 13, 13))
        elif kind == "here":
            T.box(surf, sw, T.GOLD_DIM, T.GOLD, 2)
        elif kind == "cleared":
            T.box(surf, sw, T.SURF_HI, T.LINE_HI, 2)
        elif kind == "unknown":
            T.dashed_rect(surf, sw, (90, 78, 108), 4, 3, 2)
        elif kind == "boss":
            T.box(surf, sw, (42, 15, 36), T.PINK, 2)
        else:
            pygame.draw.circle(surf, T.RED, sw.center, 4)
        rr = T.text(surf, f, label, (sw.right + 8, ly), T.TEXT_2)
        lx = rr.right + 22
    return {"close": close, "list": lp, "max_scroll": max_scroll}


def draw_big_map(surf, run, mouse=(0, 0)):
    return draw_map_screen(surf, run, mouse)


# ------------------------------------------------------------------ upgrade choice
def draw_blessing_card(surf, run, r, bid, ri, on, idx):
    """One god blessing card in rect r: the god, slot, portrait, name, text, what it replaces, rarity. Used by the
    blessing picker and by a level-up's blessing card."""
    a = run.assets
    p = run.player
    d = C.BOONS[bid]
    g = C.GODS[d["god"]]
    rname, _, rcol = BOON_RARITY[ri]
    T.box(surf, r, T.SURF, T.GOLD if on else T.LINE, 3)
    head = pygame.Rect(r.x + 3, r.y + 3, r.width - 6, 48)
    pygame.draw.rect(surf, tuple(c // 5 for c in g["color"]), head)
    T.text(surf, T.display(17), g["name"].upper(), (head.x + 16, head.centery), g["color"], "midleft")
    T.caps(surf, d["slot"], (head.right - 16, head.centery), T.TEXT, 12, 0.12, "midright")
    ic = pygame.Rect(r.x + 18, head.bottom + 22, 84, 84)
    T.box(surf, ic, tuple(c // 5 for c in g["color"]), g["color"], 2)
    tok = T.portrait(a, g["sprite"], 80)
    surf.blit(tok, tok.get_rect(center=ic.center))
    T.text(surf, T.display(26), T.fit(T.display(26), d["name"], r.width - 36), (r.x + 18, ic.bottom + 16), T.TEXT)
    owned = p.boons.get(bid)
    val = boon_value(bid, ri, owned[1] if owned else 0)
    val_txt = d["desc"].format(v=f"{owned[0]:g} → {owned[0] + val:g}" if owned else f"{val:g}")
    fy = ic.bottom + 56
    for j, ln in enumerate(T.wrap(T.body(16), val_txt, r.width - 36)[:4]):
        T.text(surf, T.body(16), ln, (r.x + 18, fy + j * 21), T.TEXT_2)
    # what the slot means, beside the portrait
    hint = {"attack": "Attack upgrade: changes every shot. You hold one at a time.",
            "dash": "Dash upgrade: happens every time you dash. You hold one at a time.",
            "special": "Special upgrade: changes your special ability. You hold one at a time.",
            "passive": "Passive: always on. You can hold as many as you like."}.get(d["slot"])
    if hint:
        hx = ic.right + 14
        for j, ln in enumerate(T.wrap(T.body(13), hint, r.right - hx - 14)[:4]):
            T.text(surf, T.body(13), ln, (hx, ic.y + 4 + j * 18), T.MUTED)
    note = None
    if owned:
        note = f"Level up → Lv {owned[1] + 1}"
    elif d["slot"] != "passive" and p.slots.get(d["slot"]):
        note = f"Replaces {C.BOONS[p.slots[d['slot']]]['name']}"
    if note:
        T.text(surf, T.body(14, True), note, (r.x + 18, r.bottom - 76), T.ORANGE)
    pygame.draw.line(surf, T.LINE, (r.x + 3, r.bottom - 44), (r.right - 4, r.bottom - 44))
    T.text(surf, T.body(14, True), rname, (r.x + 18, r.bottom - 22), rcol, "midleft")
    T.text(surf, T.body(14), f"Press {idx + 1}", (r.right - 18, r.bottom - 22), T.MUTED, "midright")


def draw_boon_choice(surf, run, mouse, sel=None):
    """Three upgrade cards. Returns {'cards': [rect, ...], 'accept': rect, 'picked': index}."""
    a = run.assets
    p = run.player
    bc = p.boon_choice
    if bc.get("kind") in ("level", "quest_reward"):
        return draw_level_choice(surf, run, mouse, sel)
    if bc.get("kind") == "quests":
        return draw_quest_board_choice(surf, run, mouse, sel)
    g = C.GODS[bc["god"]]
    T.dim(surf, T.BG_DEEP, 236)
    T.text(surf, T.display(46), "CHOOSE AN UPGRADE", (W // 2, 54), T.GOLD, "midtop")
    T.text(surf, T.body(16), f"{g['name']} — {g['title']}", (W // 2, 112), g["color"], "midtop")
    offers = bc["offers"]
    n = len(offers)
    cw, gap = 360, 24
    x0 = W // 2 - (n * cw + (n - 1) * gap) // 2
    hover_i = None
    cards = []
    for i in range(n):
        r = pygame.Rect(x0 + i * (cw + gap), 160, cw, 380)
        if r.collidepoint(mouse):
            hover_i = i
        cards.append(r)
    active = sel if sel is not None and sel < n else hover_i
    for i, (bid, ri) in enumerate(offers):
        draw_blessing_card(surf, run, cards[i].move(0, -8 if i == active else 0), bid, ri, i == active, i)
    # footer: owned upgrades + accept
    fy = 580
    T.text(surf, T.body(14), "Your upgrades", (x0, fy + 26), T.MUTED, "midleft")
    x = x0 + 112
    for bid in list(p.boons)[:16]:
        col = C.GODS[C.BOONS[bid]["god"]]["color"]
        T.box(surf, (x, fy + 13, 26, 26), tuple(c // 5 for c in col), col, 2)
        x += 32
    accept = pygame.Rect(x0 + n * cw + (n - 1) * gap - 300, fy, 300, 52)
    can = active is not None
    hover = accept.collidepoint(mouse)
    T.box(surf, accept, (tuple(min(255, c + 18) for c in T.GOLD) if hover else T.GOLD) if can else T.SURF,
          T.GOLD if can else T.LINE_HI, 2)
    label = f"ACCEPT {C.BOONS[offers[active][0]]['name'].upper()}" if can else "PICK AN UPGRADE"
    f = T.display(18)
    T.text(surf, f, T.fit(f, label, accept.width - 20), accept.center, T.BG if can else T.MUTED, "center")
    return {"cards": cards, "accept": accept, "active": active}


QUEST_RED = (255, 110, 110)


def quest_def(qid, kind):
    from .quests import MAIN, GREATER
    return (GREATER if kind == "greater" else MAIN).get(qid)


def quest_reward_line(kind):
    return "Reward: twice the coins + a quarter of a level of XP + a quest upgrade (1 of 2)" if kind == "greater" \
        else "Reward: coins + a quarter of a level of XP"


def quest_slot_full(view, kind):
    """True when every slot of this kind holds a running quest (2 main, 1 Greater). Works on a client too."""
    live = [e for e in (view or {}).get("a", []) if e[1] == kind and e[4] == "active"]
    return len(live) >= (1 if kind == "greater" else 2)


def draw_quest_badge(surf, rr):
    """A small Q on a room that has the quest board."""
    b = pygame.Rect(0, 0, 13, 13)
    b.topleft = (int(rr.x) - 3, int(rr.y) - 3)
    pygame.draw.rect(surf, T.GOLD, b, border_radius=2)
    T.text(surf, T.body(11, True), "Q", b.center, T.BG, "center")


def draw_quest_board_choice(surf, run, mouse, sel=None):
    """The quest board: up to 4 cards (3 main, 1 Greater). Esc / LEAVE closes. Returns {'cards', 'accept', 'active',
    'leave'} like the other pickers."""
    p = run.player
    bc = p.boon_choice
    view = getattr(run, "quest_view", None)
    T.dim(surf, T.BG_DEEP, 236)
    T.text(surf, T.display(46), "QUEST BOARD", (W // 2, 36), T.GOLD, "midtop")
    T.text(surf, T.body(16), "Pick quests for the whole team", (W // 2, 94), T.TEXT_2, "midtop")
    offers = bc["offers"]
    targets = bc.get("n") or {}
    n = len(offers)
    gap = 20
    cw = min(360, (W - 80 - gap * 3) // 4)
    x0 = W // 2 - (n * cw + (n - 1) * gap) // 2
    top, ch = 130, 450
    cards = [pygame.Rect(x0 + i * (cw + gap), top, cw, ch) for i in range(n)]
    hover_i = next((i for i, r in enumerate(cards) if r.collidepoint(mouse)), None)
    active = sel if sel is not None and sel < n else hover_i
    pad = 16
    for i, (qid, kind) in enumerate(offers):
        d = quest_def(qid, kind)
        if d is None:
            continue
        great = kind == "greater"
        col = T.ORANGE if great else T.GOLD
        full = quest_slot_full(view, kind)
        r = cards[i].move(0, -8 if i == active else 0)
        T.box(surf, r, T.SURF, T.GOLD if i == active else (T.ORANGE if great else T.LINE), 3)
        head = pygame.Rect(r.x + 3, r.y + 3, r.width - 6, 38)
        pygame.draw.rect(surf, tuple(c // 5 for c in col), head)
        T.caps(surf, "GREATER QUEST" if great else "MAIN QUEST", (head.x + pad, head.centery), col, 13, 0.12,
               "midleft")
        y = head.bottom + 14
        T.text(surf, T.display(22), T.fit(T.display(22), d["name"], r.width - 2 * pad), (r.x + pad, y), T.TEXT)
        y += 38
        T.caps(surf, "OBJECTIVE", (r.x + pad, y), T.MUTED, 11, 0.12)
        y += 17
        for ln in T.wrap_n(T.body(15), d["desc"].format(targets.get(qid, d["target"])), r.width - 2 * pad, 3):
            T.text(surf, T.body(15), ln, (r.x + pad, y), T.TEXT)
            y += 19
        if d["fail"]:
            y += 8
            T.caps(surf, "FAILS", (r.x + pad, y), T.MUTED, 11, 0.12)
            y += 17
            for ln in T.wrap_n(T.body(13), d["fail"], r.width - 2 * pad, 2):
                T.text(surf, T.body(13), ln, (r.x + pad, y), T.TEXT_2)
                y += 17
        if d.get("handicap"):
            y += 8
            T.caps(surf, "HANDICAP", (r.x + pad, y), QUEST_RED, 11, 0.12)
            y += 17
            for ln in T.wrap_n(T.body(14, True), d["handicap"], r.width - 2 * pad, 2):
                T.text(surf, T.body(14, True), ln, (r.x + pad, y), QUEST_RED)
                y += 18
        rl = T.wrap_n(T.body(13), quest_reward_line(kind), r.width - 2 * pad, 3)
        ry = r.bottom - 52 - 17 * len(rl)
        for j, ln in enumerate(rl):
            T.text(surf, T.body(13), ln, (r.x + pad, ry + j * 17), T.GOLD)
        pygame.draw.line(surf, T.LINE, (r.x + 3, r.bottom - 38), (r.right - 4, r.bottom - 38))
        T.text(surf, T.body(14), f"Press {i + 1}", (r.right - pad, r.bottom - 19), T.MUTED, "midright")
        if full:
            shade = pygame.Surface(r.size, pygame.SRCALPHA)
            shade.fill((*T.BG_DEEP, 170))
            surf.blit(shade, r.topleft)
            msg = "A Greater quest is already active" if great else "2 main quests already active"
            lines = T.wrap_n(T.body(15, True), msg, r.width - 2 * pad - 20, 3)
            bh = 24 + 20 * len(lines)
            br = pygame.Rect(r.x + pad, r.centery - bh // 2, r.width - 2 * pad, bh)
            T.box(surf, br, T.BG, T.ORANGE, 2)
            for j, ln in enumerate(lines):
                T.text(surf, T.body(15, True), ln, (br.centerx, br.y + 12 + j * 20), T.ORANGE, "midtop")
    by = top + ch + 24
    leave = pygame.Rect(x0, by, 220, 52)
    hover = leave.collidepoint(mouse)
    T.box(surf, leave, T.SURF_HI if hover else T.SURF, T.GOLD if hover else T.LINE_HI, 2)
    T.text(surf, T.display(18), "LEAVE · Esc", leave.center, T.TEXT, "center")
    accept = pygame.Rect(x0 + n * cw + (n - 1) * gap - 300, by, 300, 52)
    sel_offer = offers[active] if active is not None and active < n else None
    can = sel_offer is not None and not quest_slot_full(view, sel_offer[1])
    T.box(surf, accept, (tuple(min(255, c + 18) for c in T.GOLD) if accept.collidepoint(mouse) else T.GOLD)
          if can else T.SURF, T.GOLD if can else T.LINE_HI, 2)
    label = "TAKE THIS QUEST" if can else ("SLOT FULL" if sel_offer is not None else "PICK A QUEST")
    T.text(surf, T.display(18), label, accept.center, T.BG if can else T.MUTED, "center")
    return {"cards": cards, "accept": accept, "active": active, "leave": leave}


def draw_quest_panel(surf, rect, view):
    """The QUESTS panel (M screen): each quest with its progress and what it pays. `view` is quest_view
    ({"a": [[id, kind, progress, target, state, why], ...]}) or None."""
    T.box(surf, rect, T.SURF, T.LINE, 2)
    T.text(surf, T.display(20), "QUESTS", (rect.x + 18, rect.y + 14), T.TEXT)
    pygame.draw.line(surf, T.LINE, (rect.x, rect.y + 50), (rect.right - 1, rect.y + 50))
    x, w = rect.x + 16, rect.width - 32
    entries = [e for e in (view or {}).get("a", []) if quest_def(e[0], e[1])]
    if not entries:
        for j, ln in enumerate(T.wrap(T.body(14), "No quests · find the quest giver after a floor's last boss", w)):
            T.text(surf, T.body(14), ln, (x, rect.y + 66 + j * 20), T.MUTED)
        return
    y = rect.y + 62
    for k, (qid, kind, prog, n, state, why) in enumerate(entries):
        d = quest_def(qid, kind)
        great = kind == "greater"
        counts = d["track"] in ("elites", "kills", "chests") or qid == "ironbosses"
        total = n
        bar = state == "active" and counts and bool(total)
        obj = T.wrap_n(T.body(13), d["desc"].format(n if n else d["target"]), w, 2)
        tail, tcol = [], T.MUTED
        if state == "failed":
            tail, tcol = T.wrap_n(T.body(13, True), f"FAILED · {why}", w, 2), QUEST_RED
        elif state == "done":
            tail, tcol = ["DONE · claim at the board"], T.GREEN
        elif not bar:
            tail = T.wrap_n(T.body(12), d["fail"] or "in progress", w, 2)
        hand = T.wrap_n(T.body(13, True), d["handicap"], w, 2) if great and state == "active" else []
        rew = T.wrap_n(T.body(12), quest_reward_line(kind), w, 2) if state != "failed" else []
        h = (16 if great else 0) + 26 + 17 * len(obj) + (14 if bar else 0) + 17 * len(tail) + 17 * len(hand) + \
            15 * len(rew) + 14
        if y + h > rect.bottom - 6 and k:
            T.text(surf, T.body(13, True), f"+{len(entries) - k} more", (x, y), T.MUTED)
            break
        if great:
            T.caps(surf, "GREATER", (x, y), T.ORANGE, 11, 0.12)
            y += 16
        right = f"{prog}/{total}" if bar else ("in progress" if state == "active" else "")
        rw = T.body(15, True).size(right)[0] + 8 if right else 0
        T.text(surf, T.display(17), T.fit(T.display(17), d["name"], w - rw), (x, y), T.TEXT)
        if right:
            T.text(surf, T.body(15, True), right, (x + w, y + 2), T.GOLD if bar else T.MUTED, "topright")
        y += 26
        for ln in obj:
            T.text(surf, T.body(13), ln, (x, y), T.TEXT_2)
            y += 17
        if bar:
            T.meter(surf, (x, y + 3, w, 8), min(1.0, prog / total), T.ORANGE if great else T.GOLD, T.LINE, 0)
            y += 14
        for ln in tail:
            T.text(surf, T.body(13, state != "active"), ln, (x, y), tcol)
            y += 17
        for ln in hand:
            T.text(surf, T.body(13, True), ln, (x, y), QUEST_RED)
            y += 17
        for ln in rew:
            T.text(surf, T.body(12), ln, (x, y), T.GOLD)
            y += 15
        y += 8
        if k < len(entries) - 1:
            pygame.draw.line(surf, T.LINE, (rect.x + 10, y - 3), (rect.right - 10, y - 3))
            y += 6


def draw_ability_card(surf, p, r, aid, rk, on, idx):
    """An ability card in a level-up: the same rect as an item card, teal, with the rank it would give."""
    c = AB.ABILITIES[aid]
    col = AB.COLOR
    T.box(surf, r, T.SURF, T.GOLD if on else col, 3)
    head = pygame.Rect(r.x + 3, r.y + 3, r.width - 6, 48)
    pygame.draw.rect(surf, tuple(v // 5 for v in col), head)
    T.caps(surf, f"ABILITY · {AB.OWNER_NAMES[c['owner']]}", (head.x + 16, head.centery), col, 13, 0.12, "midleft")
    held = AB.rank(p, aid)
    if held:
        T.caps(surf, f"YOU HAVE Lv {held}", (head.right - 16, head.centery), T.TEXT, 12, 0.12, "midright")
    for k in range(AB.MAX_RANK):  # three rank pips, filled up to the rank this pick gives
        cx, cy = r.x + 40 + k * 44, head.bottom + 64
        pygame.draw.circle(surf, col if k < rk else T.LINE_HI, (cx, cy), 15, 0 if k < rk else 3)
    T.text(surf, T.display(22), f"Lv {rk} / {AB.MAX_RANK}", (r.right - 18, head.bottom + 64), col, "midright")
    T.text(surf, T.display(26), T.fit(T.display(26), c["name"], r.width - 36), (r.x + 18, head.bottom + 122), T.TEXT)
    for j, ln in enumerate(T.wrap(T.body(16), AB.text(aid, rk), r.width - 36)[:5]):
        T.text(surf, T.body(16), ln, (r.x + 18, head.bottom + 162 + j * 21), T.TEXT_2)
    pygame.draw.line(surf, T.LINE, (r.x + 3, r.bottom - 44), (r.right - 4, r.bottom - 44))
    T.text(surf, T.body(14, True), "Ability", (r.x + 18, r.bottom - 22), col, "midleft")
    T.text(surf, T.body(14), f"Press {idx + 1}", (r.right - 18, r.bottom - 22), T.MUTED, "midright")


def draw_level_choice(surf, run, mouse, sel=None):
    """LEVEL UP: three cards (items, plus a god's blessing after the first level) to pick one from; same layout and input as the upgrade cards."""
    a = run.assets
    p = run.player
    bc = p.boon_choice
    blue = (120, 230, 255)
    T.dim(surf, T.BG_DEEP, 236)
    reward = bc.get("kind") == "quest_reward"
    T.text(surf, T.display(46), "QUEST REWARD" if reward else "LEVEL UP!", (W // 2, 54),
           T.GOLD if reward else blue, "midtop")
    types = bc.get("types") or ["item"] * len(bc["offers"])
    if reward:
        sub = "Pick one quest upgrade"
    elif "item" not in types:
        sub = f"Level {bc.get('level', p.level)} · pick a blessing"
    elif "boon" in types:
        sub = f"Level {bc.get('level', p.level)} · pick an item or a blessing"
    else:
        sub = f"Level {bc.get('level', p.level)} · pick one item"
    if bc.get("left", 1) > 1:
        sub += f" · {bc['left'] - 1} more to pick after this"
    T.text(surf, T.body(16), sub, (W // 2, 112), T.TEXT_2, "midtop")
    offers = bc["offers"]
    n = len(offers)
    cw, gap = 360, 24
    x0 = W // 2 - (n * cw + (n - 1) * gap) // 2
    cards = [pygame.Rect(x0 + i * (cw + gap), 160, cw, 380) for i in range(n)]
    hover_i = next((i for i, r in enumerate(cards) if r.collidepoint(mouse)), None)
    active = sel if sel is not None and sel < n else hover_i
    for i, (iid, _rar) in enumerate(offers):
        if types[i] == "boon":
            draw_blessing_card(surf, run, cards[i].move(0, -8 if i == active else 0), iid, _rar, i == active, i)
            continue
        if types[i] == "ability":
            draw_ability_card(surf, p, cards[i].move(0, -8 if i == active else 0), iid, _rar, i == active, i)
            continue
        d = C.ITEMS[iid]
        col = RARITY_COL.get(d["rarity"], T.LINE_HI)
        r = cards[i].move(0, -8 if i == active else 0)
        T.box(surf, r, T.SURF, T.GOLD if i == active else T.LINE, 3)
        head = pygame.Rect(r.x + 3, r.y + 3, r.width - 6, 48)
        pygame.draw.rect(surf, tuple(c // 5 for c in col), head)
        T.caps(surf, "ITEM", (head.x + 16, head.centery), col, 13, 0.12, "midleft")
        held = p.items.get(iid, 0)
        if held:
            T.caps(surf, f"YOU HAVE {held}", (head.right - 16, head.centery), T.TEXT, 12, 0.12, "midright")
        from .entities import draw_item_icon
        draw_item_icon(surf, a, iid, (r.x + 18 + 42, head.bottom + 22 + 42), 84)
        T.text(surf, T.display(26), T.fit(T.display(26), d["name"], r.width - 36), (r.x + 18, head.bottom + 122),
               T.TEXT)
        for j, ln in enumerate(T.wrap(T.body(16), d["desc"], r.width - 36)[:5]):
            T.text(surf, T.body(16), ln, (r.x + 18, head.bottom + 162 + j * 21), T.TEXT_2)
        pygame.draw.line(surf, T.LINE, (r.x + 3, r.bottom - 44), (r.right - 4, r.bottom - 44))
        T.text(surf, T.body(14, True), d["rarity"].title(), (r.x + 18, r.bottom - 22), col, "midleft")
        T.text(surf, T.body(14), f"Press {i + 1}", (r.right - 18, r.bottom - 22), T.MUTED, "midright")
    fy = 580
    accept = pygame.Rect(x0 + n * cw + (n - 1) * gap - 300, fy, 300, 52)
    can = active is not None
    T.box(surf, accept, (tuple(min(255, c + 18) for c in T.GOLD) if accept.collidepoint(mouse) else T.GOLD)
          if can else T.SURF, T.GOLD if can else T.LINE_HI, 2)
    if can:
        nm = (C.BOONS if types[active] == "boon" else AB.ABILITIES if types[active] == "ability" else C.ITEMS)[
            offers[active][0]]["name"]
    label = f"TAKE {nm.upper()}" if can else ("PICK A BLESSING" if "item" not in types else
                                               "PICK A CARD" if "boon" in types else "PICK AN ITEM")
    f = T.display(18)
    T.text(surf, f, T.fit(f, label, accept.width - 20), accept.center, T.BG if can else T.MUTED, "center")
    return {"cards": cards, "accept": accept, "active": active}


def boon_value(bid, ri, level=0):
    """What one pick adds; `level` = how many times it was taken already (each repeat adds less)."""
    v = C.BOONS[bid]["v"] * BOON_RARITY[ri][1] * C.BOON_REPEAT ** level
    return round(v, 1) if isinstance(C.BOONS[bid]["v"], float) else max(1, int(round(v)))


# ------------------------------------------------------------------ team / mic / pause
def draw_team(surf, run, speaking=(), pings=None):
    """Teammate list (co-op), top-left of the room."""
    if not run.multiplayer:
        return
    a = run.assets
    x, y = VIEW_INNER.left + 8, VIEW_INNER.top + 8
    for q in run.players:
        if q.pid == run.local_pid:
            continue
        r = pygame.Rect(x, y, 210, 40)
        T.box(surf, r, T.BG, T.LINE_HI, 1, 215)
        pygame.draw.rect(surf, q.color, (r.x, r.y, 3, r.height))
        tok = T.portrait(a, q.sprite, 28, circle=True)
        surf.blit(tok, tok.get_rect(center=(r.x + 20, r.centery)))
        T.text(surf, T.body(13, True), T.fit(T.body(13, True), q.name, 110), (r.x + 38, r.y + 4), T.TEXT)
        if q.downed:
            tag, tc = "DOWNED · revive", T.PINK_SOFT
        elif q.dead:
            tag, tc = "DEAD", T.FAINT
        else:
            tag, tc = f"{int(100 * max(0, q.hp) / max(1, q.max_hp))}%", T.TEXT_2
        T.text(surf, T.body(12), tag, (r.right - 8, r.y + 5), tc, "topright")
        T.meter(surf, (r.x + 38, r.y + 26, r.width - 48, 6), max(0, q.hp) / max(1, q.max_hp), T.HP_RED, T.LINE,
                0)
        if pings and q.pid in pings:
            T.text(surf, T.body(11), f"{pings[q.pid]}ms", (r.right + 6, r.y + 24), T.FAINT)
        if q.pid in speaking:
            pygame.draw.circle(surf, T.GREEN, (r.right + 10, r.y + 12), 5)
        y += 46


def draw_mic(surf, assets, voice):
    """Own voice state, bottom centre."""
    if voice is None or voice.settings.get("voice_mode") == "off":
        return
    x, y = VIEW_INNER.centerx, H - 22
    col = T.GREEN if voice.speaking else T.FAINT
    pygame.draw.rect(surf, col, (x - 5, y - 12, 10, 16), border_radius=5)
    pygame.draw.arc(surf, col, (x - 10, y - 8, 20, 18), 3.3, 6.1, 2)
    pygame.draw.line(surf, col, (x, y + 9), (x, y + 13), 2)
    mode = voice.settings.get("voice_mode")
    key = voice.settings.get("ptt_key", "v").upper()
    hint = f"hold {key} to talk" if mode == "ptt" else "open mic"
    if voice.error:
        hint = "mic unavailable"
    T.text(surf, T.body(13), hint, (x + 16, y - 2), col, "midleft")


def stat_lines(p):
    """The player's stats as (label, value) pairs, "(max)" on the ones at their cap (pause and TAB screens)."""
    from .player import STAT_CAPS, DAMAGE_CAP, ARMOR_CAP
    s = p.stats
    try:
        dmg = p.damage_mult()
    except Exception:  # a co-op client's view of a player
        dmg = s.get("dmg", 1.0)

    def mx(k, txt):
        cap = DAMAGE_CAP if k == "dmg" else STAT_CAPS.get(k)
        val = dmg if k == "dmg" else s.get(k, 0)
        return txt + " (max)" if cap is not None and val >= cap - 1e-6 else txt
    return [("Damage", mx("dmg", f"x{dmg:.2f}")), ("Fire rate", mx("firerate", f"x{s['firerate']:.2f}")),
            ("Crit", mx("crit", f"{s['crit'] * 100:.0f}%")), ("Move speed", mx("speed", f"x{s['speed']:.2f}")),
            ("Luck", mx("luck", f"{s['luck']}")),
            ("Armor", f"{s['armor'] * 100:.0f}%" + (" (max)" if s["armor"] >= ARMOR_CAP - 1e-6 else "")),
            ("Regen", mx("regen", f"{s['regen']:.1f}/s")), ("Projectiles", mx("proj", f"+{s['proj']}")),
            ("Pierce", mx("pierce", f"+{s['pierce']}")), ("Bounce", mx("bounce", f"+{s['bounce']}")),
            ("Dashes", mx("dash", f"{s['dash']}"))]


def draw_pause(surf, run, mouse):
    a = run.assets
    p = run.player
    T.dim(surf, T.BG_DEEP, 230)
    T.text(surf, T.display(52), "PAUSED", (W // 2, 30), T.TEXT, "midtop")
    sr = pygame.Rect(40, 120, 360, 520)
    T.box(surf, sr)
    T.caps(surf, "STATS", (sr.x + 18, sr.y + 14), T.MUTED, 13)
    lines = [("Character", p.char["name"])] + stat_lines(p) + [
             ("Kills", str(run.stats["kills"])), ("Rooms", str(run.stats["rooms"])),
             ("Difficulty", f"{run.coef:.2f}")]
    for i, (k, v) in enumerate(lines):
        T.text(surf, T.body(16), k, (sr.x + 18, sr.y + 44 + i * 30), T.MUTED)
        T.text(surf, T.body(16, True), v, (sr.right - 18, sr.y + 44 + i * 30), T.TEXT, "topright")
    ir = pygame.Rect(420, 120, 480, 300)
    T.box(surf, ir)
    T.caps(surf, "ITEMS", (ir.x + 16, ir.y + 14), T.MUTED, 13)
    hover_txt = None
    entries = list(p.item_order) + ([p.active] if p.active else [])
    for i, iid in enumerate(entries):
        cx = ir.x + 36 + (i % 10) * 45
        cy = ir.y + 70 + (i // 10) * 50
        draw_item_icon(surf, a, iid, (cx, cy), 36)
        n = p.items.get(iid, 0)
        if n > 1:
            T.text(surf, T.body(12, True), f"×{n}", (cx + 18, cy + 18), T.TEXT, "bottomright")
        if pygame.Rect(cx - 20, cy - 20, 40, 40).collidepoint(mouse):
            d = C.ITEMS.get(iid) or C.ACTIVES.get(iid)
            hover_txt = (d["name"], d["desc"], RARITY_COL[d["rarity"]])
    br = pygame.Rect(420, 440, 480, 200)
    T.box(surf, br)
    T.caps(surf, "UPGRADES", (br.x + 16, br.y + 14), T.MUTED, 13)
    for i, (bid, (val, lvl, ri)) in enumerate(p.boons.items()):
        d = C.BOONS[bid]
        col = C.GODS[d["god"]]["color"]
        x = br.x + 16 + (i % 2) * 232
        y = br.y + 44 + (i // 2) * 26
        T.text(surf, T.body(15, True), f"{d['name']} Lv{lvl}", (x, y), col)
        if pygame.Rect(x, y, 220, 22).collidepoint(mouse):
            hover_txt = (d["name"], d["desc"].format(v=f"{val:g}"), col)
    held = [(aid, rk) for aid, rk in p.abil.items() if aid in AB.ABILITIES]
    if held:
        ar = pygame.Rect(930, 602, 310, 114)  # room for all 14 (7 rows of 2)
        T.box(surf, ar)
        T.caps(surf, "ABILITIES", (ar.x + 16, ar.y + 8), T.MUTED, 12)
        for i, (aid, rk) in enumerate(held[:14]):
            x, y = ar.x + 16 + (i % 2) * 148, ar.y + 26 + (i // 2) * 12
            T.text(surf, T.body(11, True), T.fit(T.body(11, True), f"{AB.ABILITIES[aid]['name']} Lv{rk}", 140),
                   (x, y), AB.COLOR)
            if pygame.Rect(x, y, 140, 12).collidepoint(mouse):
                hover_txt = (AB.ABILITIES[aid]["name"], AB.text(aid, rk), AB.COLOR)
    if hover_txt:
        hr = pygame.Rect(420, 650, 480, 56)
        T.box(surf, hr, T.BG, hover_txt[2], 2)
        T.text(surf, T.body(15, True), hover_txt[0], (hr.x + 12, hr.y + 6), hover_txt[2])
        T.text(surf, T.body(14), hover_txt[1], (hr.x + 12, hr.y + 30), T.TEXT)
    draw_minimap(surf, run, pygame.Rect(930, 120, 310, 300), small=False)
    buttons = {}
    leave = "LEAVE GAME" if run.multiplayer else "ABANDON RUN"
    for i, (key, label) in enumerate([("resume", "RESUME  [ESC]"), ("settings", "SETTINGS"), ("abandon", leave)]):
        r = pygame.Rect(930, 434 + i * 56, 310, 48)
        hover = r.collidepoint(mouse)
        if key == "resume":
            T.box(surf, r, tuple(min(255, c + 18) for c in T.GOLD) if hover else T.GOLD, T.GOLD, 2)
            T.text(surf, T.display(20), label, r.center, T.BG, "center")
        else:
            T.box(surf, r, T.SURF_HI if hover else T.SURF, (T.RED if key == "abandon" else T.TEXT_2) if hover
                  else T.LINE_HI, 2)
            T.text(surf, T.display(20), label, r.center, T.TEXT, "center")
        buttons[key] = r
    return buttons
