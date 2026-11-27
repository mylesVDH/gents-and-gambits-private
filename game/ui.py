"""HUD, minimap, boon picker, pause and map overlays."""
import math
import pygame
from .settings import W, H, ROOM, ROOM_OUTER, GOLD, TEXT, TEXT_DIM, UI_PANEL, UI_EDGE, BOON_RARITY, RARITY_COL
from .util import draw_text, wrap_text
from .entities import draw_item_icon
from . import content as C


def panel(surf, rect, alpha=220, edge=UI_EDGE, radius=10):
    s = pygame.Surface(rect.size, pygame.SRCALPHA)
    pygame.draw.rect(s, (*UI_PANEL, alpha), s.get_rect(), border_radius=radius)
    surf.blit(s, rect.topleft)
    pygame.draw.rect(surf, edge, rect, 2, border_radius=radius)


def bar(surf, rect, frac, col, back=(30, 10, 15)):
    pygame.draw.rect(surf, back, rect, border_radius=4)
    if frac > 0:
        r = rect.copy()
        r.width = max(1, int(rect.width * min(1.0, frac)))
        pygame.draw.rect(surf, col, r, border_radius=4)


def cooldown_icon(surf, assets, center, radius, frac_ready, label, key, col):
    x, y = center
    pygame.draw.circle(surf, (20, 18, 28), center, radius + 3)
    pygame.draw.circle(surf, col if frac_ready >= 1 else tuple(c // 3 for c in col), center, radius)
    if frac_ready < 1:
        pts = [center]
        steps = 24
        for i in range(steps + 1):
            a = -math.pi / 2 + math.tau * frac_ready * i / steps
            pts.append((x + math.cos(a) * radius, y + math.sin(a) * radius))
        if len(pts) > 2:
            pygame.draw.polygon(surf, col, pts)
    pygame.draw.circle(surf, (230, 230, 240), center, radius, 2)
    draw_text(surf, assets.font(20, True), label, (x, y), (15, 15, 20), "center", shadow=False)
    draw_text(surf, assets.font(18, True), key, (x, y + radius + 10), TEXT, "center")


def draw_hud(surf, run):
    a = run.assets
    p = run.player
    in_final = getattr(run.room, "kind", "") == "final"
    f_small = a.font(20)
    f_med = a.font(24, True)
    f_big = a.font(30, True)
    # top bar
    pygame.draw.rect(surf, (14, 12, 20), (0, 0, W, ROOM_OUTER.top - 2))
    portrait = a.token(p.sprite, 60)
    surf.blit(portrait, portrait.get_rect(center=(38, 37)))
    # health
    hp_rect = pygame.Rect(76, 10, 300, 22)
    total = p.max_hp + p.stats["shield"]
    pygame.draw.rect(surf, (40, 12, 18), hp_rect, border_radius=5)
    hp_w = int(hp_rect.width * p.max_hp / total)
    bar(surf, pygame.Rect(hp_rect.x, hp_rect.y, hp_w, hp_rect.h), max(0, p.hp) / p.max_hp, (220, 50, 60),
        (60, 18, 24))
    if p.stats["shield"] > 0:
        bar(surf, pygame.Rect(hp_rect.x + hp_w, hp_rect.y, hp_rect.width - hp_w, hp_rect.h),
            p.shield_hp / p.stats["shield"], (90, 160, 255), (20, 30, 60))
    if p.barrier > 0:
        br = pygame.Rect(hp_rect.x, hp_rect.y, int(hp_rect.width * min(1, p.barrier / total)), 6)
        pygame.draw.rect(surf, (255, 220, 90), br, border_radius=3)
    pygame.draw.rect(surf, (230, 230, 240), hp_rect, 2, border_radius=5)
    hp_txt = f"{int(max(0, p.hp))}/{p.max_hp}" + (f" +{int(p.shield_hp)}" if p.stats["shield"] else "")
    for i in range(getattr(p, "hit_shield", 0)):
        cx = hp_rect.right + 16 + i * 22
        pts = [(cx, hp_rect.y), (cx + 9, hp_rect.y + 5), (cx + 7, hp_rect.bottom), (cx - 7, hp_rect.bottom),
               (cx - 9, hp_rect.y + 5)]
        pygame.draw.polygon(surf, (255, 90, 200), pts)
        pygame.draw.polygon(surf, (255, 220, 245), pts, 2)
    draw_text(surf, f_small, hp_txt, hp_rect.center, TEXT, "center")
    # resources
    x = 78
    y = 46
    res = [("$", f"{p.gold}", GOLD), ("K", f"{p.keys}", (230, 230, 240)), ("B", f"{p.blanks}", (140, 200, 255)),
           ("E", f"{p.essence}", (200, 130, 255))]
    if p.defiance:
        res.append(("DD", f"{p.defiance}", (255, 120, 120)))
    for icon, val, col in res:
        pygame.draw.circle(surf, col, (x + 8, y + 9), 9)
        draw_text(surf, a.font(17, True), icon, (x + 8, y + 9), (20, 20, 20), "center", shadow=False)
        r = draw_text(surf, f_med, val, (x + 22, y), TEXT)
        x = r.right + 16
    # items strip
    ix, iy = 400, 8
    per_row = 15
    for i, iid in enumerate(p.item_order):
        if i >= per_row * 2:
            draw_text(surf, a.font(20, True), f"+{len(p.item_order) - i}", (ix + per_row * 27, iy + 43), TEXT,
                      "midleft")
            break
        cx = ix + (i % per_row) * 27
        cy = iy + 13 + (i // per_row) * 30
        draw_item_icon(surf, a, iid, (cx, cy), 22)
        n = p.items.get(iid, 0)
        if n > 1:
            draw_text(surf, a.font(16, True), f"x{n}", (cx + 12, cy + 12), TEXT, "bottomright")
    if not p.item_order:
        draw_text(surf, f_small, "No items yet - clear rooms, open chests, visit shops", (ix, 26), TEXT_DIM)
    # depth (floor + subfloor) instead of a timer
    lab = run.diff_label()
    dr = pygame.Rect(W - 258, 6, 250, 62)
    panel(surf, dr, 230, lab[2])
    depth = "FINAL" if in_final else run.depth_text()
    draw_text(surf, f_big, depth, (dr.x + 12, dr.y + 7), TEXT)
    draw_text(surf, f_med, lab[1], (dr.right - 12, dr.y + 10), lab[2], "topright")
    # progress pips: every subfloor of every floor
    nf, ns = len(C.FLOORS), C.SUBFLOORS
    cur = run.floor_idx * ns + run.sub
    pw = (dr.width - 24 - (nf - 1) * 6) / (nf * ns)
    x = dr.x + 12
    for fi in range(nf):
        for si in range(ns):
            idx = fi * ns + si
            col = lab[2] if idx < cur else ((255, 255, 255) if idx == cur else (50, 45, 62))
            if idx == cur and int(pygame.time.get_ticks() / 400) % 2:
                col = lab[2]
            pygame.draw.rect(surf, col, (int(x), dr.bottom - 15, max(2, int(pw) - 2), 7), border_radius=2)
            x += pw
        x += 6
    name = "ALI SHALILEH - ENRAGED" if in_final else run.floor_def["name"]
    draw_text(surf, f_small, f"{name}" + (f"  -  Sub {run.sub + 1}/{ns}" if not in_final else "")
              + (f"  L{run.loop}" if run.loop else ""), (dr.x - 14, dr.y + 22), TEXT_DIM, "topright")

    if not in_final:
        draw_minimap(surf, run, pygame.Rect(W - 196, ROOM_OUTER.top + 44, 160, 104), small=True)

    # bottom-left: abilities
    bx, by = ROOM.left + 34, ROOM.bottom - 34
    sp = C.SPECIALS[p.special]
    cooldown_icon(surf, a, (bx, by), 22, 1 - p.special_cd / sp["cd"], "RMB", sp["name"][:12], (255, 170, 80))
    if p.active:
        ad = C.ACTIVES[p.active]
        cooldown_icon(surf, a, (bx + 80, by), 22, 1 - p.active_cd / ad["cd"], "Q", ad["name"][:12], (255, 140, 40))
    # dash pips
    dx = bx + (160 if p.active else 80)
    for i in range(int(p.stats["dash"])):
        fill = min(1.0, max(0.0, p.dash_charges - i))
        r = pygame.Rect(dx + i * 22, by - 8, 18, 18)
        pygame.draw.rect(surf, (25, 25, 40), r, border_radius=4)
        if fill > 0:
            rr = r.copy()
            rr.height = int(18 * fill)
            rr.bottom = r.bottom
            pygame.draw.rect(surf, (140, 200, 255) if fill >= 1 else (70, 100, 140), rr, border_radius=4)
        pygame.draw.rect(surf, (200, 220, 255), r, 2, border_radius=4)
    draw_text(surf, a.font(18, True), "DASH", (dx, by + 20), TEXT)

    # bottom-right: weapon
    w = p.weapon
    wr = pygame.Rect(ROOM.right - 290, ROOM.bottom - 86, 280, 76)
    panel(surf, wr, 190)
    draw_item_icon(surf, a, w.id, (wr.x + 40, wr.centery), 54, "weapon")
    draw_text(surf, f_med, w.name, (wr.x + 80, wr.y + 8), TEXT)
    mag = f"{w.mag_left}/{w.mag_size(p)}"
    reserve = "inf" if w.ammo is None else str(w.ammo)
    draw_text(surf, f_med, f"{mag}   |  {reserve}", (wr.x + 80, wr.y + 34), (230, 220, 160))
    if w.reload_t > 0:
        bar(surf, pygame.Rect(wr.x + 80, wr.bottom - 12, 180, 6), 1 - w.reload_t / w.d["reload"], (255, 255, 255))
        draw_text(surf, a.font(18, True), "RELOADING", (wr.right - 10, wr.y + 10), (255, 200, 120), "topright")
    for i, ow in enumerate(p.weapons):
        col = (255, 230, 120) if i == p.cur else (90, 90, 110)
        pygame.draw.rect(surf, col, (wr.x + 80 + i * 26, wr.bottom - 26, 20, 8), border_radius=3)

    # boss bars
    bosses = [e for e in run.enemies if e.boss and not e.dead and e.spawn_t <= 0]
    for i, b in enumerate(bosses):
        br = pygame.Rect(W // 2 - 300, ROOM.bottom - 40 - i * 34, 600, 18)
        pygame.draw.rect(surf, (0, 0, 0), br.inflate(6, 6), border_radius=6)
        bar(surf, br, b.hp / b.max_hp, (220, 40, 60), (50, 10, 15))
        draw_text(surf, f_med, b.name.upper(), (br.centerx, br.y - 4), TEXT, "midbottom")

    # toasts
    ty = ROOM.top + 14
    for text, col, t in p.toasts:
        img = f_med.render(text, True, col)
        img.set_alpha(int(255 * max(0.0, min(1, t / 0.4))))
        surf.blit(img, img.get_rect(midtop=(W // 2, ty)))
        ty += 28
    if p.item_toast:
        name, desc, col, t = p.item_toast
        alpha = int(255 * max(0.0, min(1, t / 0.4, (3.0 - t) / 0.2 + 0.2)))
        box = pygame.Rect(0, 0, 620, 84)
        box.midtop = (W // 2, ROOM.top + 70)
        s = pygame.Surface(box.size, pygame.SRCALPHA)
        s.fill((10, 8, 16, min(220, alpha)))
        surf.blit(s, box)
        pygame.draw.line(surf, col, box.topleft, box.topright, 3)
        pygame.draw.line(surf, col, box.bottomleft, box.bottomright, 3)
        draw_text(surf, a.font(40, True), name, (box.centerx, box.y + 8), col, "midtop")
        draw_text(surf, a.font(24), desc, (box.centerx, box.y + 50), TEXT, "midtop")
    if run.banner_data:
        title, sub, t = run.banner_data
        k = max(0.0, min(1.0, t / 0.5, (2.6 - t) / 0.3))
        band = pygame.Surface((W, 120), pygame.SRCALPHA)
        band.fill((0, 0, 0, int(170 * k)))
        surf.blit(band, (0, H // 2 - 80))
        big = a.font(72, True)
        img = big.render(title, True, (255, 240, 200))
        img.set_alpha(int(255 * k))
        surf.blit(img, img.get_rect(center=(W // 2, H // 2 - 32)))
        if sub:
            img2 = a.font(30).render(sub, True, (220, 200, 255))
            img2.set_alpha(int(255 * k))
            surf.blit(img2, img2.get_rect(center=(W // 2, H // 2 + 14)))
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
        draw_text(surf, a.font(56, True), "YOU ARE DOWN", (W // 2, H // 2 - 120), (255, 120, 120), "center")
        draw_text(surf, a.font(28), "A teammate can revive you by standing next to you", (W // 2, H // 2 - 76),
                  TEXT, "center")
    # low hp vignette
    if not p.downed and p.hp < p.max_hp * 0.3:
        k = 0.5 + 0.5 * math.sin(run.time * 6)
        pygame.draw.rect(surf, (200, 20, 30), (0, 0, W, H), int(6 + 6 * k))


ROOM_COL = {"start": (120, 120, 140), "combat": (90, 85, 110), "boss": (220, 60, 60), "treasure": (230, 200, 60),
            "shop": (90, 210, 120), "shrine": (180, 120, 255)}


def draw_minimap(surf, run, rect, small=True):
    rooms = run.rooms
    known = set()
    for c, r in rooms.items():
        if r.visited:
            known.add(c)
            known.update(r.doors.values())
    if not known:
        return
    s = pygame.Surface(rect.size, pygame.SRCALPHA)
    s.fill((10, 8, 16, 170))
    xs = [c[0] for c in rooms]
    ys = [c[1] for c in rooms]
    cw = min(rect.width / (max(xs) - min(xs) + 1.5), rect.height / (max(ys) - min(ys) + 1.5), 44 if not small else 22)
    ch = cw * 0.7
    ox = rect.width / 2 - (min(xs) + max(xs)) / 2 * cw
    oy = rect.height / 2 - (min(ys) + max(ys)) / 2 * ch
    for c in known:
        r = rooms[c]
        rr = pygame.Rect(0, 0, cw - 3, ch - 3)
        rr.center = (ox + c[0] * cw, oy + c[1] * ch)
        if r.visited:
            col = (170, 165, 190) if r.kind in ("combat", "start") else ROOM_COL[r.kind]
            if not r.cleared:
                col = (200, 120, 120)
        else:
            col = (60, 56, 76) if r.kind in ("combat", "start") else tuple(c // 2 + 20 for c in ROOM_COL[r.kind])
        pygame.draw.rect(s, col, rr, border_radius=3)
        if r is run.room:
            pygame.draw.rect(s, (255, 255, 255), rr, 2, border_radius=3)
        if r.kind in ("boss", "treasure", "shop", "shrine"):
            ch_ = {"boss": "!", "treasure": "T", "shop": "$", "shrine": "?"}[r.kind]
            draw_text(s, run.assets.font(int(ch * 0.9), True), ch_, rr.center, (20, 20, 20), "center", shadow=False)
    surf.blit(s, rect.topleft)
    pygame.draw.rect(surf, (90, 80, 120), rect, 1)


def draw_boon_choice(surf, run, mouse):
    a = run.assets
    bc = run.player.boon_choice
    g = C.GODS[bc["god"]]
    dim = pygame.Surface((W, H), pygame.SRCALPHA)
    dim.fill((5, 3, 10, 200))
    surf.blit(dim, (0, 0))
    por = a.token(g["sprite"], 300)
    surf.blit(por, por.get_rect(center=(220, H // 2 + 10)))
    draw_text(surf, a.font(46, True), g["name"], (220, 120), g["color"], "center")
    draw_text(surf, a.font(28), g["title"], (220, 158), TEXT_DIM, "center")
    draw_text(surf, a.font(26), "Choose a blessing  [1-3 / click]", (220, H - 80), TEXT, "center")
    rects = []
    p = run.player
    for i, (bid, ri) in enumerate(bc["offers"]):
        d = C.BOONS[bid]
        rname, _, rcol = BOON_RARITY[ri]
        r = pygame.Rect(440, 110 + i * 175, 780, 155)
        hover = r.collidepoint(mouse)
        panel(surf, r, 235, rcol if hover else UI_EDGE, 14)
        if hover:
            pygame.draw.rect(surf, rcol, r, 4, border_radius=14)
        val = boon_value(bid, ri)
        owned = p.boons.get(bid)
        if owned:
            val_txt = d["desc"].format(v=f"{owned[0]:g} -> {owned[0] + val:g}")
        else:
            val_txt = d["desc"].format(v=f"{val:g}")
        draw_text(surf, a.font(40, True), d["name"], (r.x + 24, r.y + 18), g["color"])
        draw_text(surf, a.font(26, True), f"{rname}", (r.right - 24, r.y + 22), rcol, "topright")
        draw_text(surf, a.font(24), d["slot"].upper() + " BOON", (r.x + 24, r.y + 58), TEXT_DIM)
        draw_text(surf, a.font(30), val_txt, (r.x + 24, r.y + 88), TEXT)
        note = None
        if owned:
            note = f"Level up -> Lv {owned[1] + 1}"
        elif d["slot"] != "passive" and p.slots.get(d["slot"]):
            note = f"Replaces {C.BOONS[p.slots[d['slot']]]['name']}"
        if note:
            draw_text(surf, a.font(24, True), note, (r.right - 24, r.bottom - 34), (255, 200, 120), "topright")
        draw_text(surf, a.font(30, True), str(i + 1), (r.x - 26, r.centery), TEXT, "center")
        rects.append(r)
    return rects


def boon_value(bid, ri):
    v = C.BOONS[bid]["v"] * BOON_RARITY[ri][1]
    return round(v, 1) if isinstance(C.BOONS[bid]["v"], float) else int(round(v))


def draw_team(surf, run, speaking=(), pings=None):
    """Teammate list (co-op): portrait, name, HP, downed, talking."""
    if not run.multiplayer:
        return
    a = run.assets
    x, y = ROOM.left + 8, ROOM.top + 8
    for q in run.players:
        if q.pid == run.local_pid:
            continue
        r = pygame.Rect(x, y, 214, 34)
        panel(surf, r, 170, q.color, 6)
        tok = a.token(q.sprite, 28)
        surf.blit(tok, tok.get_rect(center=(r.x + 18, r.centery)))
        draw_text(surf, a.font(19, True), q.name[:14], (r.x + 36, r.y + 3), q.color)
        if q.downed:
            draw_text(surf, a.font(18, True), "DOWN", (r.right - 8, r.y + 4), (255, 110, 110), "topright")
        elif q.dead:
            draw_text(surf, a.font(18, True), "DEAD", (r.right - 8, r.y + 4), (160, 160, 160), "topright")
        bar(surf, pygame.Rect(r.x + 36, r.y + 22, 140, 6), max(0, q.hp) / max(1, q.max_hp), (90, 220, 110))
        if pings and q.pid in pings:
            draw_text(surf, a.font(16), f"{pings[q.pid]}ms", (r.right - 8, r.y + 18), TEXT_DIM, "topright")
        if q.pid in speaking:
            pygame.draw.circle(surf, (120, 255, 140), (r.right + 10, r.centery), 6)
        y += 40


def draw_mic(surf, assets, voice):
    """Own voice state, bottom centre."""
    if voice is None or voice.settings.get("voice_mode") == "off":
        return
    x, y = ROOM.centerx, ROOM.bottom - 22
    col = (120, 255, 140) if voice.speaking else (110, 105, 130)
    pygame.draw.rect(surf, col, (x - 5, y - 12, 10, 16), border_radius=5)
    pygame.draw.arc(surf, col, (x - 10, y - 8, 20, 18), 3.3, 6.1, 2)
    pygame.draw.line(surf, col, (x, y + 9), (x, y + 13), 2)
    mode = voice.settings.get("voice_mode")
    key = voice.settings.get("ptt_key", "v").upper()
    hint = f"hold {key} to talk" if mode == "ptt" else "open mic"
    if voice.error:
        hint = "mic unavailable"
    draw_text(surf, assets.font(17), hint, (x + 16, y - 2), col, "midleft")


def draw_pause(surf, run, mouse):
    a = run.assets
    p = run.player
    dim = pygame.Surface((W, H), pygame.SRCALPHA)
    dim.fill((5, 3, 10, 215))
    surf.blit(dim, (0, 0))
    draw_text(surf, a.font(64, True), "PAUSED", (W // 2, 40), TEXT, "midtop")
    # stats column
    sr = pygame.Rect(40, 120, 360, 520)
    panel(surf, sr)
    s = p.stats
    lines = [("Character", p.char["name"]), ("Damage", f"x{p.damage_mult():.2f}"),
             ("Fire rate", f"x{s['firerate']:.2f}"), ("Crit", f"{s['crit'] * 100:.0f}%"),
             ("Move speed", f"x{s['speed']:.2f}"), ("Luck", f"{s['luck']}"), ("Armor", f"{s['armor'] * 100:.0f}%"),
             ("Regen", f"{s['regen']:.1f}/s"), ("Projectiles", f"+{s['proj']}"), ("Pierce", f"+{s['pierce']}"),
             ("Bounce", f"+{s['bounce']}"), ("Dashes", f"{s['dash']}"),
             ("Kills", str(run.stats["kills"])), ("Rooms", str(run.stats["rooms"])),
             ("Difficulty", f"{run.coef:.2f}")]
    for i, (k, v) in enumerate(lines):
        draw_text(surf, a.font(26), k, (sr.x + 18, sr.y + 16 + i * 32), TEXT_DIM)
        draw_text(surf, a.font(26, True), v, (sr.right - 18, sr.y + 16 + i * 32), TEXT, "topright")
    # items
    ir = pygame.Rect(420, 120, 480, 300)
    panel(surf, ir)
    draw_text(surf, a.font(28, True), "ITEMS", (ir.x + 16, ir.y + 10), TEXT)
    hover_txt = None
    entries = list(p.item_order) + ([p.active] if p.active else [])
    for i, iid in enumerate(entries):
        cx = ir.x + 36 + (i % 10) * 45
        cy = ir.y + 70 + (i // 10) * 50
        draw_item_icon(surf, a, iid, (cx, cy), 36)
        n = p.items.get(iid, 0)
        if n > 1:
            draw_text(surf, a.font(18, True), f"x{n}", (cx + 18, cy + 18), TEXT, "bottomright")
        if pygame.Rect(cx - 20, cy - 20, 40, 40).collidepoint(mouse):
            d = C.ITEMS.get(iid) or C.ACTIVES.get(iid)
            hover_txt = (d["name"], d["desc"], RARITY_COL[d["rarity"]])
    # boons
    br = pygame.Rect(420, 440, 480, 200)
    panel(surf, br)
    draw_text(surf, a.font(28, True), "BOONS", (br.x + 16, br.y + 10), TEXT)
    for i, (bid, (val, lvl, ri)) in enumerate(p.boons.items()):
        d = C.BOONS[bid]
        col = C.GODS[d["god"]]["color"]
        x = br.x + 16 + (i % 2) * 232
        y = br.y + 46 + (i // 2) * 26
        draw_text(surf, a.font(22, True), f"{d['name']} Lv{lvl}", (x, y), col)
        if pygame.Rect(x, y, 220, 22).collidepoint(mouse):
            hover_txt = (d["name"], d["desc"].format(v=f"{val:g}"), col)
    if hover_txt:
        hr = pygame.Rect(420, 650, 480, 56)
        panel(surf, hr, 240, hover_txt[2])
        draw_text(surf, a.font(24, True), hover_txt[0], (hr.x + 12, hr.y + 6), hover_txt[2])
        draw_text(surf, a.font(22), hover_txt[1], (hr.x + 12, hr.y + 30), TEXT)
    # map + buttons
    draw_minimap(surf, run, pygame.Rect(930, 120, 310, 300), small=False)
    buttons = {}
    leave = "Leave game" if run.multiplayer else "Abandon run"
    for i, (key, label) in enumerate([("resume", "Resume  [ESC]"), ("abandon", leave)]):
        r = pygame.Rect(930, 460 + i * 80, 310, 60)
        hover = r.collidepoint(mouse)
        panel(surf, r, 240, (255, 220, 120) if hover else UI_EDGE)
        draw_text(surf, a.font(30, True), label, r.center, TEXT, "center")
        buttons[key] = r
    return buttons


def draw_big_map(surf, run):
    dim = pygame.Surface((W, H), pygame.SRCALPHA)
    dim.fill((5, 3, 10, 170))
    surf.blit(dim, (0, 0))
    draw_minimap(surf, run, pygame.Rect(W // 2 - 300, H // 2 - 220, 600, 440), small=False)
    draw_text(surf, run.assets.font(30, True), run.floor_def["name"], (W // 2, H // 2 - 250), TEXT, "midbottom")
