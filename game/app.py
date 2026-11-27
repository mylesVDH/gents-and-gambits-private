import pygame
from .settings import W, H, FPS, TITLE
from .assets import Assets
from .sound import Sound
from .meta import Meta


class App:
    def __init__(self, meta_path=None):
        pygame.init()
        pygame.display.set_caption(TITLE)
        self.screen = pygame.display.set_mode((W, H), pygame.SCALED | pygame.RESIZABLE)
        pygame.mouse.set_visible(True)
        self.clock = pygame.time.Clock()
        self.assets = Assets()
        self.sound = Sound()
        self.meta = Meta(meta_path) if meta_path else Meta()
        from .scenes import TitleScene
        self.scene = TitleScene(self)
        self.running = True

    def set_scene(self, scene):
        self.scene = scene
        from .scenes import GameScene
        pygame.mouse.set_visible(not isinstance(scene, GameScene))

    def step(self, dt, events):
        for e in events:
            if e.type == pygame.QUIT:
                self.running = False
            else:
                self.scene.handle(e)
        self.scene.update(dt)
        self.scene.draw(self.screen)

    def run(self):
        while self.running:
            dt = min(1 / 30, self.clock.tick(FPS) / 1000)
            self.step(dt, pygame.event.get())
            pygame.display.flip()
        self.meta.save()
        pygame.quit()
