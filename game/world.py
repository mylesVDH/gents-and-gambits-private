"""World: state + rendering shared by the host simulation (Run) and network clients (ClientWorld)."""
import math
import random
import pygame
from .settings import VIEW, VIEW_INNER, world_size, ROOM, ROOM_OUTER, W, H, GOLD
from .util import V, draw_text
from .dungeon import door_rect
from .entities import Pedestal, draw_swing
from . import content as C


# door frame colour and icon of each special room
DOOR_COL = {"boss": (200, 60, 60), "treasure": (220, 190, 60), "shop": (90, 200, 120), "shrine": (180, 120, 255),
            "challenge": (255, 140, 60), "sacrifice": (220, 40, 60), "fountain": (110, 190, 255),
            "armory": (150, 180, 220)}
SPECIAL_ICON = {"treasure": "T", "shop": "$", "shrine": "?", "challenge": "!", "sacrifice": "A", "fountain": "F",
                "armory": "W"}

class World:
    def __init__(self, assets, sound, fx):
        self.assets = assets
        self.sound = sound
        self.fx = fx
        self.time = 0.0
        self.loop = 0
        self.floor_idx = 0
        self.rooms = {}
        self.room = None
        self.players = []
        self.local_pid = 0
        self.enemies = []
        self.bullets = []
        self.hazards = []
        self.beams = []
        self.allies = []
        self.markers = []
        self.heal_lines = []
        self.zaps = []
        self.swings = []
        self.banner_data = None
        self.fade = 0.0
        self.toasts = []  # unused (per-player toasts live on players); kept for compatibility
        self.stats = dict(kills=0, damage=0, rooms=0, hits_taken=0, bosses=0, elites=0, gold_earned=0, revives=0)
        self._coef = 1.0
        self.multiplayer = False
        self.final = None        # host: AliEngine (final boss) in progress
        self.final_view = None   # client: mirrored AliEngine
        self.sub = 0             # subfloor 0..SUBFLOORS-1

    def final_wants_strike(self):
        f = self.final or self.final_view
        return f is not None and f.mode == "strike"

    # ------------------------------------------------------------- queries
    @property
    def coef(self):
        return self._coef

    @property
    def floor_def(self):
        return C.FLOORS[min(self.floor_idx, len(C.FLOORS) - 1)]

    @property
    def player(self):
        """The player controlled on this machine."""
        for p in self.players:
            if p.pid == self.local_pid:
                return p
        return self.players[0] if self.players else None

    def player_by_id(self, pid):
        for p in self.players:
            if p.pid == pid:
                return p
        return None

    def alive_players(self):
        """Alive players in the room being simulated (co-op: players who walked into another room alone are
        handled in their own room)."""
        return [p for p in self.players if not p.dead and not p.downed and self.here(p)]

    def here(self, p):
        """Is this player in the room being simulated / drawn?"""
        return True

    def visible_players(self):
        return [p for p in self.players if self.here(p)]

    def nearest_player(self, pos):
        best, bd = None, 1e9
        for p in self.alive_players():
            d = p.pos.distance_to(pos)
            if d < bd:
                best, bd = p, d
        return best

    def diff_label(self):
        lab = C.DIFF_LABELS[0]
        for entry in C.DIFF_LABELS:
            if self.coef >= entry[0]:
                lab = entry
        return lab

    def is_final_floor(self):
        return self.floor_idx >= len(C.FLOORS) - 1

    def depth_text(self):
        return f"F{self.floor_idx + 1}-{self.sub + 1}"

    def portal_label(self):
        if self.is_final_floor() and self.sub >= C.SUBFLOORS - 1:
            return "Face Ali Shalileh"
        if self.sub < C.SUBFLOORS - 1:
            return f"Descend to Sub {self.sub + 2} of {C.SUBFLOORS}"
        return f"Descend to {C.FLOORS[self.floor_idx + 1]['name']}"

    def price(self, base, player=None):
        player = player or self.player
        bribe = player.boon("md_bribe") if player is not None else 0
        mult = (1 + 0.25 * self.floor_idx + 0.5 * self.loop) * (1 - min(0.6, bribe / 100))
        # co-op: every player gets every coin and rooms send more enemies, so each player earns about that much more
        # gold: prices go up by the same factor (each player keeps roughly solo spending power)
        from .run import coop_scaling
        mult *= coop_scaling(len(self.players))["count"]
        return max(1, int(base * mult))

    def nearest_interactable(self, player):
        if player is None:
            return None
        best, bd = None, 90
        for it in self.room.interactables:
            if not it.alive or getattr(it, "ghost", False) or type(it).__name__ == "CelestialVision":
                continue
            d = it.pos.distance_to(player.pos) - it.radius
            if d < bd:
                best, bd = it, d
        return best

    # ================================================================= draw
    def room_bg(self, room):  # noqa: C901
        if room.bg is not None:
            return room.bg
        fd = self.floor_def
        if fd.get("style") == "void":
            from . import voidart
            room.bg = voidart.room_bg(self, room)
            return room.bg
        if fd.get("style") == "ballroom":
            from . import ballroomart
            room.bg = ballroomart.room_bg(self, room)
            return room.bg
        s = pygame.Surface(world_size())
        s.fill((12, 10, 18))
        wall = fd["wall"]
        pygame.draw.rect(s, wall, ROOM_OUTER, border_radius=10)
        pygame.draw.rect(s, tuple(min(255, c + 30) for c in wall), ROOM_OUTER, 4, border_radius=10)
        rng = random.Random(room.gx * 7919 + room.gy * 104729 + self.floor_idx * 977)
        dark = tuple(max(0, c - 22) for c in wall)
        for y in range(ROOM_OUTER.top + 4, ROOM_OUTER.bottom - 4, 18):
            off = 0 if (y // 18) % 2 else 20
            for x in range(ROOM_OUTER.left + 4 + off, ROOM_OUTER.right - 4, 40):
                pygame.draw.rect(s, dark, (x, y, 38, 16), 1)
        tile = 58
        for ty in range(ROOM.top, ROOM.bottom, tile):
            for tx in range(ROOM.left, ROOM.right, tile):
                col = fd["floor"] if ((tx - ROOM.left) // tile + (ty - ROOM.top) // tile) % 2 else fd["floor2"]
                v = rng.randint(-4, 4)
                col = tuple(max(0, min(255, c + v)) for c in col)
                pygame.draw.rect(s, col, (tx, ty, min(tile, ROOM.right - tx), min(tile, ROOM.bottom - ty)))
        pygame.draw.rect(s, (0, 0, 0), ROOM, 3)
        shade = pygame.Surface((ROOM.width, 26), pygame.SRCALPHA)
        for i in range(26):
            pygame.draw.line(shade, (0, 0, 0, int(110 * (1 - i / 26))), (0, i), (ROOM.width, i))
        s.blit(shade, ROOM.topleft)
        from . import roomart
        roomart.draw_pits(s, room, self)
        roomart.draw_walls(s, room, self)
        for o in room.obstacles:
            if o in room.walls:
                continue
            roomart.draw_obstacle(s, o, self)
        if room.kind == "start" and self.floor_idx == 0 and self.loop == 0:
            f = self.assets.font(24)
            from .controls import start_room_lines
            lines = start_room_lines()  # the player's own keys
            for i, line in enumerate(lines):
                img = f.render(line, True, tuple(min(255, c + 40) for c in fd["floor"]))
                s.blit(img, img.get_rect(center=(ROOM.centerx, ROOM.bottom - 70 + i * 26)))
        room.bg = s
        return s

    def draw_doors(self, surf, off):
        room = self.room
        open_ = room.cleared
        for d, target in room.doors.items():
            r = door_rect(d, room).move(off)
            tr = self.rooms.get(tuple(target))
            if tr is None:
                continue
            pygame.draw.rect(surf, (8, 6, 12), r)
            frame = DOOR_COL.get(tr.kind, (70, 60, 90))
            pygame.draw.rect(surf, frame, r, 4)
            if not open_:
                if r.width > r.height:
                    for x in range(r.left + 8, r.right - 4, 14):
                        pygame.draw.line(surf, (150, 150, 160), (x, r.top + 2), (x, r.bottom - 2), 4)
                else:
                    for y in range(r.top + 8, r.bottom - 4, 14):
                        pygame.draw.line(surf, (150, 150, 160), (r.left + 2, y), (r.right - 2, y), 4)
            elif d in room.locked:
                self.draw_locked_door(surf, r, d)
            if not tr.visited:
                self.draw_reward_icon(surf, tr, r.center, d)

    def draw_locked_door(self, surf, r, d):
        """A locked door: dark wooden planks, two crossed chains and a gold padlock (it glows when you have a key;
        without one a small NEED KEY tag shows on the room side)."""
        t = pygame.time.get_ticks() / 1000
        horiz = r.width > r.height
        inner = r.inflate(-6, -6)
        pygame.draw.rect(surf, (66, 42, 24), inner)
        plank = (44, 26, 14)
        if horiz:
            for x in range(inner.left + 11, inner.right, 13):
                pygame.draw.line(surf, plank, (x, inner.top), (x, inner.bottom - 1), 2)
        else:
            for y in range(inner.top + 11, inner.bottom, 13):
                pygame.draw.line(surf, plank, (inner.left, y), (inner.right - 1, y), 2)
        for a, b in ((inner.topleft, inner.bottomright), (inner.bottomleft, inner.topright)):  # crossed chains
            n = 10
            for i in range(n + 1):
                x = a[0] + (b[0] - a[0]) * i / n
                y = a[1] + (b[1] - a[1]) * i / n
                pygame.draw.circle(surf, (40, 40, 46), (int(x), int(y)), 4)
                pygame.draw.circle(surf, (170, 172, 182) if i % 2 else (130, 132, 142), (int(x), int(y)), 3, 2)
        p = getattr(self, "player", None)
        has_key = p is not None and getattr(p, "keys", 0) > 0
        cx, cy = r.center
        if has_key:  # it can be opened: the padlock glows
            g = pygame.Surface((60, 60), pygame.SRCALPHA)
            pygame.draw.circle(g, (255, 220, 90, int(70 + 50 * math.sin(t * 5))), (30, 30), 26)
            surf.blit(g, (cx - 30, cy - 28))
        pygame.draw.arc(surf, (40, 36, 30), pygame.Rect(cx - 10, cy - 16, 20, 22), 0, math.pi, 6)  # shackle
        pygame.draw.arc(surf, (200, 200, 210), pygame.Rect(cx - 10, cy - 16, 20, 22), 0, math.pi, 4)
        body = pygame.Rect(0, 0, 26, 20)
        body.center = (cx, cy + 4)
        pygame.draw.rect(surf, (60, 40, 10), body.inflate(4, 4), border_radius=5)
        pygame.draw.rect(surf, (232, 186, 64), body, border_radius=4)
        pygame.draw.line(surf, (255, 230, 150), (body.left + 4, body.top + 3), (body.right - 5, body.top + 3), 2)
        pygame.draw.circle(surf, (30, 20, 8), (cx, cy + 2), 3)
        pygame.draw.rect(surf, (30, 20, 8), (cx - 1, cy + 3, 3, 6))
        if not has_key:
            # just past the room-type icon (it sits 44 px in from the door)
            lx, ly = {"N": (cx, cy + 82), "S": (cx, cy - 82), "W": (cx + 44, cy + 34), "E": (cx - 44, cy + 34)}[d]
            f = self.assets.font(20, True)
            img = f.render("NEED KEY", True, (255, 200, 120))
            bg = img.get_rect(center=(lx, ly)).inflate(10, 6)
            pygame.draw.rect(surf, (20, 12, 8), bg, border_radius=4)
            pygame.draw.rect(surf, (200, 150, 60), bg, 1, border_radius=4)
            surf.blit(img, img.get_rect(center=(lx, ly)))

    def draw_reward_icon(self, surf, tr, center, d):
        x, y = center
        if d == "N":
            y += 44
        elif d == "S":
            y -= 44
        elif d == "W":
            x += 44
        else:
            x -= 44
        kind = tr.kind
        icon_r = 17
        pygame.draw.circle(surf, (15, 12, 22), (x, y), icon_r + 3)
        if kind == "boss":
            pygame.draw.circle(surf, (200, 40, 40), (x, y), icon_r)
            draw_text(surf, self.assets.font(26, True), "!", (x, y), (255, 255, 255), "center")
            return
        if kind in SPECIAL_ICON:
            col = DOOR_COL[kind]
            ch = SPECIAL_ICON[kind]
            pygame.draw.circle(surf, col, (x, y), icon_r)
            draw_text(surf, self.assets.font(26, True), ch, (x, y), (20, 20, 20), "center", shadow=False)
            return
        rw = tr.reward
        if rw == "boon" and tr.god:
            img = self.assets.token(C.GODS[tr.god]["sprite"], 36)
            pygame.draw.circle(surf, C.GODS[tr.god]["color"], (x, y), icon_r + 1)
            surf.blit(img, img.get_rect(center=(x, y)))
            return
        col = {"gold": GOLD, "item": (200, 200, 200), "heal": (255, 90, 110), "essence": (190, 110, 255),
               "weapon": (120, 180, 255), "key": (230, 230, 240), "blank": (140, 200, 255)}.get(rw, (150, 150, 150))
        ch = {"gold": "$", "item": "I", "heal": "+", "essence": "E", "weapon": "G", "key": "K", "blank": "B"}.get(rw,
                                                                                                                  "?")
        pygame.draw.circle(surf, col, (x, y), icon_r)
        draw_text(surf, self.assets.font(24, True), ch, (x, y), (20, 20, 20), "center", shadow=False)

    def prebuild_next_room(self):
        """Build one neighbouring room's background per frame (from the 10th frame in a room), so walking through
        a door doesn't stall the frame that has to draw the new room."""
        f = self.final or self.final_view
        if f is not None and f.owns_room(self.room):
            return
        n = self.__dict__.get("_prebuild_n", 0) + 1 if getattr(self, "_prebuild_room", None) is self.room else 0
        self._prebuild_room, self._prebuild_n = self.room, n
        if n < 10:
            return
        rooms = getattr(self, "rooms", None) or {}
        for target in self.room.doors.values():
            r = rooms.get(tuple(target))
            if r is not None and r.bg is None:
                from .settings import set_room_size
                cur = getattr(self.room, "size", None)
                set_room_size(getattr(r, "size", None))
                try:
                    self.room_bg(r)
                finally:
                    set_room_size(cur)
                return

    def update_camera(self):
        """The camera follows your player (a teammate while you're dead) inside rooms bigger than the screen."""
        cam = self.__dict__.setdefault("cam", V())
        me = self.player
        if me is None or getattr(me, "dead", False):
            alive = [p for p in self.visible_players() if not getattr(p, "dead", False)]
            me = alive[0] if alive else me
        tgt = V(me.pos) if me is not None else V(ROOM.center)
        maxx = max(0, ROOM_OUTER.right - VIEW.right)
        maxy = max(0, ROOM_OUTER.bottom - VIEW.bottom)
        want = V(max(0, min(maxx, tgt.x - VIEW.centerx)), max(0, min(maxy, tgt.y - VIEW.centery)))
        if getattr(self, "_cam_room", None) is not self.room:  # a new room: no swoop across it
            self._cam_room = self.room
            cam.update(want)
        else:
            cam += (want - cam) * 0.18
        return cam

    def draw_world(self, surf, speaking=()):
        f = self.final or self.final_view
        if f is not None and not f.owns_room(self.room):
            f = None
        sx, sy = self.fx.offset()
        cam = self.update_camera()
        off = (sx - round(cam.x), sy - round(cam.y))  # world -> screen: the shake and the camera
        self.view_off = off
        self.prebuild_next_room()
        if f is not None:
            f.draw_arena(self, surf, off)
        else:
            surf.blit(self.room_bg(self.room), off)
        if f is None and self.floor_def.get("style") == "void":
            if getattr(self, "_voidfx", None) is None:
                from .voidart import VoidFX
                self._voidfx = VoidFX()
            self._voidfx.draw(self, surf, off)
        if self.floor_def.get("style") == "ballroom" and (f is None or getattr(f, "enraged", 1) <= 0):
            if getattr(self, "_ballfx", None) is None:
                from .ballroomart import BallroomFX
                self._ballfx = BallroomFX()
            self._ballfx.draw(self, surf, off)
        self.draw_doors(surf, off)
        for h in self.hazards:
            h.draw(surf, off)
        for mk in self.markers:
            pos, rad, t, col = mk
            pygame.draw.circle(surf, col, (int(pos.x + off[0]), int(pos.y + off[1])), int(rad), 2)
            pygame.draw.circle(surf, col, (int(pos.x + off[0]), int(pos.y + off[1])),
                               max(1, int(rad * (1 - t / 0.75))), 1)
        if f is not None:
            f.draw_under(surf, off)
        for pk in self.room.pickups:
            pk.draw(surf, off, self.assets)
        drawables = []
        from . import entities as _ent
        _ent.PRICE_FN = self.price  # price labels show what you actually pay (floor markup, bribes)
        for it in self.room.interactables:
            drawables.append((it.pos.y, 0, it))
        for e in self.enemies:
            drawables.append((e.pos.y, 1, e))
        for a in self.allies:
            drawables.append((a.pos.y, 2, a))
        for p in self.visible_players():
            if not p.dead:
                drawables.append((p.pos.y, 3, p))
        drawables.sort(key=lambda d: (d[0], d[1]))
        for _, _, obj in drawables:
            if f is not None and getattr(obj, "key", "") == "boss:ali_final":
                f.draw_boss(surf, obj, off, self.assets)
            else:
                obj.draw(surf, off, self.assets)
        if self.multiplayer:
            for p in self.visible_players():
                if not p.dead:
                    p.draw_tag(surf, off, self.assets, p.pid in speaking)
        for hl in self.heal_lines:
            pygame.draw.line(surf, (120, 255, 140), hl[0] + off, hl[1].pos + off, 3)
        for z in self.zaps:
            pts = [(pt.x + off[0] + random.uniform(-4, 4), pt.y + off[1] - 20 + random.uniform(-4, 4)) for pt in z[0]]
            if len(pts) > 1:
                pygame.draw.lines(surf, z[2], False, pts, 3)
                pygame.draw.lines(surf, (255, 255, 255), False, pts, 1)
        for sw in self.swings:
            draw_swing(surf, off, sw)
        for b in self.bullets:
            b.draw(surf, off)
        for bm in self.beams:
            bm.draw(surf, off)
        if f is not None:
            f.draw_over(surf, off, self.assets)
        self.fx.draw_world(surf, off)
        self.fx.draw_texts(surf, off)
        if f is not None:
            f.draw_overlay(self, surf)
        for it in self.room.interactables:
            if it.alive and hasattr(it, "draw_ui"):
                it.draw_ui(surf, self.assets)
        me = self.player
        if me is None or not me.alive or me.boon_choice:
            return
        it = self.nearest_interactable(me)
        if it is not None:
            txt = it.prompt(self, me)
            if txt:
                f = self.assets.font(24, True)
                pos = (it.pos.x + off[0], it.pos.y - 92 + off[1])  # world -> screen
                img = f.render(txt, True, (255, 255, 255))
                box = img.get_rect(center=pos).inflate(18, 10)
                box.clamp_ip(VIEW_INNER)
                pygame.draw.rect(surf, (15, 12, 22), box, border_radius=6)
                pygame.draw.rect(surf, (150, 130, 200), box, 2, border_radius=6)
                surf.blit(img, img.get_rect(center=box.center))
                if isinstance(it, Pedestal) and it.desc():
                    f2 = self.assets.font(21)
                    img2 = f2.render(it.desc(), True, (210, 205, 225))
                    box2 = img2.get_rect(midtop=(box.centerx, box.bottom + 2)).inflate(12, 6)
                    box2.clamp_ip(VIEW_INNER)
                    pygame.draw.rect(surf, (15, 12, 22), box2, border_radius=6)
                    surf.blit(img2, img2.get_rect(center=box2.center))
