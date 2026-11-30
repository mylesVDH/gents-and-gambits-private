"""Controls: rebindable keys and mouse buttons (Settings > Controls), and game controllers.

A controller plays twin-stick: left stick moves, right stick aims (pushed all the way it also fires), RT fires.
In menus, on the upgrade choice, the pause menu and the map it drives the mouse cursor (left stick; A clicks,
B goes back), so every screen works without new menu code.

Bindings are saved in settings["keys"] as {action: [key names]}; only the changed actions are stored. Key names
are pygame's ("space", "left shift", "e") plus "mouse 1" (left), "mouse 2" (middle) and "mouse 3" (right).
"""
import math
import pygame

# (action, label, default bindings)
ACTIONS = [
    ("up", "Move up", ["w", "up"]),
    ("down", "Move down", ["s", "down"]),
    ("left", "Move left", ["a", "left"]),
    ("right", "Move right", ["d", "right"]),
    ("fire", "Shoot", ["mouse 1"]),
    ("special", "Special ability", ["mouse 3"]),
    ("dash", "Dash", ["space", "left shift"]),
    ("interact", "Interact / buy", ["e"]),
    ("active", "Use active item", ["q"]),
    ("blank", "Use a blank", ["f"]),
    ("reload", "Reload", ["r"]),
    ("map", "Map & upgrades", ["m"]),
    ("stats", "Map & stats (hold)", ["tab"]),
    ("focus", "Focus: slow, careful steps", ["left shift", "x"]),
    ("w1", "Weapon 1", ["1"]),
    ("w2", "Weapon 2", ["2"]),
    ("w3", "Weapon 3", ["3"]),
    ("w4", "Weapon 4", ["4"]),
]
DEFAULTS = {a: list(keys) for a, _, keys in ACTIONS}
LABELS = {a: label for a, label, _ in ACTIONS}
MOVE = ("up", "down", "left", "right")
# controller buttons for each action (shown in hints and on the controls screen)
PAD = {"fire": "RT", "special": "LB", "dash": "A", "interact": "X", "active": "Y", "blank": "B", "reload": "RB",
       "map": "BACK", "stats": "BACK", "focus": "LT", "up": "L-STICK", "down": "L-STICK", "left": "L-STICK",
       "right": "L-STICK", "w1": "D-PAD", "w2": "D-PAD", "w3": "D-PAD", "w4": "D-PAD"}
SHORT = {"mouse 1": "LMB", "mouse 2": "MMB", "mouse 3": "RMB", "left shift": "SHIFT", "right shift": "R-SHIFT",
         "left ctrl": "CTRL", "right ctrl": "R-CTRL", "left alt": "ALT", "right alt": "R-ALT", "space": "SPACE",
         "return": "ENTER", "up": "UP", "down": "DOWN", "left": "LEFT", "right": "RIGHT", "tab": "TAB"}
RESERVED = {"escape"}  # always pause / back
CURRENT = None   # the app's Controls and Pad (set by App), so the HUD can name the player's own keys
PAD_DEV = None


def start_room_lines():
    """The key guide painted on the first room's floor, with the player's own keys."""
    c = CURRENT or Controls({})

    def k(action, n=2):
        return "/".join(key_label(x) for x in c.binds(action)[:n]) or "-"
    return [f"{c.move_label()} move   MOUSE aim   {k('fire', 1)} shoot   {k('dash')} dash   {k('special', 1)} special   "
            f"{k('active', 1)} active   {k('interact', 1)} interact",
            f"{k('blank', 1)} blank   {k('reload', 1)} reload   {k('w1', 1)}-{k('w4', 1)} swap gun   WHEEL zoom   "
            f"{k('stats', 1)} map   ENTER chat   {key_label(str(c.settings.get('ptt_key', 'v')))} push-to-talk   ESC menu"]


def hud(action):
    """The key (or controller button) for an action, for the HUD."""
    c = CURRENT
    if c is None:
        return key_label(DEFAULTS[action][0])
    return c.label(action, PAD_DEV is not None and PAD_DEV.active)


def key_label(name):
    return SHORT.get(name, name.upper())


def mouse_name(button):
    return f"mouse {button}"


class Controls:
    def __init__(self, settings):
        self.settings = settings
        self.rebuild()

    def binds(self, action):
        b = (self.settings.get("keys") or {}).get(action)
        return list(b) if isinstance(b, list) else list(DEFAULTS.get(action, []))

    def rebuild(self):
        self.by_key, self.by_mouse = {}, {}
        for a in DEFAULTS:
            for name in self.binds(a):
                if name.startswith("mouse "):
                    try:
                        self.by_mouse.setdefault(int(name[6:]), []).append(a)
                    except ValueError:
                        pass
                else:
                    try:
                        code = pygame.key.key_code(name)
                    except (ValueError, pygame.error):
                        continue
                    self.by_key.setdefault(code, []).append(a)

    def actions_for_key(self, key):
        return self.by_key.get(key, [])

    def actions_for_mouse(self, button):
        return self.by_mouse.get(button, [])

    def held(self, action, keys, mouse):
        for name in self.binds(action):
            if name.startswith("mouse "):
                try:
                    i = int(name[6:]) - 1
                except ValueError:
                    continue
                if mouse is not None and 0 <= i < len(mouse) and mouse[i]:
                    return True
            elif keys is not None:
                try:
                    if keys[pygame.key.key_code(name)]:
                        return True
                except (ValueError, IndexError, pygame.error):
                    continue
        return False

    def label(self, action, pad=False):
        """How to do this action, for hints: "SPACE", "RMB", or the controller button."""
        if pad:
            return PAD.get(action, "?")
        b = self.binds(action)
        return key_label(b[0]) if b else "—"

    def move_label(self, pad=False):
        if pad:
            return "the left stick"
        return "".join(key_label(self.binds(a)[0]) if self.binds(a) else "" for a in ("up", "left", "down", "right"))

    def set(self, action, names):
        keys = dict(self.settings.get("keys") or {})  # a new dict: the defaults dict is shared
        if list(names) == DEFAULTS.get(action):
            keys.pop(action, None)
        else:
            keys[action] = list(names)
        self.settings["keys"] = keys
        self.rebuild()

    def bind(self, action, name, slot=0):
        """Put this key on the action (slot 0 = main, 1 = second key)."""
        b = self.binds(action)
        while len(b) <= slot:
            b.append("")
        b[slot] = name
        self.set(action, [x for x in b if x])

    def clear(self, action, slot):
        b = self.binds(action)
        if slot < len(b):
            b.pop(slot)
        self.set(action, b)

    def reset(self):
        self.settings["keys"] = {}
        self.rebuild()

    def conflicts(self, action):
        """Other actions that share one of this action's keys (focus and dash sharing SHIFT is on purpose)."""
        mine = set(self.binds(action))
        out = []
        for a in DEFAULTS:
            if a != action and mine & set(self.binds(a)) and {a, action} != {"dash", "focus"}:
                out.append(a)
        return out


# ===================================================================================== controllers
BUTTONS = {}  # SDL controller button -> our name
AXES = {}


def _consts():
    if BUTTONS:
        return
    g = pygame
    BUTTONS.update({g.CONTROLLER_BUTTON_A: "a", g.CONTROLLER_BUTTON_B: "b", g.CONTROLLER_BUTTON_X: "x",
                    g.CONTROLLER_BUTTON_Y: "y", g.CONTROLLER_BUTTON_LEFTSHOULDER: "lb",
                    g.CONTROLLER_BUTTON_RIGHTSHOULDER: "rb", g.CONTROLLER_BUTTON_BACK: "back",
                    g.CONTROLLER_BUTTON_START: "start", g.CONTROLLER_BUTTON_LEFTSTICK: "ls",
                    g.CONTROLLER_BUTTON_RIGHTSTICK: "rs", g.CONTROLLER_BUTTON_DPAD_UP: "up",
                    g.CONTROLLER_BUTTON_DPAD_DOWN: "down", g.CONTROLLER_BUTTON_DPAD_LEFT: "left",
                    g.CONTROLLER_BUTTON_DPAD_RIGHT: "right"})
    AXES.update(lx=g.CONTROLLER_AXIS_LEFTX, ly=g.CONTROLLER_AXIS_LEFTY, rx=g.CONTROLLER_AXIS_RIGHTX,
                ry=g.CONTROLLER_AXIS_RIGHTY, lt=g.CONTROLLER_AXIS_TRIGGERLEFT, rt=g.CONTROLLER_AXIS_TRIGGERRIGHT)


def _stick(x, y, dead=0.22):
    m = math.hypot(x, y)
    if m < dead:
        return 0.0, 0.0
    k = min(1.0, (m - dead) / (1 - dead)) / m
    return x * k, y * k


class Pad:
    """The first connected game controller (Xbox, PlayStation, Switch Pro... through SDL's controller mapping)."""

    def __init__(self):
        self.mod = None
        self.devs = {}
        self.down, self.prev = set(), set()
        self.ax = dict(lx=0.0, ly=0.0, rx=0.0, ry=0.0, lt=0.0, rt=0.0)
        self.active = False   # the controller is what the player used last (hints and the crosshair follow it)
        self.aim = (1.0, 0.0)  # the last right-stick direction
        self.cursor = None
        self.repeat = {}
        self._warp = None
        try:
            from pygame._sdl2 import controller
            controller.init()
            self.mod = controller
            _consts()
            for i in range(controller.get_count()):
                self.add(i)
        except Exception:  # no controller support in this pygame / SDL: keyboard and mouse only
            self.mod = None

    # ---------------------------------------------------------------- devices
    def add(self, index):
        if self.mod is None:
            return
        try:
            if not self.mod.is_controller(index):
                return
            c = self.mod.Controller(index)
            self.devs[c.id if hasattr(c, "id") else index] = c
        except Exception:
            pass

    def handle(self, e):
        """Device events (plugged in / out); also notices when the mouse or keyboard is used again."""
        if e.type == pygame.CONTROLLERDEVICEADDED:
            self.add(getattr(e, "device_index", 0))
        elif e.type == pygame.CONTROLLERDEVICEREMOVED:
            for k, c in list(self.devs.items()):
                try:
                    if not c.attached():
                        del self.devs[k]
                except Exception:
                    del self.devs[k]
            if not self.devs:
                self.active = False
        elif e.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
            self.active = False
        elif e.type == pygame.MOUSEMOTION and not getattr(e, "pad", False):
            w = self._warp  # moving the cursor ourselves makes a motion event too: that one doesn't count
            if w is not None and abs(e.pos[0] - w[0]) <= 3 and abs(e.pos[1] - w[1]) <= 3:
                return
            if abs(e.rel[0]) + abs(e.rel[1]) > 2:
                self.active = False

    @property
    def connected(self):
        return bool(self.devs)

    def poll(self):
        """Read the controller once per frame."""
        self.prev = self.down
        self.down = set()
        if not self.devs:
            for k in self.ax:
                self.ax[k] = 0.0
            return
        c = next(iter(self.devs.values()))
        try:
            for b, name in BUTTONS.items():
                if c.get_button(b):
                    self.down.add(name)
            raw = {k: c.get_axis(a) / 32767.0 for k, a in AXES.items()}
        except Exception:
            return
        self.ax["lx"], self.ax["ly"] = _stick(raw["lx"], raw["ly"])
        self.ax["rx"], self.ax["ry"] = _stick(raw["rx"], raw["ry"], 0.3)
        self.ax["lt"], self.ax["rt"] = max(0.0, raw["lt"]), max(0.0, raw["rt"])
        if self.ax["lt"] > 0.4:
            self.down.add("lt")
        if self.ax["rt"] > 0.4:
            self.down.add("rt")
        if self.down or any(abs(self.ax[k]) > 0.01 for k in ("lx", "ly", "rx", "ry")):
            self.active = True
        if abs(self.ax["rx"]) > 0.01 or abs(self.ax["ry"]) > 0.01:
            m = math.hypot(self.ax["rx"], self.ax["ry"])
            self.aim = (self.ax["rx"] / m, self.ax["ry"] / m)

    def pressed(self, name):
        return name in self.down and name not in self.prev

    def stick(self):
        return self.ax["lx"], self.ax["ly"]

    # ---------------------------------------------------------------- play
    def game_input(self):
        """Move vector, fire, focus and the actions pressed this frame (twin-stick)."""
        mx, my = self.ax["lx"], self.ax["ly"]
        if "left" in self.down or "right" in self.down or "up" in self.down or "down" in self.down:
            pass  # the d-pad switches weapons; it doesn't walk
        rmag = math.hypot(self.ax["rx"], self.ax["ry"])
        fire = "rt" in self.down or rmag > 0.85
        pressed = set()
        for btn, act in (("a", "dash"), ("lb", "special"), ("x", "interact"), ("y", "active"), ("b", "blank"),
                         ("rb", "reload")):
            if self.pressed(btn):
                pressed.add(act)
        if self.pressed("a"):
            pressed.add("strike")
        if self.pressed("left"):
            pressed.add("prev")
        if self.pressed("right"):
            pressed.add("next")
        return (mx, my), fire, "lt" in self.down, pressed

    # ---------------------------------------------------------------- menus: the stick is the mouse
    def menu_events(self, dt, size):
        """Synthetic mouse / key events: the left stick moves the cursor, A clicks, B / START is ESC, the right
        stick (or the d-pad) scrolls, and d-pad left / right / A also work the upgrade choice like the arrow keys."""
        out = []
        if not self.devs:
            return out
        x, y = self.stick()
        if self.cursor is None:
            self.cursor = list(pygame.mouse.get_pos())
        if abs(x) > 0 or abs(y) > 0:
            sp = 1100 * dt
            self.cursor[0] = max(0, min(size[0] - 1, self.cursor[0] + x * abs(x) * sp))
            self.cursor[1] = max(0, min(size[1] - 1, self.cursor[1] + y * abs(y) * sp))
            pos = (int(self.cursor[0]), int(self.cursor[1]))
            try:
                pygame.mouse.set_pos(pos)
                self._warp = pos
            except pygame.error:
                pass
            out.append(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0), pad=True))
        else:
            self.cursor = list(pygame.mouse.get_pos())
        pos = (int(self.cursor[0]), int(self.cursor[1]))
        if self.pressed("a"):
            out.append(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1, pad=True))
        if "a" in self.prev and "a" not in self.down:
            out.append(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1, pad=True))
        if self.pressed("b") or self.pressed("start"):
            out.append(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0, unicode="", scancode=0,
                                          pad=True))
        ry = self.ax["ry"]
        for name, dy in (("up", 1), ("down", -1)):
            if self.pressed(name):
                out.append(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=dy, flipped=False, pad=True))
        if abs(ry) > 0.3:
            self.repeat["ry"] = self.repeat.get("ry", 0) - dt
            if self.repeat["ry"] <= 0:
                self.repeat["ry"] = 0.08
                out.append(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=-1 if ry > 0 else 1, flipped=False,
                                              pad=True))
        for name, key in (("left", pygame.K_LEFT), ("right", pygame.K_RIGHT)):
            if self.pressed(name):
                out.append(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode="", scancode=0, pad=True))
        return out
