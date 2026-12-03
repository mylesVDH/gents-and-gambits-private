"""World: state + rendering shared by the host simulation (Run) and network clients (ClientWorld)."""
import math
import random
import pygame
from .settings import VIEW, VIEW_INNER, world_size, ROOM, ROOM_OUTER, W, H, GOLD

SHOW_HITBOXES = False      # Settings > Game "Hitboxes": enemies' bodies and enemy bullets (set by App.apply_settings)
SHOW_PLAYER_HITBOX = False  # Settings > Game "Player hitbox": where a bullet hits you
from .util import V, draw_text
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
        self.zoom = 1.0          # the map view's zoom (this machine only): the wheel sets zoom_t, zoom eases to it
        self.zoom_t = 1.0
        self.view_zoom = 1.0     # the zoom the last frame was drawn at (mouse -> world)
        self.sight = None        # bytearray over the map's tiles: what your player sees right now
        self._sight_t = 0.0
        self._sight_ver = 0
        self.drawn_enemies = []

    @property
    def sub(self):
        """Old saves and the results screen keep a 'sub' field: it is the Boss Keys held now (subfloors are gone)."""
        return min(2, getattr(self, "boss_keys", 0))

    @sub.setter
    def sub(self, v):
        pass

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
        return f"F{self.floor_idx + 1}"

    def portal_label(self):
        """Where the exit's stairs lead."""
        if self.is_final_floor():
            return "Face Ali Shalileh"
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

    # ------------------------------------------------------------- the floor map, drawn in chunks
    CHUNK_PX = 320  # = tilemap.CHUNK tiles

    def chunk_surface(self, cx, cy):
        """The floor art of one 320 px chunk of the map (built once, kept in a small cache)."""
        from . import tilemap as T
        cache = self.__dict__.setdefault("_chunks", {})
        lv = self.level
        if cache.get("_level") is not lv:
            cache.clear()
            cache["_level"] = lv
        dirty = getattr(lv, "dirty", None)
        if dirty:
            for k in list(dirty):
                cache.pop(k, None)
            dirty.clear()
        key = (cx, cy)
        got = cache.get(key)
        if got is not None:
            cache[key] = cache.pop(key)  # most recently used goes last
            return got
        from . import floorart
        s = floorart.draw_chunk(self, lv, cx, cy, self.CHUNK_PX)
        cache[key] = s
        if len(cache) > 120:  # forget the least recently drawn (a zoomed-out view shows ~60 chunks; ~400 KB each)
            for k in list(cache)[1:len(cache) - 90]:
                if k != "_level":
                    cache.pop(k, None)
        return s

    def draw_floor(self, surf, off):
        surf.fill((10, 8, 16), VIEW)
        cp = self.CHUNK_PX
        x0, y0 = int(-off[0]) // cp - 1, int(-off[1]) // cp - 1
        x1, y1 = int(-off[0] + surf.get_width()) // cp + 1, int(-off[1] + surf.get_height()) // cp + 1
        built = 0
        cache = self.__dict__.get("_chunks", {})
        for cy in range(max(0, y0), y1 + 1):
            for cx in range(max(0, x0), x1 + 1):
                if (cx, cy) not in cache or cache.get("_level") is not self.level:
                    built += 1
                surf.blit(self.chunk_surface(cx, cy), (cx * cp + off[0], cy * cp + off[1]))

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
        col = {"gold": GOLD, "item": (200, 200, 200), "heal": (255, 90, 110), "essence": (190, 110, 255),
               "weapon": (120, 180, 255), "key": (230, 230, 240), "blank": (140, 200, 255)}.get(rw, (150, 150, 150))
        ch = {"gold": "$", "item": "I", "heal": "+", "essence": "E", "weapon": "G", "key": "K", "blank": "B"}.get(rw,
                                                                                                                  "?")
        pygame.draw.circle(surf, col, (x, y), icon_r)
        draw_text(surf, self.assets.font(24, True), ch, (x, y), (20, 20, 20), "center", shadow=False)

    def watched(self, p, i=0):
        """Who p's camera and sight follow: p itself, or - while p is knocked down or dead in co-op - the i-th teammate
        still standing (spectating; clicks cycle i). With nobody standing, a dead player watches anyone alive."""
        if p is None or not (getattr(p, "downed", False) or getattr(p, "dead", False)):
            return p
        up = [q for q in self.players if q is not p and not getattr(q, "dead", False) and not getattr(q, "downed", False)]
        if up:
            return up[i % len(up)]
        if getattr(p, "dead", False):
            alive = [q for q in self.players if not getattr(q, "dead", False)]
            return alive[0] if alive else p
        return p

    def spectating(self):
        """The teammate this machine is watching while its player is down (None: watching yourself)."""
        w = self.watched(self.player, getattr(self, "spec_i", 0))
        return None if w is self.player else w

    def draw_hitboxes(self, surf, off, vis):
        """What actually hits: an enemy's body hurts within its radius plus yours; an enemy bullet hits you when its
        circle (its size) touches your hit circle (3/4 of your radius, a little above your feet: run.py)."""
        ox, oy = off
        if SHOW_HITBOXES:
            for e in self.enemies:
                if not e.dead and vis(e.pos):
                    pygame.draw.circle(surf, (255, 70, 70), (int(e.pos.x + ox), int(e.pos.y + oy)), max(2, int(e.radius)), 1)
            for b in self.bullets:
                if b.owner == "enemy" and vis(b.pos):
                    pygame.draw.circle(surf, (255, 255, 90), (int(b.pos.x + ox), int(b.pos.y + oy)), max(1, int(b.size)), 1)
        if SHOW_PLAYER_HITBOX:
            me = self.player
            if me is not None and not getattr(me, "dead", False) and not getattr(me, "downed", False):
                c = (int(me.pos.x + ox), int(me.pos.y - 14 + oy))
                r = max(2, int(me.radius * 0.75))
                pygame.draw.circle(surf, (0, 0, 0), c, r + 2, 2)
                pygame.draw.circle(surf, (120, 255, 255), c, r, 2)
                pygame.draw.circle(surf, (255, 255, 255), c, 2)

    def update_camera(self):
        """The camera follows your player (a teammate you spectate while you're down) inside rooms bigger than the
        screen."""
        cam = self.__dict__.setdefault("cam", V())
        me = self.watched(self.player, getattr(self, "spec_i", 0))
        tgt = V(me.pos) if me is not None else V(ROOM.center)
        minx, miny = ROOM_OUTER.left - VIEW.left, ROOM_OUTER.top - VIEW.top
        maxx = max(minx, ROOM_OUTER.right - VIEW.right)
        maxy = max(miny, ROOM_OUTER.bottom - VIEW.bottom)
        want = V(max(minx, min(maxx, tgt.x - VIEW.centerx)), max(miny, min(maxy, tgt.y - VIEW.centery)))
        snd = getattr(self, "sound", None)
        if snd is not None:  # sounds pan and fade round the player you follow, in screen widths at this zoom
            snd.ear = (tgt.x, tgt.y, W / max(0.1, getattr(self, "view_zoom", 1.0)))
        if getattr(self, "_cam_room", None) is not self.room:  # a new room: no swoop across it
            self._cam_room = self.room
            cam.update(want)
        else:
            cam += (want - cam) * 0.18
        return cam

    # ------------------------------------------------------------- zoom, sight
    ZOOM_MIN, ZOOM_MAX, ZOOM_STEP = 0.6, 1.4, 0.1

    def zoom_floor(self):
        """How far out you may zoom: until the room you are in (the last room, in a hall) fills the view - never
        past ZOOM_MIN. A locked arena counts as the room."""
        lv = getattr(self, "level", None)
        me = self.player
        if lv is None or me is None:
            return self.ZOOM_MIN
        z = getattr(self, "arena", None) or lv.zone_at(me.pos)
        if z is not None and z.kind != "hall":
            self._zoom_room = z
        z = getattr(self, "_zoom_room", None)
        if z is None:
            return self.ZOOM_MIN
        fit = max(VIEW.w / (z.rect.w + 160), VIEW.h / (z.rect.h + 160))
        return round(max(self.ZOOM_MIN, min(1.0, fit)), 3)

    def wheel_zoom(self, dy):
        """The mouse wheel in play: up zooms in, down zooms out (no further than the room fills the view)."""
        want = self.zoom_t + self.ZOOM_STEP * (1 if dy > 0 else -1)
        self.zoom_t = round(max(self.ZOOM_MIN, min(self.ZOOM_MAX, want)), 2)

    def screen_to_world(self, pos):
        cam = getattr(self, "cam", None) or V()
        return V(pos) / max(0.1, self.view_zoom) + cam

    def world_to_screen(self, pos):
        cam = getattr(self, "cam", None) or V()
        return (V(pos) - cam) * self.view_zoom

    def on_map(self):
        return getattr(self, "level", None) is not None and type(self.room).__name__ == "Level"

    def update_sight(self, force=False):
        """What this machine's player sees (rebuilt ~7x a second): drives the fog and who gets drawn."""
        if not self.on_map():
            self.sight = None
            return
        now = pygame.time.get_ticks() / 1000
        if not force and self.sight is not None and len(self.sight) == len(self.level.grid) and now - self._sight_t < 0.15:
            return
        me = self.watched(self.player, getattr(self, "spec_i", 0))  # spectating while down: the teammate's sight
        if me is None:
            return
        self._sight_t = now
        vis = bytearray(len(self.level.grid))
        for i in self.level.look(me.pos):
            vis[i] = 1
        self.sight = vis
        self._sight_ver += 1

    def in_sight(self, pos):
        sg = self.sight
        if sg is None:
            return True
        return bool(sg[self.level.tile_index(pos)])

    def draw_fog(self, surf, off):
        """Never-seen tiles black, seen ones out of sight dimmed; soft edges (a tile-sized image, smoothed up)."""
        if self.sight is None:
            return
        from .tilemap import TILE
        lv = self.level
        sw, sh = surf.get_size()
        x0, y0 = int(-off[0]) // TILE - 1, int(-off[1]) // TILE - 1
        x1, y1 = int(-off[0] + sw) // TILE + 1, int(-off[1] + sh) // TILE + 1
        c = self.__dict__.get("_fog")
        if c is None or c[0] != self._sight_ver or not (c[1] <= x0 and c[2] <= y0 and x1 <= c[3] and y1 <= c[4])                 or c[6] is not lv:
            px0, py0, px1, py1 = x0 - 4, y0 - 4, x1 + 4, y1 + 4
            nx, ny = px1 - px0, py1 - py0
            buf = bytearray(nx * ny * 4)
            sight, seen, w, h = self.sight, lv.seen, lv.w, lv.h
            j = 3
            for ty in range(py0, py1):
                inside_y = 0 <= ty < h
                row = ty * w
                for tx in range(px0, px1):
                    if inside_y and 0 <= tx < w:
                        i = row + tx
                        buf[j] = 0 if sight[i] else (150 if seen[i] else 255)
                    else:
                        buf[j] = 255
                    j += 4
            small = pygame.image.frombuffer(bytes(buf), (nx, ny), "RGBA")
            big = pygame.transform.smoothscale(small, (nx * TILE, ny * TILE))
            if pygame.display.get_surface() is not None:
                big = big.convert_alpha()  # the screen's format: blitting it every frame stays cheap
            c = self._fog = (self._sight_ver, px0, py0, px1, py1, big, lv)
        surf.blit(c[5], (c[1] * TILE + off[0], c[2] * TILE + off[1]))

    def exit_label(self, zone):
        if self.is_final_floor():
            where = "Ali Shalileh"
        else:
            where = C.FLOORS[min(len(C.FLOORS) - 1, self.floor_idx + 1)]["name"]
        keys = min(3, getattr(self, "boss_keys", 0))
        return f"EXIT · Boss Keys {keys}/3" if not zone.gate_open else f"EXIT · to {where}"

    def draw_map_labels(self, surf, off):
        """Over the map: the exit's sign (Boss Keys n/3), a lock on the treasure gate."""
        lv = self.level
        if self.floor_idx == 0 and self.loop == 0 and lv.zones:  # the key guide on the very first room's floor
            st = lv.zones[0]
            fg = self.assets.font(24)
            from .controls import start_room_lines
            col = tuple(min(255, c + 40) for c in self.floor_def["floor"])
            for i, line in enumerate(start_room_lines()):
                img = fg.render(line, True, col)
                surf.blit(img, img.get_rect(center=(st.rect.centerx + off[0], st.rect.bottom - 70 + i * 26 + off[1])))
        f = self.assets.font(20, True)
        for z in lv.zones:
            if not z.gates or not z.seen:
                continue
            if z.kind == "exit":
                txt = self.exit_label(z)
                c = V(z.rect.center) if z.gate_open else self.gate_center(z)
                img = f.render(txt, True, GOLD if z.gate_open else (255, 210, 150))
                box = img.get_rect(center=(c.x + off[0], c.y + off[1] - (110 if z.gate_open else 46))).inflate(14, 8)
                pygame.draw.rect(surf, (15, 12, 22), box, border_radius=5)
                pygame.draw.rect(surf, GOLD, box, 2, border_radius=5)
                surf.blit(img, img.get_rect(center=box.center))
            elif z.key_gate and not z.gate_open:
                c = self.gate_center(z)
                r = pygame.Rect(0, 0, 44, 44)
                r.center = (int(c.x + off[0]), int(c.y + off[1]))
                self.draw_locked_door(surf, r, "N")

    def gate_center(self, z):
        from .tilemap import TILE
        return V(sum(x for x, _ in z.gates) / len(z.gates) * TILE + TILE / 2,
                 sum(y for _, y in z.gates) / len(z.gates) * TILE + TILE / 2)

    def draw_world(self, surf, speaking=()):
        """The world view, zoomed: drawn at 1/zoom size, scaled to the screen (one screen in the boss finales)."""
        f = self.final or self.final_view
        now = pygame.time.get_ticks() / 1000
        dt = max(0.0, min(0.1, now - getattr(self, "_zoom_clock", now)))
        self._zoom_clock = now
        goal = max(self.zoom_t, self.zoom_floor())  # a small room caps how far out the view goes
        self.zoom += (goal - self.zoom) * (1 - math.exp(-7.0 * dt))  # eased over ~0.4 s, the same at any frame rate
        if abs(self.zoom - goal) < 0.002:
            self.zoom = goal
        z = self.zoom if (f is None and self.on_map()) else 1.0
        if abs(z - 1.0) < 0.01:
            self.view_zoom = 1.0
            self._draw_world(surf, speaking)
            return
        size = (int(W / z), int(H / z))
        tmp = self.__dict__.get("_ztmp")
        if tmp is None or tmp.get_size() != size:
            tmp = self._ztmp = pygame.Surface(size)
        keep = VIEW.copy(), VIEW_INNER.copy()
        VIEW.update(int(VIEW.x / z), int(VIEW.y / z), int(VIEW.w / z), int(VIEW.h / z))
        VIEW_INNER.update(int(VIEW_INNER.x / z), int(VIEW_INNER.y / z), int(VIEW_INNER.w / z), int(VIEW_INNER.h / z))
        try:
            self._draw_world(tmp, speaking)
        finally:
            VIEW.update(keep[0])
            VIEW_INNER.update(keep[1])
        surf.blit(pygame.transform.smoothscale(tmp, (W, H)), (0, 0))
        self.view_zoom = W / size[0]

    def _draw_world(self, surf, speaking=()):
        f = self.final or self.final_view
        if f is not None and not f.owns_room(self.room):
            f = None
        sx, sy = self.fx.offset()
        cam = self.update_camera()
        off = (sx - round(cam.x), sy - round(cam.y))  # world -> screen: the shake and the camera
        self.view_off = off
        if f is not None:
            f.draw_arena(self, surf, off)
        elif self.on_map():
            self.update_sight()
            self.draw_floor(surf, off)
        else:
            self.sight = None
            surf.blit(self.room_bg(self.room), off)
        vis = self.in_sight
        self.fx.draw_marks(surf, off, vis)  # lasers' burn marks on the walls (under everything else)
        if f is None and self.floor_def.get("style") == "void" and not self.on_map():  # one-screen ambience
            if getattr(self, "_voidfx", None) is None:
                from .voidart import VoidFX
                self._voidfx = VoidFX()
            self._voidfx.draw(self, surf, off)
        if self.floor_def.get("style") == "ballroom" and not self.on_map() and (f is None or getattr(f, "enraged", 1) <= 0):
            if getattr(self, "_ballfx", None) is None:
                from .ballroomart import BallroomFX
                self._ballfx = BallroomFX()
            self._ballfx.draw(self, surf, off)
        for h in self.hazards:
            if vis(h.pos):
                h.draw(surf, off)
        for mk in self.markers:
            pos, rad, t, col = mk
            pygame.draw.circle(surf, col, (int(pos.x + off[0]), int(pos.y + off[1])), int(rad), 2)
            pygame.draw.circle(surf, col, (int(pos.x + off[0]), int(pos.y + off[1])),
                               max(1, int(rad * (1 - t / 0.75))), 1)
        if f is not None:
            f.draw_under(surf, off)
        for pk in self.room.pickups:
            if vis(pk.pos):
                pk.draw(surf, off, self.assets)
        drawables = []
        from . import entities as _ent
        _ent.PRICE_FN = self.price  # price labels show what you actually pay (floor markup, bribes)
        seen = self.level.seen if self.sight is not None else None
        for it in self.room.interactables:
            if seen is None or seen[self.level.tile_index(it.pos)]:
                drawables.append((it.pos.y, 0, it))
        self.drawn_enemies = []
        for e in self.enemies:
            if vis(e.pos):  # nothing is drawn where you can't see (behind walls, in other rooms)
                drawables.append((e.pos.y, 1, e))
                self.drawn_enemies.append(e)
        for a in self.allies:
            drawables.append((a.pos.y, 2, a))
        for p in self.visible_players():
            if not p.dead:
                drawables.append((p.pos.y, 3, p))
                # a melee player whose swing is on screen: the swing draws the blade (no second one in the hand)
                p.swinging = any(abs(sw[0] - p.pos.x) < 90 and abs(sw[1] - p.pos.y) < 90 for sw in self.swings)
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
            if vis(b.pos):
                b.draw(surf, off)
        _ent.draw_beams(surf, off, self.beams)  # (their glows on one shared layer)
        if SHOW_HITBOXES or SHOW_PLAYER_HITBOX:
            self.draw_hitboxes(surf, off, vis)
        if f is not None:
            f.draw_over(surf, off, self.assets)
        self.fx.draw_world(surf, off)
        self.fx.draw_texts(surf, off)
        if f is None:  # global events: Lights Out / Blackout (draws nothing with the lights on)
            from .events import draw_lights_out
            draw_lights_out(self, surf, off)
        if self.sight is not None:
            self.draw_fog(surf, off)
            self.draw_map_labels(surf, off)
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
            from . import events as EV
            if txt and type(it).__name__ in EV.POWERLESS and EV.powered_off(self):
                txt = "The power is out."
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
