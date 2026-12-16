"""Serializable custom appearance values shared by the two window types."""
from dataclasses import dataclass, fields
import math
import re


def _number(value, fallback, minimum, maximum):
    try:
        number = float(value)
        if math.isfinite(number):
            return min(maximum, max(minimum, number))
    except (TypeError, ValueError, OverflowError):
        pass
    return fallback


def relative_luminance(color: str) -> float:
    """Calculate relative luminance for a six-digit RGB color."""
    rgb = [int(color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4
              for value in rgb]
    return sum(channel * weight for channel, weight in zip(linear, (.2126, .7152, .0722)))


@dataclass
class Appearance:
    image_path: str = ''
    crop_x: float = 0.0
    crop_y: float = 0.0
    crop_width: float = 1.0
    crop_height: float = 1.0
    opacity: float = 1.0
    control_opacity: float = 1.0
    blur: float = 0.0
    font_color: str = '#20243a'
    fit_mode: str = 'cover'

    @property
    def dark_base(self):
        color = self.font_color if re.fullmatch(r'#[0-9a-fA-F]{6}', str(self.font_color)) else '#20243a'
        luminance = relative_luminance(color)
        return (luminance+.05)/(.009+.05) > (.92+.05)/(luminance+.05)

    @classmethod
    def from_value(cls, value):
        if isinstance(value, cls):
            raw = {field.name: getattr(value, field.name) for field in fields(cls)}
        elif isinstance(value, dict):
            raw = {field.name: value[field.name] for field in fields(cls) if field.name in value}
        else:
            raw = {}
        return cls(**raw).sanitized()

    def sanitized(self):
        x = _number(self.crop_x, 0, 0, .999)
        y = _number(self.crop_y, 0, 0, .999)
        color = self.font_color if isinstance(self.font_color, str) else ''
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', color):
            color = '#20243a'
        return Appearance(
            image_path=self.image_path if isinstance(self.image_path, str) else '',
            crop_x=x, crop_y=y,
            crop_width=_number(self.crop_width, 1-x, .001, 1-x),
            crop_height=_number(self.crop_height, 1-y, .001, 1-y),
            opacity=_number(self.opacity, 1, 0, 1),
            control_opacity=_number(self.control_opacity, 1, 0, 1),
            blur=_number(self.blur, 0, 0, 40),
            font_color=color.lower(),
            fit_mode=self.fit_mode if self.fit_mode in ('cover', 'contain') else 'cover',
        )
