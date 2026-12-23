##
## requires pygext 0.9.1 or newer
##

import pygame
import os
import glob
from pygame.locals import *
from .engine import *
from math import cos, pi, sin
from random import uniform, choice, randint
## First we'll define some constants so we can
## easily alter any game parameters.
from .config import *





SELECTED_RESOLUTION = get_game_resolution()


## We'll subclass the Entity class for our Cloud objects
class Cloud(Entity):
    nubes = glob.glob(os.path.join(LINUX_GAME_PATH, 'images', 'stages', 'default', 'cloud*.png'))
    image = choice(nubes)
    layer = "weather_b"
    # Pools sorted by image width: small → background, large → foreground
    _pool_bg = []
    _pool_fg = []
    _pool_theme = None

    @classmethod
    def _build_pools(cls, theme):
        paths = glob.glob(os.path.join(LINUX_GAME_PATH, 'images', 'stages', theme, 'cloud*.png'))
        sized = []
        for p in paths:
            bmp = resources.get_bitmap(p, hotspot=None)
            if bmp:
                sized.append((bmp.width, p))
        sized.sort(key=lambda x: x[0])
        mid = max(1, len(sized) // 2)
        cls._pool_bg = [p for _, p in sized[:mid]]
        cls._pool_fg = [p for _, p in sized[mid:]]
        # Fallback: if one pool is empty, use all
        if not cls._pool_bg:
            cls._pool_bg = [p for _, p in sized]
        if not cls._pool_fg:
            cls._pool_fg = [p for _, p in sized]
        cls._pool_theme = theme

    def init(self, theme='default', capa="weather_b"):
        if Cloud._pool_theme != theme:
            Cloud._build_pools(theme)
        pool = Cloud._pool_bg if capa == 'weather_b' else Cloud._pool_fg
        self.shape = resources.get_bitmap(choice(pool), hotspot=None)
        if self.shape is not None:
            self._base_width = self.shape.width
            self._base_height = self.shape.height
            self._texture_dirty = True
        self.place(capa)
        speed = randint(15,60)
        d = choice((-1,1))
        self.ow = self.width # original width
        if capa=='weather_b':
            self.maxw = SELECTED_RESOLUTION[0]/3.0
            self.minw = SELECTED_RESOLUTION[0]/8.0
            self.recolocate(SELECTED_RESOLUTION[1]*3//2)
        else:
            self.maxw = SELECTED_RESOLUTION[0]/2.0
            self.minw = SELECTED_RESOLUTION[0]/6.0
            self.recolocate(-SELECTED_RESOLUTION[1])
        ## Save a reference to the movement action so we can alter it
        ## later on.
        self.do(Move(d*speed,0))
        #self.do(MoveDelta(d*SELECTED_RESOLUTION[0],0, secs= SELECTED_RESOLUTION[0]/speed, mode=RepeatMode))
        #self.move.add_velocity(self.move.vx*0.5, self.move.vy*0.5)

    def check_bounds(self, maxy=0):
        maxy = min(maxy, SELECTED_RESOLUTION[1])
        if self.right < 0:
            self.recolocate(maxy)
            self.left = SELECTED_RESOLUTION[0]
        elif self.left >= SELECTED_RESOLUTION[0]:
            self.recolocate(maxy)
            self.right = 0

    def recolocate(self, maxy=None):
        maxy = int(maxy) if maxy is not None else 0
        x = randint(0,SELECTED_RESOLUTION[0])
        if maxy <= 0:
            y = -randint(abs(maxy), abs(maxy*2))
        else:
            y = randint(0, maxy)
        self.set(x=x, y=y, alpha=randint(191, 230))

class Sky(Scene):

    def init(self, theme="default"):
        self.bg = Entity(os.path.join(LINUX_GAME_PATH, 'images','stages', theme, settings.aspect, 'tile.jpg'), hotspot=(0,0))

    def enter(self):

        pygame.event.set_grab(True)
        ## Create a static layer for the non-animated background.
        ## Entities on static layers can't be altered in any way,
        ## they are rendered more efficiently.
        self.new_static("bg")

        ## The actors layer contains the ship and bullets.
        self.new_layer("weather_b")

        self.new_layer("particles")

        ## Load the background.
        self.bg.set(x=0,y=0).place("bg")

        self.system = TestSystem()
        FireworkShow(self.system)

        ## Since the background image covers the whole screen, set
        ## the clear_color to None to save time in screen updates.
        screen.clear_color = None

        for x in range(10):
            Cloud()

    ## This callback is called by the director on every "realtick"
    ## aka. "engine tick". While frames are drawn as fast as possible,
    ## engine ticks happen at a constant time of FPS times per second.
    def realtick(self):
        self.check_bounds()

    def check_bounds(self):
        for e in self.get_layer("weather_b"):
            e.check_bounds()

    def handle_keydown(self, ev):
        if ev.key == K_ESCAPE:
            director.quit()


class TestSystem(BitmapParticleSystem):
    image = os.path.join(LINUX_GAME_PATH, 'images',"common","spark.png")
    layer = "particles"
    mutators = []
    blend_mode = pygame.BLENDMODE_ADD

class FireworkShow:
    """Rockets that climb behind the skyline, burst and fall.

    Runs on the reactor for *secs* seconds and closes with a salvo; it stops
    by itself, or when the scene changes.
    """

    COLORS = ((255, 82, 82), (120, 255, 110), (90, 180, 255), (255, 225, 80),
              (205, 120, 255), (110, 255, 245), (255, 165, 60),
              (255, 130, 200))
    SALVO, FINALE = 4, 14

    def __init__(self, system, secs=9.0):
        self.system = system
        self.secs = secs
        self.unit = SELECTED_RESOLUTION[1]/768.0
        self.time = 0.0
        self.next_launch = 0.0
        self.finale = False
        self.rockets = []           # [x, y, vx, vy, trail timer]
        for i in range(self.SALVO):
            self.launch()
        director.reactor.add(self)

    def tick(self, delta):
        self.time += delta
        if self.time < self.secs:
            if self.time >= self.next_launch:
                self.next_launch = self.time + uniform(0.12, 0.34)
                self.launch()
        elif not self.finale:
            self.finale = True
            for i in range(self.FINALE):
                self.launch()
        elif not self.rockets:
            director.reactor.remove(self)
        for rocket in list(self.rockets):
            self._fly(rocket, delta)

    def launch(self):
        W, H = SELECTED_RESOLUTION
        x = uniform(0.06, 0.94)*W
        apex = uniform(0.08, 0.5)*H
        gravity = 520*self.unit
        speed = (2*gravity*(H*0.95 - apex))**0.5
        self.rockets.append([x, H*0.95, uniform(-40, 40)*self.unit, -speed, 0.0])
        if not randint(0, 4):
            play_audio('silbido%s.ogg' % randint(0,1), 0.4)

    def _fly(self, rocket, delta):
        rocket[0] += rocket[2]*delta
        rocket[1] += rocket[3]*delta
        rocket[3] += 520*self.unit*delta
        rocket[4] += delta
        if rocket[4] > 0.02:
            rocket[4] = 0.0
            self._spark(rocket[0], rocket[1], uniform(-12, 12), 40, 0.5,
                        0.4, (255, 220, 150))
        if rocket[3] > -30*self.unit:
            self.rockets.remove(rocket)
            self.burst(rocket[0], rocket[1])

    def burst(self, x, y):
        play_audio('fireworks.ogg', 0.45)
        color = choice(self.COLORS)
        kind = randint(0, 4)
        size = uniform(0.8, 1.35)
        n = 80
        for i in range(n):
            angle = 2*pi*i/n
            if kind == 0:               # double ring, two colors
                speed = 330 if i % 2 else 200
                tint = color if i % 2 else choice(((255, 255, 255), color))
            elif kind == 1:             # five-pointed star
                speed = 190 + 170*abs(1 - (i*10.0/n) % 2)
                tint = color
            else:                       # sphere
                speed = 340*uniform(0, 1)**0.5
                tint = color if randint(0, 4) else (255, 255, 255)
            speed *= size
            self._spark(x, y, cos(angle)*speed, sin(angle)*speed,
                        uniform(1.2, 1.9), uniform(0.5, 0.8), tint, 1.5)
        self._spark(x, y, 0, 0, 0.3, 9*size, color)

    def _spark(self, x, y, vx, vy, life, scale, color, drag=0.0):
        p = Particle()
        p.x, p.y = x, y
        p.vx, p.vy = vx*self.unit, vy*self.unit
        p.life = life
        p.fade_time = life*0.6
        p.scale = scale*self.unit
        p.scale_delta = -p.scale*0.35/life
        p.color = color
        p.drag = drag
        p.gravity = 90*self.unit if drag else 0.0
        p.shape = self.system.shape
        self.system._add_particle(p)


if __name__ == "__main__":
    screen.init(SELECTED_RESOLUTION, title="Weather layer")
    #director.ticker = Ticker(60)
    #director.ticker.tick()
    #director.reactor.add(director.ticker)
    #set_ticker(director.ticker, 60)
    director.run(Sky)
    print("ticks per sec", director.ticks/director.secs)
    print("realticks per sec", director.realticks/director.secs)
    print("desired ticks per sec", director.ticker.resolution)
    print("accurace ticks %d%%" % ((director.realticks*100)/(director.secs*director.ticker.resolution)))
