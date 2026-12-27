# A port of the Brython's Turtle module to Basthon by Romain Casati
# under the GPLv3 License.
#
# A revised version of CPython's turtle module written for Brython
#

# Note: This version is not intended to be used in interactive mode,
# nor use help() to look up methods/functions definitions. The docstrings
# have thus been shortened considerably as compared with the CPython's version.
#
# All public methods/functions of the CPython version should exist, if only
# to print out a warning that they are not implemented. The intent is to make
# it easier to "port" any existing turtle program from CPython to the browser.
#
# Navigation uses CPython-compatible vectors. SVG animation separately keeps
# an unwrapped angle: a turn from 350 to 370 degrees must not become a turn
# from 350 to 10 degrees. Turtle._old_heading retains this animation state;
# rotations advance it by the requested signed angle, including full turns.
#
# Vec2D and navigation methods below are adapted from CPython's turtle.py:
#
# Copyright (C) 2006 - 2010  Gregor Lingl
# email: glingl@aon.at
#
# This software is provided 'as-is', without any express or implied
# warranty.  In no event will the authors be held liable for any damages
# arising from the use of this software.
#
# Permission is granted to anyone to use this software for any purpose,
# including commercial applications, and to alter it and redistribute it
# freely, subject to the following restrictions:
#
# 1. The origin of this software must not be misrepresented; you must not
#    claim that you wrote the original software. If you use this software
#    in a product, an acknowledgment in the product documentation would be
#    appreciated but is not required.
# 2. Altered source versions must be plainly marked as such, and must not be
#    misrepresented as being the original software.
# 3. This notice may not be removed or altered from any source distribution.


import inspect
import math
import sys
import warnings
from copy import copy
from uuid import uuid4

from . import _notebook, _pyodide, _standalone
from . import svg as SVG


def appendTo(root, node):
    root.appendChild(node)


def _duration_milliseconds(duration):
    """Convert the existing SVG duration representation for the live client."""
    value = str(duration).strip()
    if value.endswith("ms"):
        return max(0.0, float(value[:-2]))
    if value.endswith("s"):
        return max(0.0, float(value[:-1]) * 1000)
    return max(0.0, float(value) * 1000)


# Even though it is a private object, use the same name for the configuration
# dict as the CPython's module.


# Commented out configuration items are those found on the CPython version
def _default_cfg():
    return {
        # "width" : 0.5,               # Screen
        # "height" : 0.75,
        "canvwidth": 640,
        "canvheight": 480,
        # "leftright": None,
        # "topbottom": None,
        "mode": "standard",
        # "colormode": 1.0,
        # "delay": 10,
        # "undobuffersize": 1000,
        "shape": "turtle",
        "pencolor": "black",
        "fillcolor": "black",
        # "resizemode" : "noresize",
        "visible": True,
        # "language": "english",        # docstrings
        # "exampleturtle": "turtle",
        # "examplescreen": "screen",
        # "title": "Python Turtle Graphics",
        # "using_IDLE": False
        # Below are configuration items specific to this version
        "min_duration": "1ms",
    }


_CFG = _default_cfg()


# Tk accepts the X11 color names used by turtledemo.peace, while browsers only
# recognize the CSS color set. Keep turtle's public color state unchanged and
# translate these names only when serializing a color for SVG or the live page.
_TK_COLORS = {
    "red3": "#cd0000",
    "orange": "#ffa500",
    "yellow": "#ffff00",
    "seagreen4": "#2e8b57",
    "orchid4": "#8b4789",
    "royalblue1": "#4876ff",
    "dodgerblue4": "#104e8b",
    "white": "#ffffff",
}


def _browser_color(color):
    if isinstance(color, str):
        return _TK_COLORS.get(color.lower(), color)
    return color


def _colorstr(color, colormode=1.0):
    """Return a browser color string for an RGB sequence."""
    if isinstance(color, tuple) and len(color) == 1:
        color = color[0]
    if isinstance(color, str):
        return color
    try:
        r, g, b = color
    except (TypeError, ValueError) as error:
        raise TurtleGraphicsError("bad color arguments: %s" % str(color)) from error
    if colormode == 1.0:
        try:
            r, g, b = [round(255.0 * component) for component in (r, g, b)]
        except (TypeError, ValueError) as error:
            raise TurtleGraphicsError("bad color arguments: %s" % str(color)) from error
    if not all(0 <= component <= 255 for component in (r, g, b)):
        raise TurtleGraphicsError("bad color sequence: %s" % str(color))
    return "#%02x%02x%02x" % (r, g, b)


def set_defaults(**params):
    """Allows to override defaults."""
    _CFG.update(**params)
    Screen().reset()


class Vec2D(tuple):
    """An immutable two-dimensional vector, compatible with CPython turtle."""

    def __new__(cls, x, y):
        return tuple.__new__(cls, (x, y))

    def __add__(self, other):
        return Vec2D(self[0] + other[0], self[1] + other[1])

    def __mul__(self, other):
        if isinstance(other, Vec2D):
            return self[0] * other[0] + self[1] * other[1]
        return Vec2D(self[0] * other, self[1] * other)

    def __rmul__(self, other):
        if isinstance(other, int) or isinstance(other, float):
            return Vec2D(self[0] * other, self[1] * other)
        return NotImplemented

    def __sub__(self, other):
        return Vec2D(self[0] - other[0], self[1] - other[1])

    def __neg__(self):
        return Vec2D(-self[0], -self[1])

    def __abs__(self):
        return math.hypot(*self)

    def rotate(self, angle):
        """Return a vector rotated counterclockwise by angle degrees."""
        perp = Vec2D(-self[1], self[0])
        angle = math.radians(angle)
        c, s = math.cos(angle), math.sin(angle)
        return Vec2D(self[0] * c + perp[0] * s, self[1] * c + perp[1] * s)

    def __getnewargs__(self):
        return (self[0], self[1])

    def __repr__(self):
        return "(%.2f,%.2f)" % self


def create_circle(r):
    """Creates a circle of radius r centered at the origin"""
    circle = SVG.circle(x=0, y=0, r=r, stroke="black", fill="black")
    circle.setAttribute("stroke-width", 1)
    return circle


def create_polygon(points):
    """Creates a polygon using the points provided"""
    points = " ".join(",".join(map(str, p)) for p in points)
    polygon = SVG.polygon(points=points, stroke="black", fill="black")
    polygon.setAttribute("stroke-width", 1)
    return polygon


def create_rectangle(width=2, height=2, rx=None, ry=None):
    """Creates a rectangle centered at the origin. rx and ry can be
    used to have rounded corners"""
    rectangle = SVG.rect(
        x=-width / 2,
        y=-height / 2,
        width=width,
        height=height,
        stroke="black",
        fill="black",
    )
    rectangle.setAttribute("stroke-width", 1)
    if rx is not None:
        rectangle.setAttribute("rx", rx)
    if ry is not None:
        rectangle.setAttribute("ry", ry)
    return rectangle


def create_square(size=2, r=None):
    """Creates a square centered at the origin. rx and ry can be
    used to have rounded corners"""
    return create_rectangle(width=size, height=size, rx=r, ry=r)


class TurtleGraphicsError(Exception):
    """Some TurtleGraphics Error"""

    pass


class Singleton(type):
    _instances = {}

    def __call__(cls, *args, **kwargs):
        if cls not in cls._instances:
            cls._instances[cls] = super(Singleton, cls).__call__(*args, **kwargs)
        return cls._instances[cls]


class Screen(metaclass=Singleton):
    def __init__(self):
        self._standalone_session = None
        self._live_initialized = False
        self._missing_extra_warned = set()
        self._live_event_handlers = {}
        self.shapes = {
            "arrow": (create_polygon, ((-10, 0), (10, 0), (0, 10))),
            "turtle": (
                create_polygon,
                (
                    (0, 16),
                    (-2, 14),
                    (-1, 10),
                    (-4, 7),
                    (-7, 9),
                    (-9, 8),
                    (-6, 5),
                    (-7, 1),
                    (-5, -3),
                    (-8, -6),
                    (-6, -8),
                    (-4, -5),
                    (0, -7),
                    (4, -5),
                    (6, -8),
                    (8, -6),
                    (5, -3),
                    (7, 1),
                    (6, 5),
                    (9, 8),
                    (7, 9),
                    (4, 7),
                    (1, 10),
                    (2, 14),
                ),
            ),
            "classic": (create_polygon, ((0, 0), (-5, -9), (0, -7), (5, -9))),
            "triangle": (create_polygon, ((10, -5.77), (0, 11.55), (-10, -5.77))),
            "square": (create_square, 20),
            "circle": (create_circle, 10),
        }
        self._colormode = 1.0
        self._delayvalue = 0
        self._animate = not _notebook.uses_svg_renderer()
        self._old_svg_scene = None
        self.reset()

    def animation(self, onoff):
        onoff = onoff.lower()
        if onoff == "on":
            if _notebook.uses_svg_renderer():
                raise ValueError(
                    "The SVG notebook renderer does not support animation."
                )
            self._animate = True
        elif onoff == "off":
            self._animate = False
        else:
            raise ValueError("Supported values are only 'on' and 'off'.")

    def _repr_svg_(self):
        return str(self._old_svg_scene)

    def svg(self):
        return self._repr_svg_()

    def save(self, file):
        """Save SVG to a file.
        file can be a file descriptor or a filename.
        If file is a file descriptor, it should be open in text mode.
        """
        if self._old_svg_scene is None:
            raise RuntimeError("No turtle scene ended! You should call 'done' first.")
        html = self.svg()
        if isinstance(file, str):
            with open(file, "w") as f:
                f.write(html)
        else:
            # file should be a file descriptor
            file.write(html)

    def animation_frame_id(self, index):
        return "af_{}_{}".format(self.svg_id, index)

    def _live_init_command(self):
        return {
            "type": "init",
            "width": self.width,
            "height": self.height,
            "translate": list(self.translate_canvas),
            "background": _browser_color(self.background_color),
        }

    def _svg_snapshot(self):
        """Include current turtles without finalizing or modifying the scene."""
        scene = copy(self.svg_scene)
        turtles = copy(self.turtle_canvas)
        turtles._children = list(turtles._children)
        for pen in self._turtles:
            if pen.svg not in turtles._children:
                turtles.appendChild(pen.svg)
        scene._children = [
            turtles if child is self.turtle_canvas else child
            for child in scene._children
            if child is not self._timing_anim
        ]
        return str(scene)

    def _emit_live(self, command):
        """Send one semantic operation to the optional live renderer."""
        if self._standalone_session is None:
            self._standalone_session = _notebook.create_session(
                svg_snapshot=self._svg_snapshot
            )
            if self._standalone_session is None:
                if _notebook.is_notebook():
                    self._warn_missing_extra("notebook", "Live notebook rendering")
                    return
                self._standalone_session = _pyodide.create_session()
            if self._standalone_session is None and sys.platform not in {
                "emscripten",
                "wasi",
            }:
                self._standalone_session = _standalone.create_session()
                if self._standalone_session is None:
                    self._warn_missing_extra(
                        "standalone", "The standalone browser window"
                    )
        session = self._standalone_session
        if session is None:
            return
        set_event_handler = getattr(session, "set_event_handler", None)
        if set_event_handler is not None:
            set_event_handler(self._handle_live_event)
        if not self._live_initialized:
            session.emit(self._live_init_command())
            self._live_initialized = True
        session.emit(command)

    def _warn_missing_extra(self, extra, feature):
        if extra in self._missing_extra_warned:
            return
        self._missing_extra_warned.add(extra)
        warnings.warn(
            f"{feature} requires optional dependencies. "
            f"Install basthon-turtle[{extra}] in this environment to enable it.",
            UserWarning,
            stacklevel=2,
        )

    def _register_live_event(self, turtle_id, event, fun, add=None, button=1):
        key = (turtle_id, event)
        if fun is None:
            self._live_event_handlers.pop(key, None)
        elif add:
            self._live_event_handlers.setdefault(key, []).append(fun)
        else:
            self._live_event_handlers[key] = [fun]
        self._emit_live(
            {
                "type": "bind",
                "turtle": turtle_id,
                "event": event,
                "button": button,
                "enabled": fun is not None,
            }
        )

    def _register_live_key_event(self, event, fun, key=None):
        binding = (None, event, key)
        if fun is None:
            self._live_event_handlers.pop(binding, None)
        else:
            self._live_event_handlers[binding] = [fun]
        self._emit_live(
            {
                "type": "bind",
                "target": "screen",
                "event": event,
                "key": key,
                "enabled": fun is not None,
            }
        )

    def _handle_live_event(self, event):
        if event.get("type") != "event":
            return
        event_name = event.get("event")
        if event_name in {"keypress", "keyrelease"}:
            callbacks = self._live_event_handlers.get(
                (None, event_name, event.get("key")), ()
            )
            if not callbacks and event_name == "keypress":
                callbacks = self._live_event_handlers.get((None, event_name, None), ())
            for callback in tuple(callbacks):
                callback()
            return
        callbacks = self._live_event_handlers.get((event.get("turtle"), event_name), ())
        if not callbacks:
            return
        x = event["x"] / self.xscale
        y = event["y"] / (self.y_points_down * self.yscale)
        for callback in tuple(callbacks):
            callback(x, y)

    def bgcolor(self, *args):
        """sets the background with the given color if color is not None,
        else return current background color.
        """
        if not args:
            return self.background_color
        color = _colorstr(args, self._colormode)
        self.background_color = color
        width = _CFG["canvwidth"]
        height = _CFG["canvheight"]
        if self.mode() in ["logo", "standard"]:
            x = -width // 2
            y = -height // 2
        else:
            x = 0
            y = -height

        self.frame_index += 1
        rendered_color = _browser_color(color)
        rect = SVG.rect(x=x, y=y, width=width, height=height, fill=rendered_color)
        if self._animate:
            rect.setAttribute("style", "display: none;")
            an = SVG.animate(
                Id=self.animation_frame_id(self.frame_index),
                attributeName="display",
                attributeType="CSS",
                From="block",
                to="block",
                dur=_CFG["min_duration"],
                fill="freeze",
            )
            an.setAttribute(
                "begin", self.animation_frame_id(self.frame_index - 1) + ".end"
            )
            appendTo(rect, an)

        appendTo(self.background_canvas, rect)
        self._emit_live({"type": "background", "color": rendered_color})

    def _convert_coordinates(self, x, y):
        """In the browser, the increasing y-coordinate is towards the
        bottom of the screen; this is the opposite of what is assumed
        normally for the methods in the CPython turtle module.

        This method makes the necessary orientation. It should be called
        just prior to creating any SVG element.
        """
        return x * self.xscale, self.y_points_down * y * self.yscale

    def create_svg_turtle(self, _turtle, name):
        if name in self.shapes:
            fn, arg = self.shapes[name]
        else:
            print("Unknown turtle '%s'; the default turtle will be used")
            fn, arg = self.shapes[_CFG["shape"]]
        shape = fn(arg)
        # Built-in geometry faces down in SVG coordinates. Navigation already
        # accounts for the initial orientation of each turtle mode.
        return shape, -90

    def _live_shape_command(self, turtle_id, name):
        """Serialize a built-in turtle shape for the standalone renderer."""
        if name not in self.shapes:
            name = _CFG["shape"]
        fn, arg = self.shapes[name]
        if fn is create_polygon:
            geometry = {
                "kind": "polygon",
                "points": [list(point) for point in arg],
            }
        elif fn is create_square:
            geometry = {"kind": "rectangle", "width": arg, "height": arg}
        elif fn is create_circle:
            geometry = {"kind": "circle", "radius": arg}
        else:
            raise TurtleGraphicsError("unsupported live turtle shape: %s" % name)
        return {
            "type": "turtle_shape",
            "turtle": turtle_id,
            "name": name,
            "geometry": geometry,
        }

    def _dot(self, pos, size, color):
        """Draws a filled circle of specified size and color"""
        if color is None:
            color = "black"
        color = _browser_color(color)
        if size is None or size < 1:
            size = 1
        self.frame_index += 1

        # `size` represents the diameter, svg needs the radius
        radius = size / 2

        x, y = self._convert_coordinates(pos[0], pos[1])

        circle = SVG.circle(cx=x, cy=y, r=radius, fill=color)
        if self._animate:
            circle.setAttribute("style", "display: none;")
            an = SVG.animate(
                Id=self.animation_frame_id(self.frame_index),
                attributeName="display",
                attributeType="CSS",
                From="block",
                to="block",
                dur=_CFG["min_duration"],
                fill="freeze",
            )
            an.setAttribute(
                "begin", self.animation_frame_id(self.frame_index - 1) + ".end"
            )
            appendTo(circle, an)
        appendTo(self.canvas, circle)
        return circle

    def _drawline(self, _turtle, coordlist=None, color=None, width=1, speed=None):
        """Draws an animated line with a turtle
        - coordlist is the egin and end coordinates of the line
        - color should include the current outline and fill colors;
        - width is width of line to be drawn.
        - speed is the animation speed
        """

        outline = _browser_color(color[0])
        _fill = _browser_color(color[1])

        x0, y0 = coordlist[0]
        x1, y1 = coordlist[1]

        x0, y0 = self._convert_coordinates(x0, y0)
        x1, y1 = self._convert_coordinates(x1, y1)

        # The speed scale does not correspond exactly to the CPython one...
        if speed == 0:
            duration = _CFG["min_duration"]
        else:
            dist = _turtle._distance
            if speed is None or speed == 1:
                duration = 0.02 * dist
            else:
                duration = 0.02 * dist / speed**1.2
            if duration < 0.001:
                duration = _CFG["min_duration"]
            else:
                duration = "%6.3fs" % duration

        drawing = _turtle._drawing

        style = {"stroke": outline, "stroke-width": width}
        if self._animate:
            _line = SVG.line(x1=x0, y1=y0, x2=x0, y2=y0, style=style)
        else:
            _line = SVG.line(x1=x0, y1=y0, x2=x1, y2=y1, style=style)

        if not drawing:
            _line.setAttribute("opacity", 0)

        # always create one animation for timing purpose
        begin = self.animation_frame_id(self.frame_index) + ".end"
        self.frame_index += 1
        if self._animate:
            _an1 = SVG.animate(
                Id=self.animation_frame_id(self.frame_index),
                attributeName="x2",
                attributeType="XML",
                From=x0,
                to=x1,
                dur=duration,
                fill="freeze",
                begin=begin,
            )
            appendTo(_line, _an1)

        # But, do not bother adding animations that will not be shown.
        if drawing:
            if self._animate:
                _an2 = SVG.animate(
                    attributeName="y2",
                    attributeType="XML",
                    begin=begin,
                    From=y0,
                    to=y1,
                    dur=duration,
                    fill="freeze",
                )
                appendTo(_line, _an2)

            if width > 2:
                if self._animate:
                    _line_cap = SVG.set(
                        attributeName="stroke-linecap",
                        begin=begin,
                        attributeType="xml",
                        to="round",
                        dur=duration,
                        fill="freeze",
                    )
                    appendTo(_line, _line_cap)
                else:
                    _line.setAttribute("stroke-linecap", "round")

        appendTo(self.canvas, _line)
        return begin, duration, (x0, y0), (x1, y1), _line

    def _drawpoly(self, _turtle, coordlist, outline=None, fill=None, width=None):
        """Draws a path according to provided arguments:
        - coordlist is sequence of coordinates
        - fill is filling color
        - outline is outline color
        - width is the outline width
        """
        self.frame_index += 1

        if self._animate:
            style = {"display": "none"}
        else:
            style = {"display": "block"}

        if fill is not None:
            style["fill"] = _browser_color(fill)
        if outline is not None:
            style["stroke"] = _browser_color(outline)
            if width is not None:
                style["stroke-width"] = width
            else:
                style["stroke-width"] = 1

        converted_points = [
            list(self._convert_coordinates(*point)) for point in coordlist
        ]
        points = " ".join(",".join(map(str, point)) for point in converted_points)
        polygon = SVG.polygon(points=points, style=style)

        if self._animate:
            an = SVG.animate(
                Id=self.animation_frame_id(self.frame_index),
                attributeName="display",
                attributeType="CSS",
                From="block",
                to="block",
                dur=_CFG["min_duration"],
                fill="freeze",
            )

            an.setAttribute(
                "begin", self.animation_frame_id(self.frame_index - 1) + ".end"
            )
            appendTo(polygon, an)

        appendTo(self.canvas, polygon)
        self._emit_live(
            {
                "type": "polygon",
                "turtle": _turtle._live_id,
                "points": converted_points,
                "outline": _browser_color(outline) if outline is not None else None,
                "fill": _browser_color(fill) if fill is not None else None,
                "width": width if width is not None else 1,
            }
        )
        return polygon

    def _new_frame(self):
        """returns a new animation frame index and update the current indes"""

        previous_end = self.animation_frame_id(self.frame_index) + ".end"
        self.frame_index += 1
        new_frame_id = self.animation_frame_id(self.frame_index)
        return previous_end, new_frame_id

    def mode(self, _mode=None):
        if _mode is None:
            return self._mode
        _CFG["mode"] = _mode
        self.reset()

    def reset(self):
        self._turtles = []
        self._live_event_handlers.clear()
        self.frame_index = 0
        self.background_color = "white"
        self._scene_finished = False
        self._set_geometry()

    def restart(self):
        _CFG.update(_default_cfg())
        self.reset()
        Turtle._pen = None

    def _set_geometry(self):
        self.width = _CFG["canvwidth"]
        self.height = _CFG["canvheight"]
        self.x_offset = self.y_offset = 0
        self.xscale = self.yscale = 1

        self.y_points_down = -1
        self._mode = _CFG["mode"].lower()
        if self._mode in ["logo", "standard"]:
            self.translate_canvas = (self.width // 2, self.height // 2)
        elif self._mode == "world":
            self.translate_canvas = (0, self.height)
        self._setup_canvas()

    def _setup_canvas(self):
        self.svg_id = str(uuid4()).replace("-", "")
        self.svg_scene = SVG.svg(
            width=self.width,
            height=self.height,
            preserveAspectRatio="xMidYMid meet",
            viewBox="0 0 {} {}".format(self.width, self.height),
        )
        translate = "translate(%d %d)" % self.translate_canvas

        # always create one animation for timing purpose
        # if _animate is False, we remove it in end_scene()
        self._timing_anim = SVG.animate(
            Id=self.animation_frame_id(self.frame_index),
            attributeName="opacity",
            attributeType="CSS",
            From=1,
            to=1,
            begin="0s",
            dur=_CFG["min_duration"],
            fill="freeze",
        )
        appendTo(self.svg_scene, self._timing_anim)

        # Unlike html elements, svg elements have no concept of a z-index: each
        # new element is drawn on top of each other.
        # Having separate canvas keeps the ordering
        self.background_canvas = SVG.g(transform=translate)
        self.canvas = SVG.g(transform=translate)
        self.writing_canvas = SVG.g(transform=translate)
        self.turtle_canvas = SVG.g(transform=translate)

        appendTo(self.svg_scene, self.background_canvas)
        appendTo(self.svg_scene, self.canvas)
        appendTo(self.svg_scene, self.writing_canvas)
        appendTo(self.svg_scene, self.turtle_canvas)
        self._live_initialized = False

    def setworldcoordinates(self, llx, lly, urx, ury):
        """Set up a user defined coordinate-system.

        Arguments:
        llx -- a number, x-coordinate of lower left corner of canvas
        lly -- a number, y-coordinate of lower left corner of canvas
        urx -- a number, x-coordinate of upper right corner of canvas
        ury -- a number, y-coordinate of upper right corner of canvas

        Note: llx must be less than urx in this version.

        Warning: in user-defined coordinate systems angles may appear distorted.
        """
        self._mode = "world"

        if urx < llx:
            sys.stderr.write(
                "Warning: urx must be greater than llx; your choice will be reversed"
            )
            urx, llx = llx, urx
        xspan = urx - llx
        yspan = abs(ury - lly)

        self.xscale = int(self.width) / xspan
        self.yscale = int(self.height) / yspan
        self.x_offset = -llx * self.xscale
        if ury < lly:
            self.y_points_down = 1  # standard orientation in the browser
        else:
            self.y_points_down = -1
        self.y_offset = self.y_points_down * lly * self.yscale
        self.translate_canvas = (self.x_offset, self.height - self.y_offset)
        self._setup_canvas()

    def end_scene(self):
        """Ends the creation of a "scene" and has it displayed"""
        # removing animation used for timing purpose
        if not self._animate and self._timing_anim is not None:
            self.svg_scene.removeChild(self._timing_anim)
            self._timing_anim = None
        if not self._scene_finished:
            for t in self._turtles:
                appendTo(self.turtle_canvas, t.svg)
            self._scene_finished = True
        self._old_svg_scene = self.svg_scene
        return self.svg_scene

    def show_scene(self):
        """Ends the creation of a "scene" and has it displayed"""
        return self.end_scene()

    def turtles(self):
        """Return the list of turtles on the screen."""
        return self._turtles

    def _write(self, _turtle, pos, txt, align, font, color):
        """Write txt at pos in canvas with specified font
        and color."""
        if isinstance(color, tuple):
            stroke = _browser_color(color[0])
            fill = _browser_color(color[1])
        else:
            fill = _browser_color(color)
            stroke = None
        x, y = self._convert_coordinates(pos[0], pos[1])
        text = SVG.text(
            txt,
            x=x,
            y=y,
            fill=fill,
            style={
                "display": "none" if self._animate else "block",
                "font-family": font[0],
                "font-size": font[1],
                "font-style": font[2],
            },
        )

        if stroke is not None:
            text.setAttribute("stroke", stroke)
        if align == "left":
            text.setAttribute("text-anchor", "start")
        elif align == "center" or align == "centre":
            text.setAttribute("text-anchor", "middle")
        elif align == "right":
            text.setAttribute("text-anchor", "end")

        self.frame_index += 1
        if self._animate:
            an = SVG.animate(
                Id=self.animation_frame_id(self.frame_index),
                attributeName="display",
                attributeType="CSS",
                From="block",
                to="block",
                dur=_CFG["min_duration"],
                fill="freeze",
            )
            an.setAttribute(
                "begin", self.animation_frame_id(self.frame_index - 1) + ".end"
            )
            appendTo(text, an)

        appendTo(self.writing_canvas, text)
        anchors = {
            "left": "start",
            "center": "middle",
            "centre": "middle",
            "right": "end",
        }
        self._emit_live(
            {
                "type": "write",
                "turtle": _turtle._live_id,
                "position": [x, y],
                "text": txt,
                "anchor": anchors.get(align, "start"),
                "font": list(font),
                "color": fill,
            }
        )
        return text

    def addshape(self, *args, **kwargs):
        sys.stderr.write("Warning: Screen.addshape() is not implemented.\n")

    def bgpic(self, *args, **kwargs):
        sys.stderr.write("Warning: Screen.bgpic() is not implemented.\n")

    def bye(self, *args, **kwargs):
        sys.stderr.write("Warning: Screen.bye() is not implemented.\n")

    def clearscreen(self, *args, **kwargs):
        sys.stderr.write("Warning: Screen.clearscreen() is not implemented.\n")

    def colormode(self, cmode=None):
        """Return the color mode or set it to 1.0 or 255."""
        if cmode is None:
            return self._colormode
        if cmode == 1.0:
            self._colormode = float(cmode)
        elif cmode == 255:
            self._colormode = int(cmode)

    def delay(self, delay=None):
        """Return or set the screen's animation delay in milliseconds."""
        if delay is None:
            return self._delayvalue
        self._delayvalue = delay

    def exitonclick(self, *args, **kwargs):
        sys.stderr.write("Warning: Screen.exitonclick() is not implemented.\n")

    def getcanvas(self, *args, **kwargs):
        sys.stderr.write("Warning: Screen.getcanvas() is not implemented.\n")

    def getshapes(self, *args, **kwargs):
        sys.stderr.write("Warning: Screen.getshapes() is not implemented.\n")

    def listen(self, xdummy=None, ydummy=None):
        """Focus the standalone turtle screen for keyboard events."""
        self._emit_live({"type": "focus"})

    def numinput(self, *args, **kwargs):
        sys.stderr.write("Warning: Screen.numinput() is not implemented.\n")

    def onkey(self, fun, key):
        """Bind a callback to the release of a key."""
        self._register_live_key_event("keyrelease", fun, key)

    def onkeypress(self, fun, key=None):
        """Bind a callback to a key press, optionally for any key."""
        self._register_live_key_event("keypress", fun, key)

    def onkeyrelease(self, fun, key):
        """Bind a callback to the release of a key."""
        self.onkey(fun, key)

    def onscreenclick(self, *args, **kwargs):
        sys.stderr.write("Warning: Screen.onscreenclick() is not implemented.\n")

    def ontimer(self, *args, **kwargs):
        sys.stderr.write("Warning: Screen.ontimer() is not implemented.\n")

    def register_shape(self, *args, **kwargs):
        sys.stderr.write("Warning: Screen.register_shape() is not implemented.\n")

    def resetscreen(self, *args, **kwargs):
        sys.stderr.write("Warning: Screen.resetscreen() is not implemented.\n")

    def screensize(self, *args, **kwargs):
        sys.stderr.write("Warning: Screen.screensize() is not implemented.\n")

    def setup(self, *args, **kwargs):
        sys.stderr.write("Warning: Screen.setup() is not implemented.\n")

    def textinput(self, *args, **kwargs):
        sys.stderr.write("Warning: Screen.textinput() is not implemented.\n")

    def title(self, *args, **kwargs):
        sys.stderr.write("Warning: Screen.title() is not implemented.\n")

    def tracer(self, *args, **kwargs):
        sys.stderr.write("Warning: Screen.tracer() is not implemented.\n")

    def update(self, *args, **kwargs):
        sys.stderr.write("Warning: Screen.update() is not implemented.\n")

    def window_height(self, *args, **kwargs):
        sys.stderr.write("Warning: Screen.window_height() is not implemented.\n")

    def window_width(self, *args, **kwargs):
        sys.stderr.write("Warning: Screen.window_width() is not implemented.\n")


class TNavigator:
    """Navigation part of the Turtle.
    Implements methods for turtle movement.
    """

    START_ORIENTATION = {
        "standard": Vec2D(1.0, 0.0),
        "world": Vec2D(1.0, 0.0),
        "logo": Vec2D(0.0, 1.0),
    }
    DEFAULT_MODE = "standard"
    DEFAULT_ANGLEOFFSET = 0
    DEFAULT_ANGLEORIENT = 1

    def __init__(self, mode=DEFAULT_MODE):
        self._angleOffset = self.DEFAULT_ANGLEOFFSET
        self._angleOrient = self.DEFAULT_ANGLEORIENT
        self._mode = self.DEFAULT_MODE
        self.degrees()
        self._setmode(_CFG["mode"])
        self._setmode(mode)
        TNavigator.reset(self)

    def reset(self):
        """reset turtle navigation to its initial values

        The derived class, which will call it directly and add its own
        """
        self._position = Vec2D(0.0, 0.0)
        self._orient = self.START_ORIENTATION[self._mode]

    def _setmode(self, mode=None):
        """Set turtle-mode to 'standard', 'world' or 'logo'."""
        if mode is None:
            return self._mode
        if mode not in ["standard", "logo", "world"]:
            print(mode, "is an unknown mode; it will be ignored.")
            return
        self._mode = mode
        if mode in ["standard", "world"]:
            self._angleOffset = 0
            self._angleOrient = 1
        else:  # mode == "logo":
            self._angleOffset = self._fullcircle / 4.0
            self._angleOrient = -1

    def _setDegreesPerAU(self, fullcircle):
        """Helper function for degrees() and radians()"""
        self._fullcircle = fullcircle
        self._degreesPerAU = 360 / fullcircle
        if self._mode in ["standard", "world"]:
            self._angleOffset = 0
        else:
            self._angleOffset = fullcircle / 4.0

    def degrees(self, fullcircle=360.0):
        """Set angle measurement units to degrees, or possibly other system."""
        self._setDegreesPerAU(fullcircle)

    def radians(self):
        """Set the angle measurement units to radians."""
        self._setDegreesPerAU(2 * math.pi)

    def _rotate(self, angle):
        """Turn turtle counterclockwise by specified angle if angle > 0."""
        self._orient = self._orient.rotate(angle * self._degreesPerAU)

    def _goto(self, end):
        self._position = end

    def _go(self, distance):
        self._distance = abs(distance)
        self._goto(self._position + self._orient * distance)

    def forward(self, distance):
        """Move the turtle forward by the specified distance."""
        self._go(distance)

    fd = forward

    def back(self, distance):
        """Move the turtle backward by distance."""
        self._go(-distance)

    backward = back
    bk = back

    def right(self, angle):
        """Turn turtle right by angle units."""
        self._rotate(-angle)

    rt = right

    def left(self, angle):
        """Turn turtle left by angle units."""
        self._rotate(angle)

    lt = left

    def pos(self):
        """Return the turtle's current location as a Vec2D vector."""
        return self._position

    position = pos

    def xcor(self):
        """Return the turtle's x coordinate."""
        return self._position[0]

    def ycor(self):
        """Return the turtle's y coordinate"""
        return self._position[1]

    def goto(self, x, y=None):
        """Move turtle to an absolute position."""
        if y is None:
            x, y = x[0], x[1]  # "*x" here raises SyntaxError
        # distance only needed to calculate the duration of
        # the animation which is based on "distance" and "speed" as well.
        # We use the Manhattan distance here as it is *much* faster on Chrome,
        # than using the proper distance with calls to math.sqrt, while
        # giving acceptable results
        #
        # forward, backward, etc., call _goto directly with the distance
        # given by the user
        self._distance = abs(self._position[0] - x) + abs(self._position[1] - y)
        self._goto(Vec2D(x, y))

    setpos = goto
    setposition = goto

    def home(self):
        """Move turtle to the origin - coordinates (0,0), facing in the
        default orientation
        """
        self.goto(0, 0)
        self.setheading(0)

    def setx(self, x):
        """Set the turtle's first coordinate to x"""
        self._distance = abs(x - self._position[0])
        self._goto(Vec2D(x, self._position[1]))

    def sety(self, y):
        """Set the turtle's second coordinate to y"""
        self._distance = abs(y - self._position[1])
        self._goto(Vec2D(self._position[0], y))

    def distance(self, x, y=None):
        """Return the distance from the turtle to (x,y) in turtle step units."""
        if y is not None:
            pos = Vec2D(x, y)
        if isinstance(x, Vec2D):
            pos = x
        elif isinstance(x, tuple):
            pos = Vec2D(*x)
        elif isinstance(x, TNavigator):
            pos = x._position
        return abs(pos - self._position)

    def towards(self, x, y=None):
        """Return the angle of the line from the turtle's position to (x, y)."""
        if y is not None:
            pos = Vec2D(x, y)
        if isinstance(x, Vec2D):
            pos = x
        elif isinstance(x, tuple):
            pos = Vec2D(*x)
        elif isinstance(x, TNavigator):
            pos = x._position
        x, y = pos - self._position
        result = round(math.atan2(y, x) * 180.0 / math.pi, 10) % 360.0
        result /= self._degreesPerAU
        return (self._angleOffset + self._angleOrient * result) % self._fullcircle

    def heading(self):
        """Return the turtle's current heading."""
        x, y = self._orient
        result = round(math.degrees(math.atan2(y, x)), 10) % 360.0
        result /= self._degreesPerAU
        return (self._angleOffset + self._angleOrient * result) % self._fullcircle

    def setheading(self, to_angle):
        """Set the orientation of the turtle to to_angle."""
        angle = (to_angle - self.heading()) * self._angleOrient
        full = self._fullcircle
        angle = (angle + full / 2.0) % full - full / 2.0
        self._rotate(angle)

    seth = setheading

    def circle(self, radius, extent=None, steps=None):
        """Draw an approximate (arc) circle with given radius, using straight
            line segments.

        Arguments:
        radius -- a number
        extent (optional) -- a number
        steps (optional) -- an integer

        Draw a circle with given radius. The center is radius units left
        of the turtle; extent - an angle - determines which part of the
        circle is drawn. If extent is not given, draw the entire circle.
        If extent is not a full circle, one endpoint of the arc is the
        current pen position. Draw the arc in counterclockwise direction
        if radius is positive, otherwise in clockwise direction. Finally
        the direction of the turtle is changed by the amount of extent.

        As the circle is approximated by an inscribed regular polygon,
        steps determines the number of steps to use. If not given,
        it will be calculated automatically. Maybe used to draw regular
        polygons.
        """
        speed = self.speed()
        if extent is None:
            extent = self._fullcircle
        if steps is None:
            frac = abs(extent) / self._fullcircle
            steps = 1 + int(min(11 + abs(radius) / 6.0, 59.0) * frac)
        w = 1.0 * extent / steps
        w2 = 0.5 * w
        chord_length = (
            2.0 * radius * math.sin(w2 * math.pi / 180.0 * self._degreesPerAU)
        )
        if radius < 0:
            chord_length, w, w2 = -chord_length, -w, -w2
        self._rotate(w2)
        for _ in range(steps):
            self.speed(speed)
            self.forward(chord_length)
            self.speed(0)
            self._rotate(w)
        self._rotate(-w2)
        self.speed(speed)


class TPen:
    """Drawing part of the Turtle."""

    def __init__(self):
        self.screen = Screen()
        self._reset()

    def _reset(self, pencolor=_CFG["pencolor"], fillcolor=_CFG["fillcolor"]):
        self._pensize = 1
        self._shown = True
        self._drawing = True
        self._pencolor = "black"
        self._fillcolor = "black"
        self._speed = 3
        self._stretchfactor = (1.0, 1.0)
        self._outlinewidth = 1
        self._resizemode = "noresize"

    def resizemode(self, rmode=None):
        """Return or set the turtle shape's resizing mode."""
        if rmode is None:
            return self._resizemode
        if rmode not in {"auto", "user", "noresize"}:
            raise TurtleGraphicsError("bad resizemode value: %s" % str(rmode))
        self._resizemode = rmode

    def pensize(self, width=None):
        """Set or return the line thickness."""
        if width is None:
            return self._pensize
        self.pen(pensize=width)

    width = pensize

    def pendown(self):
        """Pull the pen down -- drawing when moving."""
        if self._drawing:
            return
        self.pen(pendown=True)

    pd = pendown
    down = pendown

    def penup(self):
        """Pull the pen up -- no drawing when moving."""
        if not self._drawing:
            return
        self.pen(pendown=False)

    pu = penup
    up = penup

    def isdown(self):
        """Return True if pen is down, False if it's up."""
        return self._drawing

    def speed(self, speed=None):
        """Return or set the turtle's speed.

        Optional argument:
        speed -- an integer in the range 0..10 or a speedstring (see below)

        Set the turtle's speed to an integer value in the range 0 .. 10.
        If no argument is given: return current speed.

        If input is a number greater than 10 or smaller than 0.5,
        speed is set to 0.
        Speedstrings  are mapped to speedvalues in the following way:
            'fastest' :  0
            'fast'    :  10
            'normal'  :  6
            'slow'    :  3
            'slowest' :  1
        speeds from 1 to 10 enforce increasingly faster animation of
        line drawing and turtle turning.

        Attention:
        speed = 0 : *no* animation takes place. forward/back makes turtle jump
        and likewise left/right make the turtle turn instantly.
        """
        speeds = {"fastest": 0, "fast": 10, "normal": 6, "slow": 3, "slowest": 1}
        if speed is None:
            return self._speed
        if speed in speeds:
            speed = speeds[speed]
        elif 0.5 < speed < 10.5:
            speed = int(round(speed))
        else:
            speed = 0
        self.pen(speed=speed)

    def color(self, *args):
        """Return or set the pencolor and fillcolor.

        Acceptable arguments:

            no argument: returns (pencolor, fillcolor)
            single color or RGB sequence -> sets both colors to that value
            two colors or RGB sequences -> taken to be pencolor, fillcolor
            three numbers -> taken to be one RGB color
            tuple of two strings -> taken to be (pencolor, fillcolor)
        """
        if args:
            argument_count = len(args)
            if argument_count == 1:
                if (
                    isinstance(args[0], tuple)
                    and len(args[0]) == 2
                    and all(isinstance(color, str) for color in args[0])
                ):
                    pencolor = args[0][0]
                    fillcolor = args[0][1]
                else:
                    pencolor = fillcolor = args[0]
            elif argument_count == 2:
                pencolor, fillcolor = args
            elif argument_count == 3:
                pencolor = fillcolor = args
            else:
                raise TurtleGraphicsError("bad color arguments: %s" % str(args))

            pencolor = _colorstr(pencolor, self.screen.colormode())
            fillcolor = _colorstr(fillcolor, self.screen.colormode())
            self.pen(pencolor=pencolor, fillcolor=fillcolor)
        else:
            return self._pencolor, self._fillcolor

    def pencolor(self, *args):
        """Return or set the pencolor.

        Accept a browser color string or RGB components in the current mode.
        """
        if args:
            color = _colorstr(args, self.screen.colormode())
            if color == self._pencolor:
                return
            self.pen(pencolor=color)
        else:
            return self._pencolor

    def fillcolor(self, *args):
        """Return or set the fillcolor.

        Accept a browser color string or RGB components in the current mode.
        """
        if args:
            color = _colorstr(args, self.screen.colormode())
            if color == self._fillcolor:
                return
            self.pen(fillcolor=color)
        else:
            return self._fillcolor

    def showturtle(self):
        """Makes the turtle visible."""
        if self._shown:
            return
        self.pen(shown=True)
        self.left(0)  # this will update the display to the correct rotation

    st = showturtle

    def hideturtle(self):
        """Makes the turtle invisible."""
        if self._shown:
            self.pen(shown=False)

    ht = hideturtle

    def isvisible(self):
        """Return True if the Turtle is shown, False if it's hidden."""
        return self._shown

    def pen(self, pen=None, **pendict):
        """Return or set the pen's attributes.

        Arguments:
            pen -- a dictionary with some or all of the below listed keys.
            **pendict -- one or more keyword-arguments with the below
                         listed keys as keywords.

        Return or set the pen's attributes in a 'pen-dictionary'
        with the following key/value pairs:
           "shown"      :   True/False
           "pendown"    :   True/False
           "pencolor"   :   color-string or color-tuple
           "fillcolor"  :   color-string or color-tuple
           "pensize"    :   positive number
           "speed"      :   number in range 0..10
        """
        _pd = {
            "shown": self._shown,
            "pendown": self._drawing,
            "pencolor": self._pencolor,
            "fillcolor": self._fillcolor,
            "pensize": self._pensize,
            "speed": self._speed,
        }

        if not (pen or pendict):
            return _pd

        if isinstance(pen, dict):
            p = pen
        else:
            p = {}
        p.update(pendict)

        _p_buf = {}
        for key in p:
            _p_buf[key] = _pd[key]
        if "pendown" in p:
            self._drawing = p["pendown"]
        if "pencolor" in p:
            old_color = self._pencolor
            self._pencolor = p["pencolor"]
            old_rendered_color = _browser_color(old_color)
            rendered_color = _browser_color(self._pencolor)
            previous_end, new_frame_id = self.screen._new_frame()
            if self.screen._animate:
                anim = SVG.animate(
                    Id=new_frame_id,
                    begin=previous_end,
                    dur=_CFG["min_duration"],
                    fill="freeze",
                    attributeName="stroke",
                    attributeType="XML",
                    From=old_rendered_color,
                    to=rendered_color,
                )
                appendTo(self.svg, anim)
            else:
                self.svg.setAttribute("stroke", rendered_color)
        if "pensize" in p:
            self._pensize = p["pensize"]
        if "fillcolor" in p:
            old_color = self._fillcolor
            self._fillcolor = p["fillcolor"]
            old_rendered_color = _browser_color(old_color)
            rendered_color = _browser_color(self._fillcolor)
            previous_end, new_frame_id = self.screen._new_frame()
            if self.screen._animate:
                anim = SVG.animate(
                    Id=new_frame_id,
                    begin=previous_end,
                    dur=_CFG["min_duration"],
                    fill="freeze",
                    attributeName="fill",
                    attributeType="XML",
                    From=old_rendered_color,
                    to=rendered_color,
                )
                appendTo(self.svg, anim)
            else:
                self.svg.setAttribute("fill", rendered_color)
        if "speed" in p:
            self._speed = p["speed"]
        if "shown" in p:
            old_shown = self._shown
            if old_shown:
                opacity = 0
                old_opacity = 1
            else:
                opacity = 1
                old_opacity = 0
            previous_end, new_frame_id = self.screen._new_frame()
            if self.screen._animate:
                anim = SVG.animate(
                    Id=new_frame_id,
                    begin=previous_end,
                    dur=_CFG["min_duration"],
                    fill="freeze",
                    attributeName="opacity",
                    attributeType="XML",
                    From=old_opacity,
                    to=opacity,
                )
                appendTo(self.svg, anim)
            else:
                self.svg.setAttribute("opacity", opacity)
            self.forward(0)  # updates the turtle visibility on screen
            self._shown = p["shown"]

        if {"pendown", "pencolor", "fillcolor", "pensize"}.intersection(p):
            self.screen._emit_live(
                {
                    "type": "pen",
                    "turtle": self._live_id,
                    "down": self._drawing,
                    "pencolor": _browser_color(self._pencolor),
                    "fillcolor": _browser_color(self._fillcolor),
                    "width": self._pensize,
                }
            )
        if "shown" in p:
            x, y = self.screen._convert_coordinates(*self._position)
            self.screen._emit_live(
                {
                    "type": "visibility",
                    "turtle": self._live_id,
                    "visible": self._shown,
                    "x": x,
                    "y": y,
                    "angle": self._old_heading,
                }
            )


# No RawTurtle/RawPen for this version, unlike CPython's; only Turtle/Pen
class Turtle(TPen, TNavigator):
    """Animation part of the Turtle.
    Puts Turtle upon a TurtleScreen and provides tools for
    its animation.
    """

    _pen = None
    screen = None

    def __init__(self, shape=_CFG["shape"], visible=_CFG["visible"]):
        self._live_id = uuid4().hex
        self.screen = Screen()
        TPen.__init__(self)
        TNavigator.__init__(self, self.screen.mode())
        self._poly = None
        self._creatingPoly = False
        self._fillitem = self._fillpath = None
        self._drawing_items = []

        self.name = shape
        self.svg, rotation = self.screen.create_svg_turtle(self, name=shape)
        self.svg.setAttribute("opacity", 0)
        self._shown = False
        self.rotation_correction = rotation
        self._reset_image_heading()
        self.screen._emit_live(self.screen._live_shape_command(self._live_id, shape))
        if visible:
            self.showturtle()  # will ensure that turtle become visible at appropriate time
        self.screen._turtles.append(self)
        speed = self.speed()
        self.speed(0)
        self._rotate_image(0)
        self.speed(speed)

    def _reset_image_heading(self):
        x, y = self._orient
        self._old_heading = (
            math.degrees(math.atan2(self.screen.y_points_down * y, x))
            + self.rotation_correction
        )

    def reset(self):
        """Delete the turtle's drawings and restore its default values."""
        # TODO: review this and most likely revise docstring.
        TNavigator.reset(self)
        TPen._reset(self)
        self._reset_image_heading()
        self.home()
        self.color(_CFG["pencolor"], _CFG["fillcolor"])

    def clear(self):
        """Delete this turtle's drawings without changing its state."""
        self._fillitem = self._fillpath = None
        if self._drawing_items:
            if self.screen._animate:
                previous_end, new_frame_id = self.screen._new_frame()
                for index, (_parent, item) in enumerate(self._drawing_items):
                    clear = SVG.set(
                        attributeName="display",
                        attributeType="CSS",
                        to="none",
                        begin=previous_end,
                        dur=_CFG["min_duration"],
                        fill="freeze",
                    )
                    if index == 0:
                        clear.setAttribute("id", new_frame_id)
                    appendTo(item, clear)
            else:
                for parent, item in self._drawing_items:
                    parent.removeChild(item)
            self._drawing_items.clear()
        self.screen._emit_live({"type": "clear", "turtle": self._live_id})

    def shape(self, name=None):
        """Set turtle shape to shape with given name
        / return current shapename if no name is provided
        """
        if name is None:
            return self.name
        _turtle = self._make_copy(name=name)

        visible = self.isvisible()
        if visible:
            self.hideturtle()
        appendTo(self.screen.turtle_canvas, self.svg)
        self.svg = _turtle
        self.name = name
        self.screen._turtles.append(self)
        self.screen._emit_live(self.screen._live_shape_command(self._live_id, name))
        if visible:
            self.showturtle()

    def clearstamp(self, *args, **kwargs):
        sys.stderr.write("Warning: Turtle.clearstamp() is not implemented.\n")

    def clearstamps(self, *args, **kwargs):
        sys.stderr.write("Warning: Turtle.clearstamps() is not implemented.\n")

    def onclick(self, *args, **kwargs):
        sys.stderr.write("Warning: Turtle.onclick() is not implemented.\n")

    def ondrag(self, fun, btn=1, add=None):
        """Bind a callback to browser drag events on this turtle."""
        self.screen._register_live_event(
            self._live_id, "drag", fun, add=add, button=btn
        )

    def onrelease(self, *args, **kwargs):
        sys.stderr.write("Warning: Turtle.onrelease() is not implemented.\n")

    def undo(self, *args, **kwargs):
        sys.stderr.write("Warning: Turtle.undo() is not implemented.\n")

    def setundobuffer(self, *args, **kwargs):
        sys.stderr.write("Warning: Turtle.setundobuffer() is not implemented.\n")

    def undobufferentries(self, *args, **kwargs):
        sys.stderr.write("Warning: Turtle.undobufferentries() is not implemented.\n")

    def shapesize(self, stretch_wid=None, stretch_len=None, outline=None):
        """Return or set the turtle shape's stretch factors and outline."""
        if stretch_wid is stretch_len is outline is None:
            return (*self._stretchfactor, self._outlinewidth)

        stretch_wid = self._stretchfactor[0] if stretch_wid is None else stretch_wid
        stretch_len = self._stretchfactor[1] if stretch_len is None else stretch_len
        outline = self._outlinewidth if outline is None else outline
        if stretch_wid <= 0 or stretch_len <= 0 or outline <= 0:
            raise TurtleGraphicsError("bad shape size")

        self._stretchfactor = (stretch_wid, stretch_len)
        self._outlinewidth = outline
        self.screen._emit_live(
            {
                "type": "shape",
                "turtle": self._live_id,
                "stretch_width": stretch_wid,
                "stretch_length": stretch_len,
                "outline": outline,
            }
        )

    turtlesize = shapesize

    def shearfactor(self, shear=None):
        sys.stderr.write("Warning: Turtle.shearfactor() is not implemented.\n")

    def settiltangle(self, angle):
        sys.stderr.write("Warning: Turtle.settiltangle() is not implemented.\n")

    def tiltangle(self, angle=None):
        sys.stderr.write("Warning: Turtle.tiltangle() is not implemented.\n")

    def tilt(self, angle):
        sys.stderr.write("Warning: Turtle.tilt() is not implemented.\n")

    def shapetransform(self, t11=None, t12=None, t21=None, t22=None):
        sys.stderr.write("Warning: Turtle.shapetransform() is not implemented.\n")

    def get_shapepoly(self):
        sys.stderr.write("Warning: Turtle.get_shapepoly() is not implemented.\n")

    def _goto(self, end):
        """Move the pen to the point end, thereby drawing a line
        if pen is down. All other methods for turtle movement depend
        on this one.
        """

        x, y = end
        begin, duration, _from, _to, line = self.screen._drawline(
            self,
            (self._position, (x, y)),
            (self._pencolor, self._fillcolor),
            self._pensize,
            self._speed,
        )
        self._drawing_items.append((self.screen.canvas, line))
        self.screen._emit_live(
            {
                "type": "move",
                "turtle": self._live_id,
                "from": list(_from),
                "to": list(_to),
                "drawing": self._drawing,
                "color": _browser_color(self._pencolor),
                "width": self._pensize,
                "duration": _duration_milliseconds(duration),
            }
        )
        if self._shown:
            if self.screen._animate:
                appendTo(
                    self.svg,
                    SVG.animateMotion(
                        begin=begin, dur=_CFG["min_duration"], fill="remove"
                    ),
                )

                appendTo(
                    self.svg,
                    SVG.animateMotion(
                        From="%s,%s" % _from,
                        to="%s,%s" % _to,
                        dur=duration,
                        begin=begin,
                        fill="freeze",
                    ),
                )
            else:
                self.svg.setAttribute(
                    "transform",
                    f"translate({_to[0]}, {_to[1]}) rotate({self._old_heading}, 0, 0)",
                )

        if self._fillpath is not None:
            self._fillpath.append((x, y))
        TNavigator._goto(self, end)

    def _rotate(self, angle):
        """Update navigation and animate the complete requested turn."""
        TNavigator._rotate(self, angle)
        self._rotate_image(angle * self._degreesPerAU)

    def _rotate_image(self, angle):
        new_heading = self._old_heading + self.screen.y_points_down * angle

        if self.isvisible():
            previous_end, new_frame_id = self.screen._new_frame()
            if self._speed == 0:
                duration = _CFG["min_duration"]
            else:
                duration = abs(angle) / (self._speed * 360)
                if duration < 0.001:
                    duration = _CFG["min_duration"]
                else:
                    duration = "%6.3fs" % duration

            if self.screen._animate:
                appendTo(
                    self.svg,
                    SVG.animateMotion(
                        begin=previous_end, dur=_CFG["min_duration"], fill="remove"
                    ),
                )
                appendTo(
                    self.svg,
                    SVG.animateTransform(
                        attributeName="transform",
                        Id=new_frame_id,
                        type="rotate",
                        From=f"{self._old_heading},0,0",
                        to=f"{new_heading},0,0",
                        begin=previous_end,
                        dur=duration,
                        fill="freeze",
                    ),
                )
            else:
                x, y = self.screen._convert_coordinates(*self._position)
                self.svg.setAttribute(
                    "transform", f"translate({x}, {y}) rotate({new_heading}, 0, 0)"
                )
            self.screen._emit_live(
                {
                    "type": "rotate",
                    "turtle": self._live_id,
                    "from": self._old_heading,
                    "to": new_heading,
                    "duration": _duration_milliseconds(duration),
                }
            )
        self._old_heading = new_heading

    def filling(self):
        """Return fillstate (True if filling, False else)."""
        return self._fillpath is not None

    def begin_fill(self):
        """Called just before drawing a shape to be filled."""
        self._fillpath = [self._position]

    def end_fill(self):
        """Fill the shape drawn after the call begin_fill()."""
        if self.filling() and len(self._fillpath) > 2:
            polygon = self.screen._drawpoly(
                self,
                self._fillpath,
                outline=self._pencolor,
                fill=self._fillcolor,
            )
            self._drawing_items.append((self.screen.canvas, polygon))
        else:
            print("No path to fill.")
        self._fillpath = None

    def dot(self, size=None, color=None):
        """Draw a filled circle with diameter size, using color."""
        if size is None:
            size = max(self._pensize + 4, 2 * self._pensize)
        if color is None:
            color = self._pencolor
        item = self.screen._dot(self._position, size, color=color)
        self._drawing_items.append((self.screen.canvas, item))

    def _write(self, txt, align, font, color=None):
        """Performs the writing for write()"""
        if color is None:
            color = self._pencolor
        item = self.screen._write(self, self._position, txt, align, font, color)
        self._drawing_items.append((self.screen.writing_canvas, item))

    def write(self, arg, align="left", font=("Arial", 8, "normal"), color=None):
        """Write text at the current turtle position.

        Arguments:
        arg -- info, which is to be written to the TurtleScreen; it will be
           converted to a string.
        align (optional) -- one of the strings "left", "center" or right"
        font (optional) -- a triple (fontname, fontsize, fonttype)
        """
        self._write(str(arg), align.lower(), font, color=color)

    def begin_poly(self):
        """Start recording the vertices of a polygon."""
        self._poly = [self._position]
        self._creatingPoly = True

    def end_poly(self):
        """Stop recording the vertices of a polygon."""
        self._creatingPoly = False

    def get_poly(self):
        """Return the lastly recorded polygon."""
        # check if there is any poly?
        if self._poly is not None:
            return tuple(self._poly)

    def getscreen(self):
        """Return the TurtleScreen object, the turtle is drawing on."""
        return self.screen

    def getturtle(self):
        """Return the Turtle object itself.

        Only reasonable use: as a function to return the 'anonymous turtle'
        """
        return self

    getpen = getturtle

    def _make_copy(self, name=None):
        """makes a copy of the current svg turtle, but possibly using a
        different shape. This copy is then ready to be inserted
        into a canvas."""

        if name is None:
            name = self.name

        # We recreate a copy of the existing turtle, possibly using a different
        # name/shape; we set the opacity to
        # 0 since there is no specific time associated with the creation of
        # such an object: we do not want to show it early.
        _turtle, rotation = self.screen.create_svg_turtle(self, name=name)
        _turtle.setAttribute("opacity", 0 if self.screen._animate else 1)
        _turtle.setAttribute("fill", _browser_color(self._fillcolor))
        _turtle.setAttribute("stroke", _browser_color(self._pencolor))

        # We use timed animations to get it with the proper location, orientation
        # and appear at the desired time.
        previous_end, new_frame_id = self.screen._new_frame()
        x, y = self.screen._convert_coordinates(*self._position)
        if self.screen._animate:
            appendTo(
                _turtle,
                SVG.animateMotion(
                    begin=previous_end, dur=_CFG["min_duration"], fill="remove"
                ),
            )

            appendTo(
                _turtle,
                SVG.animateMotion(
                    Id=new_frame_id,
                    From="%s,%s" % (x, y),
                    to="%s,%s" % (x, y),
                    dur=_CFG["min_duration"],
                    begin=previous_end,
                    fill="freeze",
                ),
            )
            appendTo(
                _turtle,
                SVG.animateTransform(
                    attributeName="transform",
                    type="rotate",
                    From=f"{self._old_heading},0,0",
                    to=f"{self._old_heading},0,0",
                    begin=previous_end,
                    dur=_CFG["min_duration"],
                    fill="freeze",
                ),
            )

            appendTo(
                _turtle,
                SVG.animate(
                    begin=previous_end,
                    dur=_CFG["min_duration"],
                    fill="freeze",
                    attributeName="opacity",
                    attributeType="XML",
                    From=0,
                    to=1,
                ),
            )
        else:
            _turtle.setAttribute(
                "transform",
                f"translate({x}, {y}) rotate({self._old_heading}, 0, 0)",
            )
            _turtle.setAttribute("opacity", "1")
        return _turtle

    def stamp(self):
        """draws a permanent copy of the turtle at its current location"""

        _turtle = self._make_copy(name=self.name)
        appendTo(self.screen.canvas, _turtle)

    def clone(self):
        """Create and return a clone of the turtle."""
        n = Turtle(self.name)

        attrs = vars(self)
        new_dict = {}
        for attr in attrs:
            if isinstance(getattr(self, attr), (int, str, float)):
                new_dict[attr] = getattr(self, attr)
        n.__dict__.update(**new_dict)
        n._position = self._position
        n._orient = self._orient
        # ensure that visible characteristics are consistent with settings
        if not n._shown:
            n._shown = True  # otherwise, hideturtle() would have not effect
            n.hideturtle()
        n.left(0)
        n.fd(0)
        n.color(n.color())
        return n


Pen = Turtle


def jupyter_renderer(renderer="widget"):
    """Select 'widget' or a plain 'svg' display before drawing in Jupyter."""
    if renderer not in {"widget", "svg"}:
        raise ValueError("Jupyter renderer must be 'widget' or 'svg'.")
    screen = Singleton._instances.get(Screen)
    if screen is not None and (
        screen._turtles
        or screen.frame_index
        or (
            screen._standalone_session is not None
            and screen._standalone_session.started
        )
    ):
        raise RuntimeError("configure the Jupyter renderer before drawing")
    _notebook._RENDERER = renderer
    if screen is not None:
        screen._animate = not _notebook.uses_svg_renderer()


def jupyter_sidecar(enabled=True):
    """Choose whether future Jupyter turtle widgets use a sidecar panel."""
    screen = Singleton._instances.get(Screen)
    if (
        screen is not None
        and screen._standalone_session is not None
        and screen._standalone_session.started
    ):
        raise RuntimeError("configure the Jupyter sidecar before drawing")
    _notebook.use_sidecar(enabled)


def done():
    screen = Screen()
    screen.show_scene()
    if screen._standalone_session is not None:
        screen._standalone_session.flush()


show_scene = done


def mainloop():
    """Finalize drawing and wait while browser event callbacks are active."""
    done()
    screen = Screen()
    session = screen._standalone_session
    if session is not None and screen._live_event_handlers:
        wait_for_disconnect = getattr(session, "wait_for_disconnect", None)
        if wait_for_disconnect is not None:
            wait_for_disconnect()


def replay_scene():
    "Start playing an animation by 'refreshing' the canvas."
    sys.stderr.write("Warning: turtle.replay_scene() is not implemented.\n")


def restart():
    "For Brython turtle: clears the existing drawing and canvas"
    _CFG.update(_default_cfg())
    Screen().reset()
    Turtle._pen = None


# Creating functions based


def getmethparlist(ob):
    """Get strings describing the arguments for the given object

    Returns a pair of strings representing function parameter lists
    including parenthesis.  The first string is suitable for use in
    function definition and the second is suitable for use in function
    call.  The "self" parameter is not included.
    """
    defText = callText = ""
    # bit of a hack for methods - turn it into a function
    # but we drop the "self" param.
    # Try and build one for Python defined functions
    args, varargs, varkw = inspect.getargs(ob.__code__)
    items2 = args[1:]
    realArgs = args[1:]
    defaults = ob.__defaults__ or []
    defaults = ["=%r" % (value,) for value in defaults]
    defaults = [""] * (len(realArgs) - len(defaults)) + defaults
    # Keep zip compatible with Python versions before 3.10.
    items1 = [arg + dflt for arg, dflt in zip(realArgs, defaults)]  # noqa: B905
    if varargs is not None:
        items1.append("*" + varargs)
        items2.append("*" + varargs)
    if varkw is not None:
        items1.append("**" + varkw)
        items2.append("**" + varkw)
    defText = ", ".join(items1)
    defText = "(%s)" % defText
    callText = ", ".join(items2)
    callText = "(%s)" % callText
    return defText, callText


_tg_screen_functions = [
    "addshape",
    "animation",
    "bgcolor",
    "bgpic",
    "bye",
    "clearscreen",
    "colormode",
    "delay",
    "exitonclick",
    "getcanvas",
    "getshapes",
    "listen",
    "mode",
    "numinput",
    "onkey",
    "onkeypress",
    "onkeyrelease",
    "onscreenclick",
    "ontimer",
    "register_shape",
    "resetscreen",
    "save",
    "screensize",
    "setup",
    "setworldcoordinates",
    "svg",
    "textinput",
    "title",
    "tracer",
    "turtles",
    "update",
    "window_height",
    "window_width",
]

_tg_turtle_functions = [
    "back",
    "backward",
    "begin_fill",
    "begin_poly",
    "bk",
    "circle",
    "clear",
    "clearstamp",
    "clearstamps",
    "clone",
    "color",
    "degrees",
    "distance",
    "dot",
    "down",
    "end_fill",
    "end_poly",
    "fd",
    "fillcolor",
    "filling",
    "forward",
    "get_poly",
    "getpen",
    "getscreen",
    "get_shapepoly",
    "getturtle",
    "goto",
    "heading",
    "hideturtle",
    "home",
    "ht",
    "isdown",
    "isvisible",
    "left",
    "lt",
    "onclick",
    "ondrag",
    "onrelease",
    "pd",
    "pen",
    "pencolor",
    "pendown",
    "pensize",
    "penup",
    "pos",
    "position",
    "pu",
    "radians",
    "right",
    "reset",
    "resizemode",
    "rt",
    "seth",
    "setheading",
    "setpos",
    "setposition",
    "settiltangle",
    "setundobuffer",
    "setx",
    "sety",
    "shape",
    "shapesize",
    "shapetransform",
    "shearfactor",
    "showturtle",
    "speed",
    "st",
    "stamp",
    "tilt",
    "tiltangle",
    "towards",
    "turtlesize",
    "undo",
    "undobufferentries",
    "up",
    "width",
    "write",
    "xcor",
    "ycor",
]


__all__ = (
    _tg_screen_functions
    + _tg_turtle_functions
    + [
        "done",
        "jupyter_renderer",
        "jupyter_sidecar",
        "mainloop",
        "restart",
        "replay_scene",
        "Turtle",
        "Screen",
        "Vec2D",
    ]
)

# The following mechanism makes all methods of RawTurtle and Turtle available
# as functions. So we can enhance, change, add, delete methods to these
# classes and do not need to change anything here.

__func_body = """\
def {name}{paramslist}:
    if {obj} is None:
        {obj} = {init}
    return {obj}.{name}{argslist}
"""


def _make_global_funcs(functions, cls, obj, init):
    for methodname in functions:
        try:
            method = getattr(cls, methodname)
        except AttributeError:
            print("methodname missing:", methodname)
            continue
        pl1, pl2 = getmethparlist(method)
        defstr = __func_body.format(
            obj=obj, init=init, name=methodname, paramslist=pl1, argslist=pl2
        )
        exec(defstr, globals())


_make_global_funcs(_tg_turtle_functions, Turtle, "Turtle._pen", "Turtle()")

_make_global_funcs(_tg_screen_functions, Screen, "Turtle.screen", "Screen()")
