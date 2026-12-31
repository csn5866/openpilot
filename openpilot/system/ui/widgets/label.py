import math
from enum import IntEnum
from collections.abc import Callable
from typing import Union
import raylib_nb as rl

from openpilot.system.ui.lib.application import gui_app, FontWeight, DEFAULT_TEXT_SIZE, DEFAULT_TEXT_COLOR, FONT_SCALE, TextAlignment, TextAlignmentVertical
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.lib.emoji import emoji_texture, replace_emoji
from openpilot.system.ui.lib.wrap_text import wrap_text

ICON_PADDING = 15


# TODO: make this common
def _resolve_value(value, default=""):
  if callable(value):
    return value()
  return value if value is not None else default


class ScrollState(IntEnum):
  STARTING = 0
  SCROLLING = 1


# TODO: This should be a Widget class
def gui_label(
  rect: rl.Rectangle,
  text: str,
  font_size: int = DEFAULT_TEXT_SIZE,
  color: rl.Color = DEFAULT_TEXT_COLOR,
  font_weight: FontWeight = FontWeight.NORMAL,
  alignment: int = TextAlignment.LEFT,
  alignment_vertical: int = TextAlignmentVertical.MIDDLE,
  elide_right: bool = True
):
  font = gui_app.font(font_weight)
  text_size = measure_text_cached(font, text, font_size)
  display_text = text

  # Elide text to fit within the rectangle
  if elide_right and text_size.x > rect.width:
    _ellipsis = "..."
    left, right = 0, len(text)
    while left < right:
      mid = (left + right) // 2
      candidate = text[:mid] + _ellipsis
      candidate_size = measure_text_cached(font, candidate, font_size)
      if candidate_size.x <= rect.width:
        left = mid + 1
      else:
        right = mid
    display_text = text[: left - 1] + _ellipsis if left > 0 else _ellipsis
    text_size = measure_text_cached(font, display_text, font_size)

  # Calculate horizontal position based on alignment
  text_x = rect.x + {
    TextAlignment.LEFT: 0,
    TextAlignment.CENTER: (rect.width - text_size.x) / 2,
    TextAlignment.RIGHT: rect.width - text_size.x,
  }.get(alignment, 0)

  # Calculate vertical position based on alignment
  text_y = rect.y + {
    TextAlignmentVertical.TOP: 0,
    TextAlignmentVertical.MIDDLE: (rect.height - text_size.y) / 2,
    TextAlignmentVertical.BOTTOM: rect.height - text_size.y,
  }.get(alignment_vertical, 0)

  # Draw the text in the specified rectangle
  # TODO: add wrapping and proper centering for multiline text
  rl.draw_text_ex(font, display_text, rl.Vector2(text_x, text_y), font_size, 0, color)


# Non-interactive text area. Can render an optional specified icon.
class Label(Widget):
  def __init__(self,
               text: str | Callable[[], str],
               font_size: int = DEFAULT_TEXT_SIZE,
               font_weight: FontWeight = FontWeight.NORMAL,
               text_alignment: int = TextAlignment.CENTER,
               text_alignment_vertical: int = TextAlignmentVertical.MIDDLE,
               text_padding: int = 0,
               text_color: rl.Color = DEFAULT_TEXT_COLOR,
               icon: Union[rl.Texture, None] = None,
               elide_right: bool = False,
               line_scale=1.0,
               ):

    super().__init__()
    self._font_weight = font_weight
    self._font = gui_app.font(self._font_weight)
    self._font_size = font_size
    self._text_alignment = text_alignment
    self._text_alignment_vertical = text_alignment_vertical
    self._text_padding = text_padding
    self._text_color = text_color
    self._icon = icon
    self._elide_right = elide_right
    self._line_scale = line_scale

    self._text = text
    self.set_text(text)

  def set_text(self, text):
    self._text = text
    self._update_text(self._text)

  def set_text_color(self, color):
    self._text_color = color

  def set_font_size(self, size):
    self._font_size = size
    self._update_text(self._text)

  def _update_text(self, text):
    self._text_size = []
    text = _tc_text(_resolve_value(text))

    if self._elide_right:
      display_text = text

      # Elide text to fit within the rectangle
      text_size = measure_text_cached(self._font, text, self._font_size)
      content_width = self._rect.width - self._text_padding * 2
      if self._icon:
        content_width -= self._icon.width + ICON_PADDING
      if text_size.x > content_width:
        _ellipsis = "..."
        left, right = 0, len(text)
        while left < right:
          mid = (left + right) // 2
          candidate = text[:mid] + _ellipsis
          candidate_size = measure_text_cached(self._font, candidate, self._font_size)
          if candidate_size.x <= content_width:
            left = mid + 1
          else:
            right = mid
        display_text = text[: left - 1] + _ellipsis if left > 0 else _ellipsis

      self._text_wrapped = [display_text]
    else:
      self._text_wrapped = wrap_text(self._font, text, self._font_size, round(self._rect.width - (self._text_padding * 2)))

    for t in self._text_wrapped:
      self._text_size.append(measure_text_cached(self._font, t, self._font_size))

  def _render(self, _):
    # Text can be a callable
    # TODO: cache until text changed
    self._update_text(self._text)

    text_size = self._text_size[0] if self._text_size else rl.Vector2(0.0, 0.0)
    if self._text_alignment_vertical == TextAlignmentVertical.MIDDLE:
      total_text_height = sum(ts.y for ts in self._text_size) or self._font_size * FONT_SCALE
      text_pos = rl.Vector2(self._rect.x, (self._rect.y + (self._rect.height - total_text_height) // 2))
    elif self._text_alignment_vertical == TextAlignmentVertical.BOTTOM:
      total_text_height = sum(ts.y for ts in self._text_size) or self._font_size * FONT_SCALE
      text_pos = rl.Vector2(self._rect.x, self._rect.y + self._rect.height - total_text_height)
    else:
      text_pos = rl.Vector2(self._rect.x, self._rect.y)

    if self._icon:
      icon_y = self._rect.y + (self._rect.height - self._icon.height) / 2
      if len(self._text_wrapped) > 0:
        if self._text_alignment == TextAlignment.LEFT:
          icon_x = self._rect.x + self._text_padding
          text_pos.x = self._rect.x + self._icon.width + ICON_PADDING
        elif self._text_alignment == TextAlignment.CENTER:
          total_width = self._icon.width + ICON_PADDING + text_size.x
          icon_x = self._rect.x + (self._rect.width - total_width) / 2
          text_pos.x = self._rect.x + self._icon.width + ICON_PADDING
        else:
          icon_x = (self._rect.x + self._rect.width - text_size.x - self._text_padding) - ICON_PADDING - self._icon.width
      else:
        icon_x = self._rect.x + (self._rect.width - self._icon.width) / 2
      rl.draw_texture_v(self._icon, rl.Vector2(icon_x, icon_y), rl.WHITE)

    for text, text_size in zip(self._text_wrapped, self._text_size, strict=True):
      line_pos = rl.Vector2(text_pos.x, text_pos.y)
      if self._text_alignment == TextAlignment.LEFT:
        line_pos.x += self._text_padding
      elif self._text_alignment == TextAlignment.CENTER:
        line_pos.x += (self._rect.width - text_size.x) // 2
      elif self._text_alignment == TextAlignment.RIGHT:
        line_pos.x += self._rect.width - text_size.x - self._text_padding

      rl.draw_text_ex(self._font, text, line_pos, self._font_size, 0, self._text_color)
      text_pos.y += (text_size.y or self._font_size * FONT_SCALE) * self._line_scale


class UnifiedLabel(Widget):
  """
  Unified label widget that combines functionality from gui_label and Label.

  Supports:
  - Text wrapping
  - Automatic eliding (single-line or multiline)
  - Proper multiline vertical alignment
  - Height calculation for layout purposes
  """
  # Shimmer constants
  SHIMMER_BAND_WIDTH = 0.3       # shimmer width as fraction of text width
  SHIMMER_BLUR_RADIUS = 0.12     # gaussian blur as fraction of text width
  SHIMMER_CYCLE_PERIOD = 2.5     # seconds per full shimmer cycle
  SHIMMER_SWEEP_FRACTION = 0.9   # fraction of cycle spent sweeping (rest is pause)
  SHIMMER_LOW_OPACITY = 0.65     # text opacity at rest, shimmer brings to 1.0

  def __init__(self,
               text: str | Callable[[], str],
               font_size: int = DEFAULT_TEXT_SIZE,
               font_weight: FontWeight = FontWeight.NORMAL,
               text_color: rl.Color = DEFAULT_TEXT_COLOR,
               alignment: int = TextAlignment.LEFT,
               alignment_vertical: int = TextAlignmentVertical.TOP,
               text_padding: int = 0,
               max_width: int | None = None,
               elide: bool = True,
               wrap_text: bool = True,
               scroll: bool = False,
               line_height: float = 1.0,
               letter_spacing: float = 0.0,
               shimmer: bool = False):
    super().__init__()
    self._text = text
    self._font_size = font_size
    self._font_weight = font_weight
    self._font = gui_app.font(self._font_weight)
    self._text_color = text_color
    self._alignment = alignment
    self._alignment_vertical = alignment_vertical
    self._text_padding = text_padding
    self._max_width = max_width
    self._elide = elide
    self._wrap_text = wrap_text
    self._scroll = scroll
    self._line_height = line_height * 0.9
    self._letter_spacing = letter_spacing  # 0.1 = 10%
    self._spacing_pixels = font_size * letter_spacing

    # Shimmer state
    self._shimmer = shimmer
    self._shimmer_start_time = 0.0

    # Scroll state
    self._scroll = scroll
    self._needs_scroll = False
    self._scroll_offset = 0
    self._scroll_pause_t: float | None = None
    self._scroll_state: ScrollState = ScrollState.STARTING

    # Scroll mode does not support eliding or multiline wrapping
    if self._scroll:
      self._elide = False
      self._wrap_text = False

    self._underline: str | None = None
    self._underline_from = 0

    # Cached data
    self._cached_text: str | None = None
    self._emoji: dict[str, str] = {}
    self._cached_wrapped_lines: list[str] = []
    self._cached_line_sizes: list[rl.Vector2] = []
    self._cached_total_height: float | None = None
    self._cached_width: float = -1

    # If max_width is set, initialize rect size for Scroller support
    if max_width is not None:
      self._rect.width = max_width
      self._rect.height = self.get_content_height(max_width)

  def set_text(self, text: str | Callable[[], str]):
    """Update the text content."""
    self._text = text
    # No need to update cache here, will be done on next render if needed

  @property
  def text(self) -> str:
    """Get the current text content."""
    return str(_resolve_value(self._text))

  @property
  def font_size(self) -> int:
    return self._font_size

  @property
  def text_width(self) -> float:
    return max((s.x for s in self._cached_line_sizes), default=0.0)

  def set_text_color(self, color: rl.Color):
    """Update the text color."""
    self._text_color = color

  def set_color(self, color: rl.Color):
    """Update the text color (alias for set_text_color)."""
    self.set_text_color(color)

  def set_font_size(self, size: int):
    """Update the font size."""
    if self._font_size != size:
      self._font_size = size
      self._spacing_pixels = size * self._letter_spacing  # Recalculate spacing
      self._cached_text = None  # Invalidate cache

  def set_underline(self, phrase: str | None):
    """Underline the first occurrence of phrase, across line wraps."""
    self._underline = phrase

  def set_line_height(self, line_height: float):
    """Update line height (multiplier, e.g., 1.0 = default)."""
    new_line_height = line_height * 0.9
    if self._line_height != new_line_height:
      self._line_height = new_line_height
      self._cached_text = None  # Invalidate cache (affects total height)

  def set_font_weight(self, font_weight: FontWeight):
    """Update the font weight."""
    if self._font_weight != font_weight:
      self._font_weight = font_weight
      self._font = gui_app.font(self._font_weight)
      self._cached_text = None  # Invalidate cache

  def set_alignment(self, alignment: int):
    """Update the horizontal text alignment."""
    self._alignment = alignment

  def set_alignment_vertical(self, alignment_vertical: int):
    """Update the vertical text alignment."""
    self._alignment_vertical = alignment_vertical

  def reset_scroll(self):
    """Reset scroll state to initial position."""
    self._scroll_offset = 0
    self._scroll_pause_t = None
    self._scroll_state = ScrollState.STARTING

  def show_event(self):
    super().show_event()
    if self._shimmer:
      self.reset_shimmer()

  def reset_shimmer(self, offset: float = 0.0):
    """Reset shimmer animation timing."""
    self._shimmer_start_time = rl.get_time() + offset

  def set_max_width(self, max_width: int | None):
    """Set the maximum width constraint for wrapping/eliding."""
    if self._max_width != max_width:
      self._max_width = max_width
      self._cached_text = None  # Invalidate cache
      # Update rect size for Scroller support
      if max_width is not None:
        self._rect.width = max_width
        self._rect.height = self.get_content_height(max_width)

  def _update_text_cache(self, available_width: float):
    """Update cached text processing data."""
    text = self.text if getattr(self, "_verbatim", False) else _tc_text(self.text)

    # Check if cache is still valid
    if (self._cached_text == text and
        self._cached_width == available_width and
        self._cached_wrapped_lines):
      return

    self._cached_text = text
    self._cached_width = available_width
    text, self._emoji = replace_emoji(text, gui_app.font_chars)

    # Determine wrapping width
    content_width = available_width - (self._text_padding * 2)
    if content_width <= 0:
      content_width = 1

    # Wrap text if enabled
    if self._wrap_text:
      self._cached_wrapped_lines = wrap_text(self._font, text, self._font_size, content_width, self._spacing_pixels)
    else:
      # Split by newlines but don't wrap
      self._cached_wrapped_lines = text.split('\n') if text else [""]

    # Elide lines if needed (for width constraint)
    self._cached_wrapped_lines = [self._elide_line(line, content_width) for line in self._cached_wrapped_lines]

    if self._scroll:
      self._cached_wrapped_lines = self._cached_wrapped_lines[:1]  # Only first line for scrolling

    # Process each line: measure
    self._cached_line_sizes = []

    for line in self._cached_wrapped_lines:
      # Empty lines should still have height (use font size as line height)
      if not line:
        size = rl.Vector2(0, self._font_size * FONT_SCALE)
      else:
        size = measure_text_cached(self._font, line, self._font_size, self._spacing_pixels)

      # This is the only line
      if self._scroll:
        self._needs_scroll = size.x > content_width

      self._cached_line_sizes.append(size)

    # Calculate total height
    # Each line contributes its measured height * line_height (matching Label's behavior)
    # This includes spacing to the next line
    if self._cached_line_sizes:
      # Match the rendering logic: first line doesn't get line_height scaling
      total_height = 0.0
      for idx, size in enumerate(self._cached_line_sizes):
        if idx == 0:
          total_height += size.y
        else:
          total_height += size.y * self._line_height
      self._cached_total_height = total_height
    else:
      self._cached_total_height = 0.0

  def _elide_line(self, line: str, max_width: float, force: bool = False) -> str:
    """Elide a single line if it exceeds max_width. If force is True, always elide even if it fits."""
    if not self._elide and not force:
      return line

    text_size = measure_text_cached(self._font, line, self._font_size, self._spacing_pixels)
    if text_size.x <= max_width and not force:
      return line

    ellipsis = "..."
    # If force=True and line fits, just append ellipsis without truncating
    if force and text_size.x <= max_width:
      ellipsis_size = measure_text_cached(self._font, ellipsis, self._font_size, self._spacing_pixels)
      if text_size.x + ellipsis_size.x <= max_width:
        return line + ellipsis
      # If line + ellipsis doesn't fit, need to truncate
      # Fall through to binary search below

    left, right = 0, len(line)
    while left < right:
      mid = (left + right) // 2
      candidate = line[:mid] + ellipsis
      candidate_size = measure_text_cached(self._font, candidate, self._font_size, self._spacing_pixels)
      if candidate_size.x <= max_width:
        left = mid + 1
      else:
        right = mid
    return line[:left - 1] + ellipsis if left > 0 else ellipsis

  def get_content_height(self, max_width: float) -> float:
    """
    Returns the height needed for text at given max_width.
    Similar to HtmlRenderer.get_total_height().
    """
    # Use max_width if provided, otherwise use self._max_width or a default
    width = max_width if max_width > 0 else (self._max_width if self._max_width else 1000)
    self._update_text_cache(width)

    if self._cached_total_height is not None:
      return self._cached_total_height
    return 0.0

  def _render(self, _):
    """Render the label."""
    if self._rect.width <= 0 or self._rect.height <= 0:
      return

    # Determine available width
    available_width = self._rect.width
    if self._max_width is not None:
      available_width = min(available_width, self._max_width)

    # Update text cache
    self._update_text_cache(int(available_width))

    if not self._cached_wrapped_lines:
      return

    # Calculate which lines fit in the available height
    visible_lines: list[str] = []
    visible_sizes: list[rl.Vector2] = []

    current_height = 0.0
    broke_early = False
    for line, size in zip(
      self._cached_wrapped_lines,
      self._cached_line_sizes,
      strict=True):

      # Calculate height needed for this line
      # Each line contributes its height * line_height (matching Label's behavior)
      line_height_needed = size.y * self._line_height

      # Check if this line fits
      if current_height + line_height_needed > self._rect.height:
        # This line doesn't fit
        if len(visible_lines) == 0:
          # First line doesn't fit by height - still show it (will be clipped by scissor if needed)
          # Continue to add this line below
          pass
        else:
          # We have visible lines and this one doesn't fit - mark that we broke early
          broke_early = True
          break

      visible_lines.append(line)
      visible_sizes.append(size)

      current_height += line_height_needed

    # If we broke early (there are more lines that don't fit) and elide is enabled, elide the last visible line
    if broke_early and len(visible_lines) > 0 and self._elide:
      content_width = int(available_width - (self._text_padding * 2))
      if content_width <= 0:
        content_width = 1

      last_line_idx = len(visible_lines) - 1
      last_line = visible_lines[last_line_idx]
      # Force elide the last line to show "..." even if it fits in width (to indicate more content)
      elided = self._elide_line(last_line, content_width, force=True)
      visible_lines[last_line_idx] = elided
      visible_sizes[last_line_idx] = measure_text_cached(self._font, elided, self._font_size, self._spacing_pixels)

    if not visible_lines:
      return

    self._tc_draw_size, visible_sizes = self._tc_offroad_sizes(visible_lines, visible_sizes, available_width)

    # Calculate total visible text block height
    # First line is not changed by line_height scaling
    total_visible_height = 0.0
    for idx, size in enumerate(visible_sizes):
      if idx == 0:
        total_visible_height += size.y
      else:
        total_visible_height += size.y * self._line_height

    # Calculate vertical alignment offset
    if self._alignment_vertical == TextAlignmentVertical.TOP:
      start_y = self._rect.y
    elif self._alignment_vertical == TextAlignmentVertical.BOTTOM:
      start_y = self._rect.y + self._rect.height - total_visible_height
    else:  # TEXT_ALIGN_MIDDLE
      start_y = self._rect.y + (self._rect.height - total_visible_height) / 2

    # Only scissor when we know there is a single scrolling line
    # Pad a little since descenders like g or j may overflow below rect from font_scale
    if self._needs_scroll:
      rl.begin_scissor_mode(int(self._rect.x), int(self._rect.y - self._font_size / 2), int(self._rect.width), int(self._rect.height + self._font_size))

    # Render each line
    current_y = start_y
    self._underline_from = 0
    for idx, (line, size) in enumerate(zip(visible_lines, visible_sizes, strict=True)):
      if self._needs_scroll:
        if self._scroll_state == ScrollState.STARTING:
          if self._scroll_pause_t is None:
            self._scroll_pause_t = rl.get_time() + 2.0
          if rl.get_time() >= self._scroll_pause_t:
            self._scroll_state = ScrollState.SCROLLING
            self._scroll_pause_t = None

        elif self._scroll_state == ScrollState.SCROLLING:
          self._scroll_offset -= 0.8 / 60. * gui_app.target_fps
          # don't fully hide
          if self._scroll_offset <= -size.x - self._rect.width / 3:
            self._scroll_offset = 0
            self._scroll_state = ScrollState.STARTING
            self._scroll_pause_t = None
      else:
        self.reset_scroll()

      self._render_line(line, size, current_y)
      if self._underline and not self._needs_scroll and not self._emoji:
        self._draw_underline(self._underline, line, current_y)

      # Draw 2nd instance for scrolling
      if self._needs_scroll and self._scroll_state != ScrollState.STARTING:
        text2_scroll_offset = size.x + self._rect.width / 3
        self._render_line(line, size, current_y, text2_scroll_offset)

      # Move to next line (if not last line)
      if idx < len(visible_lines) - 1:
        # Use current line's height * line_height for spacing to next line
        current_y += size.y * self._line_height

    if self._needs_scroll:
      # draw black fade on left and right
      fade_width = 20
      right_x = int(self._rect.x) + int(self._rect.width) - fade_width
      rl.draw_rectangle_gradient_h(right_x, int(self._rect.y), fade_width, int(self._rect.height), rl.BLANK, rl.BLACK)

      # stop drawing left fade once text scrolls past
      text_width = visible_sizes[0].x if visible_sizes else 0
      first_copy_in_view = self._scroll_offset + text_width > 0
      draw_left_fade = self._scroll_state != ScrollState.STARTING and first_copy_in_view
      if draw_left_fade:
        rl.draw_rectangle_gradient_h(int(self._rect.x), int(self._rect.y), fade_width, int(self._rect.height), rl.BLACK, rl.BLANK)

      rl.end_scissor_mode()

  def _shimmer_alpha(self, char_x: float, shimmer_left: float, shimmer_width: float) -> float:
    """Compute shimmer opacity multiplier for a character at the given x position."""
    sigma = shimmer_width * self.SHIMMER_BLUR_RADIUS
    if sigma <= 0:
      return self.SHIMMER_LOW_OPACITY

    elapsed = rl.get_time() - self._shimmer_start_time
    t_raw = (elapsed % self.SHIMMER_CYCLE_PERIOD) / self.SHIMMER_CYCLE_PERIOD
    t_clamped = max(0.0, min(t_raw / self.SHIMMER_SWEEP_FRACTION, 1.0))
    t = t_clamped * t_clamped * (3.0 - 2.0 * t_clamped)  # smoothstep

    margin = shimmer_width * self.SHIMMER_BAND_WIDTH
    center = shimmer_left + shimmer_width + margin - t * (shimmer_width + 2.0 * margin)

    d = char_x - center
    shimmer = math.exp(-0.5 * d * d / (sigma * sigma))
    return self.SHIMMER_LOW_OPACITY + (1.0 - self.SHIMMER_LOW_OPACITY) * shimmer

  def _tc_offroad_sizes(self, lines, sizes, width):
    # Use the same glyph measurement and spacing as the renderer. Preserve original line breaks.
    if (_tc_lang.language != "zh-CHT" or self._needs_scroll or self._underline or self._shimmer or self._emoji
        or getattr(self, "_verbatim", False) or self._font_size > 54 or not self._font_size
        or not any(_tc_re.search(r"[一-鿿]", line) for line in lines)):
      return self._font_size, sizes
    import sys
    state = getattr(sys.modules.get("openpilot.selfdrive.ui.ui_state"), "ui_state", None)
    if state is None or not state.is_offroad():
      return self._font_size, sizes
    w = width - 2 * self._text_padding - 4
    h = self._rect.height - 2
    if self._alignment_vertical == TextAlignmentVertical.TOP and len(lines) == 1:
      # Top titles can share the tile with a subtitle and a toggle in the corner.
      if 120 <= self._rect.height <= 140 and width >= 300:
        h = min(h, 68)
        w -= 48
    if w <= 0 or h <= 0:
      return self._font_size, sizes
    for pct in (125, 120, 115, 110, 105):
      target = round(self._font_size * pct / 100)
      adjusted = [measure_text_cached(self._font, line, target, self._spacing_pixels) if line
                  else rl.Vector2(0, target * FONT_SCALE) for line in lines]
      block = adjusted[0].y + sum(sz.y * self._line_height for sz in adjusted[1:])
      if block <= h and all(sz.x <= w for sz in adjusted):
        return target, adjusted
    return self._font_size, sizes

  def _render_line(self, line, size, current_y, x_offset=0.0):
    # Calculate horizontal position
    if self._alignment == TextAlignment.LEFT:
      line_x = self._rect.x + self._text_padding
    elif self._alignment == TextAlignment.CENTER:
      line_x = self._rect.x + (self._rect.width - size.x) / 2
    elif self._alignment == TextAlignment.RIGHT:
      line_x = self._rect.x + self._rect.width - size.x - self._text_padding
    else:
      line_x = self._rect.x + self._text_padding
    line_x += self._scroll_offset + x_offset

    if self._emoji:
      self._render_line_emoji(line, line_x, current_y)
    elif self._shimmer:
      self._render_line_shimmer(line, line_x, current_y)
    else:
      self._render_line_normal(line, line_x, current_y)

  def _draw_underline(self, phrase: str, line: str, current_y: float):
    text = self.text if getattr(self, "_verbatim", False) else _tc_text(self.text)
    start = text.find(phrase)
    line_start = text.find(line, self._underline_from)
    if start < 0 or line_start < 0:  # elided lines aren't in the text
      return
    self._underline_from = line_start + len(line)
    a, b = max(start, line_start), min(start + len(phrase), line_start + len(line))
    if a >= b:
      return
    seg = line[a - line_start:b - line_start].strip()
    if not seg:
      return
    a = line_start + line.index(seg, a - line_start)
    x = self._rect.x + self._text_padding + self._scroll_offset
    if a > line_start:
      x += measure_text_cached(self._font, line[:a - line_start], self._font_size, self._spacing_pixels).x
    width = measure_text_cached(self._font, seg, self._font_size, self._spacing_pixels).x
    rl.draw_rectangle_rec(rl.Rectangle(x, current_y + self._font_size * 1.02, width, 3), self._text_color)

  def _render_line_normal(self, line, line_x, current_y):
    line_pos = rl.Vector2(line_x, current_y)
    rl.draw_text_ex(self._font, line, line_pos, getattr(self, "_tc_draw_size", self._font_size), self._spacing_pixels, self._text_color)

  def _render_line_emoji(self, line, line_x, current_y):
    # draw text runs, and each emoji centered over its two placeholders
    line_height = self._font_size * FONT_SCALE
    i = 0
    while i < len(line):
      is_emoji = line[i] in self._emoji
      j = i + 1
      while j < len(line) and not is_emoji and line[j] not in self._emoji:
        j += 1
      x = line_x + (measure_text_cached(self._font, line[:i], self._font_size, self._spacing_pixels).x + self._spacing_pixels if i else 0)
      if not is_emoji:
        rl.draw_text_ex(self._font, line[i:j], rl.Vector2(x, current_y), self._font_size, self._spacing_pixels, self._text_color)
      elif line[i - 1:i] != line[i]:
        width = measure_text_cached(self._font, line[i] * 2, self._font_size, self._spacing_pixels).x
        texture = emoji_texture(self._emoji[line[i]])
        scale = min(width, line_height * 0.85) / max(texture.width, texture.height)
        pos = rl.Vector2(x + (width - texture.width * scale) / 2, current_y + (line_height - texture.height * scale) / 2)
        rl.draw_texture_ex(texture, pos, 0.0, scale, rl.Color(255, 255, 255, self._text_color.a))
      i = j

  def _render_line_shimmer(self, line, line_x, current_y):
    # Shimmer range based on widest line so sweep is even across all lines
    max_width = self.text_width
    if self._alignment == TextAlignment.RIGHT:
      shimmer_left = self._rect.x + self._rect.width - self._text_padding - max_width
    elif self._alignment == TextAlignment.CENTER:
      shimmer_left = self._rect.x + (self._rect.width - max_width) / 2
    else:
      shimmer_left = self._rect.x + self._text_padding

    base_a = self._text_color.a / 255.0
    cursor_x = line_x
    for ch in line:
      char_width = measure_text_cached(self._font, ch, self._font_size, self._spacing_pixels).x
      char_center_x = cursor_x + char_width / 2.0
      alpha = int(255 * self._shimmer_alpha(char_center_x, shimmer_left, max_width) * base_a)
      color = rl.Color(self._text_color.r, self._text_color.g, self._text_color.b, alpha)
      rl.draw_text_ex(self._font, ch, rl.Vector2(cursor_x, current_y), self._font_size, 0, color)
      cursor_x += char_width + self._spacing_pixels


# Display-only translations for the C4 touchscreen. Keep raw control values intact.
from openpilot.system.ui.lib.multilang import multilang as _tc_lang
import re as _tc_re

def _tc_text(value):
  if _tc_lang.language != 'zh-CHT' or not isinstance(value, str) or not value:
    return value
  if value in _TC_STATIC:
    return _tc_lang.tr(value)
  if value.startswith('slide to\n'):
    return _tc_lang.tr('slide to\n{}').format(_tc_lang.tr(value[9:]))
  if value.startswith('Disengage to '):
    return _tc_lang.tr('Disengage to {}').format(_tc_lang.tr(value[13:]))
  if value.startswith('please wait') and value[11:].strip('.') == '':
    return _tc_lang.tr('please wait{}').format(value[11:])
  return value

def _tc_notice(value):
  if _tc_lang.language != 'zh-CHT':
    return value.lower()
  text = _tc_lang.tr(value)
  if text != value:
    return text
  for pattern, translated in _TC_NUMBERS:
    found = pattern.fullmatch(value)
    if found:
      return translated.format(*found.groups())
  if value.startswith('Driving Personality: '):
    return '駕駛風格：' + _tc_lang.tr(value.split(': ', 1)[1].lower())
  return value

_TC_NUMBERS = [(_tc_re.compile(p, _tc_re.I), t) for p, t in (
  (r'Drive above (.+) to engage', '車速超過 {} 才能啟用'),
  (r'Drive above (.+)', '車速請超過 {}'),
  (r'Steer Assist Unavailable Below (.+)', '低於 {} 無轉向輔助'),
  (r'Calibrating: (.+)', '校正中：{}'),
  (r'Recalibrating: (.+)', '重新校正中：{}'),
  (r'(\d+) minutes? Left', '剩餘 {} 分鐘'),
  (r'(.+%) full', '已使用 {}'),
  (r'(.+%) used', '已使用 {}'),
  (r'(.+%) frames dropped', '遺失 {} 影格'),
  (r'Speed Error: (.+)', '速度誤差：{}'),
  (r'Remount Device \(Pitch: (.+), Yaw: (.+)\)', '重新安裝（俯仰 {}、偏航 {}）'),
  (r'Angle offset too high \(Offset: (.+)\)', '角度偏差過大（{}）'),
  (r'Steering rack geometry may be off \(Ratio: (.+)\)', '轉向幾何可能異常（比值 {}）'),
  (r'Check tires, pressure, or alignment \(Factor: (.+)\)', '檢查輪胎、胎壓與定位（係數 {}）'),
  (r'Gas: (.+), Steer: (.+)', '油門 {}、轉向 {}'),
  (r'Speed Limit Assist: set to (.+) to engage', '速限輔助：設為 {} 才能啟用'),
  (r'Adjusting to (.+) speed limit', '正調整至速限 {}'),
)]

_TC_STATIC = frozenset([' MB', ' Steering torque response calibration is complete.', ' Steering torque response calibration is {}% complete.', ' Your device is pointed {:.1f}° {} and {:.1f}° {}.', ' ft', ' km', ' m', ' mi', '1 year of drive storage', '24/7 LTE connectivity', '<b>Unsupported branch detected</b> - The current version of <b><u>%1</u></b> branch is no longer supported on the comma three. Please go to <b>[Device > Software]</b> and install a supported branch with <b><u>-tici</u></b> in the branch name for the comma three.', "<b>WARNING: sunnypilot longitudinal control is in alpha for this car and may disable Automatic Emergency Braking (AEB).</b><br><br>On this car, sunnypilot defaults to the car's built-in ACC instead of sunnypilot's longitudinal control. Enable this to switch to sunnypilot longitudinal control. Enabling Experimental mode is recommended when enabling sunnypilot longitudinal control alpha. Changing this setting will restart sunnypilot if the car is powered on.", '<br><br>Steering lag calibration is complete.', '<br><br>Steering lag calibration is {}% complete.', 'A driver assistance system is not a self-driving car.', 'A green border will appear around the screen whenever openpilot is engaged.', 'ACTIVE', 'ADB (Android Debug Bridge) allows connecting to your device over USB or over the network. See https://docs.comma.ai/how-to/connect-to-comma for more info.', 'ADD', 'AEB: Risk of Collision', 'APN Setting', 'Abnormal tire stiffness', 'Above 20 mph (32 km/h), signal and nudge the wheel to initiate.', 'Access the device remotely using your SSH keys.', 'Acknowledge Excessive Actuation', 'Adaptive Cruise Disabled', "Adds a gentle nudge toward lane center on top of the model's own steering, stronger when lane lines are clear. Yields around obstacles. Not available with the Default model.", 'Adjust the Max Speed', 'Adjust the max speed using your cruise control buttons.', 'Advanced', 'Aggressive', 'Agree', 'Allow cellular data roaming.', 'Alongside this path, lane lines are displayed in white and road edges are displayed in red.', 'Always keep hands on wheel and eyes on road', 'Always-On Driver Monitoring', 'Are you sure you want to power off?', 'Are you sure you want to reboot?', 'Are you sure you want to reset calibration?', 'Are you sure you want to uninstall?', 'Auto adjusting to last speed limit', 'Auto adjusting to speed limit', 'Automatic Lane Centering is OFF', 'Avoid construction barriers, cones, or pedestrians.', 'BRAKE!', 'Back', 'Be ready to take over at any time', 'Become a comma prime member at connect.comma.ai', 'Before we continue, please confirm the following:', 'Begin Training', 'Big Model Failed', 'Big Model Failed ', 'Big Model Loading', 'Big Model Ready', 'Blendful', 'Bookmark Saved', 'Bookmark connect.comma.ai to your home screen to use it like an app', 'Both steering and distance to the lead car will be managed by openpilot until the brake pedal is pressed to disengage.', "Both steering and distance to the lead car will be managed by openpilot until you press the brake pedal or your car's cancel button.", 'Brake Hold Active', 'CAN Bus Disconnected', 'CAN Bus Disconnected: Check Connections', 'CAN Bus Disconnected: Likely Faulty Cable', 'CHANGE', 'CHECK', 'CONNECT', 'CONNECTING...', 'Calibrating', 'Calibration Incomplete', 'Calibration Invalid', 'Calibration Invalid: Remount Device & Recalibrate', 'Calibration in Progress', 'Camera Frame Rate Low', 'Camera Frame Rate Low: Reboot Your Device', 'Camera Malfunction', 'Camera Malfunction: Reboot Your Device', 'Cancel', 'Cancel Pressed', 'Car', 'Car Detected in Blindspot', 'Car Not Ready', 'Car Unrecognized', 'Car in Blindspot', "Car not recognized. sunnypilot was unable to identify your car. It's either unsupported or its ECUs are not recognized. Please select your vehicle manually at https://www.sunnylink.ai/. Need help? Visit https://community.sunnypilot.ai/", 'Cellular Metered', 'Change Language', 'Change lanes with driver assistance.', 'Changing Lanes', 'Changing this setting will restart sunnypilot if the car is powered on.', "Check the lane is clear. Once started, sunnypilot won't stop for other cars.", 'Chestnut USB link is slow. Check the USB cable. The current speed is %1.', 'Chestnut detected! Switch to the %1 branch to use chestnut-class models.', 'Chestnut model error. Restart the car to retry.', 'Chestnut not detected. Check USB and 12V connections, then restart the car.', 'Chestnut overheated. Ensure good airflow.', 'Chestnut update failed. Check the USB cable.', 'Choose your sponsorship tier and confirm your support', 'Click "add new device" and scan the QR code on the right', 'Close', 'Communication Issue Between Processes', 'Confirm Lane Change', 'Congratulations! You have completed openpilot training.', 'Connect it to a good USB-C adapter and Wi-Fi.', "Connect to the internet. sunnypilot won't automatically start until it connects to the internet to check for updates.", 'Contact comma.ai/support', 'Control the car with a joystick for debugging.', 'Controls Mismatch', 'Controls Mismatch: Lateral', 'Cruise Canceled', 'Cruise Fault: Restart the Car', 'Cruise Fault: Restart the car to engage', 'Cruise Is Off', 'Cruise was on at startup', 'Current Version', 'DISENGAGE IMMEDIATELY', 'DOWNLOAD', 'Dashcam Mode', 'Dashcam mode', 'Dashcam mode for unsupported car', 'Decline', 'Decline, uninstall sunnypilot', 'Determine a path to drive.', 'Developer', 'Device', 'Device Remount Detected: Recalibrating', "Device mount changed. sunnypilot detected a change in the device's mounting position. Ensure the device is fully seated in the mount and the mount is firmly secured to the windshield.", 'Device must be registered with the comma.ai backend to pair.', "Device not registered. This device failed to register with comma.ai, so it won't connect or upload to comma.ai servers and receives no support. If you purchased it at comma.ai/shop, open a ticket at comma.ai/support.", 'Device overheated. The system is cooling down before starting. Current internal component temperature: %1.', "Disable your car's stock LKAS to engage", "Disengage at any time by pressing the brake or your car's cancel button.", 'Disengage on Accelerator Pedal', 'Disengage openpilot', 'Disengage to Power Off', 'Disengage to Reboot', 'Disengage to Reset Calibration', 'Disengage to {}', 'Display speed in km/h instead of mph.', 'Distracted Driving', 'Dongle ID', 'Door Open', 'Download', 'Drive above {} to engage', 'Drive to Calibrate', 'Driver Camera', 'Driver Distracted', 'Driver Monitoring', 'Driver Unresponsive', 'Driving Model Lagging', 'Driving Personality', 'EDIT', 'ERROR', 'Early Access: Become a sunnypilot Sponsor', 'Electronic Stability Control Active', 'Electronic Stability Control Disabled', 'Emergency Braking: Risk of Collision', 'Enable', 'Enable ADB', 'Enable Adaptive Cruise to Engage', 'Enable Lane Departure Warnings', 'Enable Main Switch to Engage', 'Enable Roaming', 'Enable SSH', 'Enable Tethering', 'Enable driver monitoring even when sunnypilot is not engaged.', 'Enable sunnypilot', "Enable to use sunnypilot driver assistance.\nDisable to use your car's stock driver assistance.", "Enable your car's LKAS to engage", 'Enabling this will switch to openpilot longitudinal control.', 'Engage openpilot', 'Engage sunnypilot with your cruise control buttons.', 'Ensure road ahead is clear', "Ensure you're connected to the internet and try again.", 'Enter APN', 'Enter SSID', 'Enter new tethering password', 'Enter password', 'Enter search query', 'Enter your GitHub username', 'Error', 'Ethernet', "Excessive %1 actuation. This was detected on your last drive. Please visit https://community.sunnypilot.ai/ and share your device's Dongle ID for troubleshooting.", 'Excessive Actuation', 'FORGETTING...', "Failed to get available branches. Ensure you're connected to the internet and try again.", 'Fan Malfunction', 'Finish Setup', 'Finish Training', 'Finish setup. Pair your device with comma connect to view recent drives and bookmarked routes.', 'Firehose', 'Firehose Mode', "Firehose Mode can also work while you're driving if connected to a hotspot or unlimited SIM card.", 'Firehose Mode maximizes your training data uploads to improve openpilot.', 'Follow the prompts to complete the pairing process', 'For a deeper reset, go to\nhttps://flash.comma.ai', "For maximum effectiveness, bring your device inside and connect to a good USB-C adapter and Wi-Fi weekly.\n\nFirehose Mode can also work while you're driving if connected to a hotspot or unlimited SIM card.\n\n\nFrequently Asked Questions\n\nDoes it matter how or where I drive? Nope, just drive as you normally would.\n\nDo all of my segments get pulled in Firehose Mode? No, we selectively pull a subset of your segments.\n\nWhat's a good USB-C adapter? Any fast phone or laptop charger should be fine.\n\nDoes it matter which software I run? Yes, only upstream openpilot (and particular forks) are able to be used for training.", 'For maximum effectiveness, bring your device inside weekly.', 'Forget', 'Forget Wi-Fi Network "{}"?', 'GOOD', 'GPS fix', 'Gear not D', 'Go to https://connect.comma.ai on your phone', 'Grant SSH access to all public keys in your GitHub settings. Only enter your own username.', 'HIGH', 'Harness Relay Malfunction', 'Help improve driver monitoring by including your driving data in the training data set.', 'Hidden Network', 'How to change lanes with openpilot', 'How to disengage openpilot', 'How to engage and control openpilot', 'I will be ready to take over at any time!', 'I will be ready to take over at any time.', 'I will keep my eyes on the road.', 'INACTIVE: connect to an unmetered network', 'INSTALL', 'IP Address', 'If it does not have a clear view of the driver, unplug and remount.', 'If no triangle is present, your car may be using its stock ACC system, and some openpilot features may not be available.', "If openpilot senses that your eyes aren't on the road, the system will go through a series of alerts and actions.", 'If sponsorship status was not updated, please contact a moderator on the community forum at https://community.sunnypilot.ai', 'If the problem persists, the system will begin decelerating the vehicle.', 'If you are distracted, openpilot will show alerts of increasing severity, and you will be locked out from engaging.', 'If you are traveling above 20 mph (32 km/h), openpilot can perform a lane change.', 'Improve Driver Monitoring', 'Incompatible sunnypilot version.', 'Initial Max Speed', 'Install Update', 'Invalid LKAS setting', 'Invalid URL: ', 'It can assist with steering, accelerating, and braking.', 'It can slow for curves, stop for stop signs, stop for red lights, and more.', 'It works with an attentive driver, not without one. You must be ready to take over at all times.', 'Join our Community Forum at https://community.sunnypilot.ai and reach out to a moderator if you have issues', 'Joystick Debug Mode', 'Joystick Mode', 'KPH', 'Keep in mind that it is not capable of checking if a lane change is safe. This is your job.', 'Keep in mind that openpilot will not recognize certain scenarios including construction zones, close cut-ins, or pedestrians.', 'LKAS Fault: Restart the Car', 'LKAS Fault: Restart the car to engage', 'LOADING', 'Lane Change Unavailable: Road Edge', 'Lane Departure Detected', 'Lateral Maneuver Mode', "Let's review the functionality and limitations of openpilot before getting started.", "Let's review. openpilot can:", 'Limited Features', 'Longitudinal Maneuver Mode', 'Low Communication Rate Between Processes', 'Low Memory', 'Low Memory: Reboot Your Device', 'MAX', 'MPH', 'Maintain a maximum speed.', 'Maintain a safe distance from a lead car.', 'Manual Speed Control Required', 'Manual Steering Required', 'Map frames', 'Max speed when engaging openpilot.\nIf you are already driving faster, your current speed is used.\nResume restores the previous max speed.', 'Max speed when engaging openpilot. If you are already driving faster, your current speed is used. Resume restores the previous max speed. Changes apply the next time you engage.', "Maximize your training data uploads to improve openpilot's driving models.", "Metered prevents large uploads on this Wi-Fi connection. Default uses the network's detected setting.", 'Model uncertain at this speed', 'Monitor the driver even when sunnypilot is not engaged.', 'More data means bigger models, which means better driving.', 'Mount the device within 4° left or right and 5° up or 9° down. openpilot calibrates continuously; resetting is rarely needed. Resetting clears learned calibration.', 'N/A', 'NO', 'Network', "Next, we'll confirm comma four can see you.", 'No', "No SSH keys found for user '{}'", 'No custom software found at this URL: ', 'No models are available for this hardware yet. Connect to the internet and refresh the model list.', 'No models available', 'No release notes available.', 'None', 'OFFLINE', 'OK', 'ONLINE', 'Offline', 'On certain supported cars, sunnypilot controls your speed.', "On this car, openpilot defaults to the stock system's built-in ACC.", 'Once initiated, openpilot will change lanes regardless if another vehicle is present.', 'Open', 'OpenStreetMap database is out of date. New maps must be downloaded if you wish to continue using OpenStreetMap data for Enhanced Speed Control and road name display.\n\n%1', 'Out of Storage', 'PAIR', 'PAY ATTENTION', 'PREVIEW', 'PRIME FEATURES:', 'Pair Device', 'Pair device', 'Pair your GitHub account', 'Pair your device to your comma account', 'Pair your device with comma connect (connect.comma.ai) and claim your comma prime offer.', 'Parking Brake Engaged', 'Pay Attention', 'Pay Attention to Engage', 'Pedal Pressed', 'Perform Lane Change', 'Please connect to Wi-Fi to complete initial pairing', 'Please connect to Wi-Fi to complete initial pairing.', 'Please connect to Wi-Fi to fetch your key.', 'Please connect to Wi-Fi to update.', 'Poor driver visibility. Ensure the device has a clear view of the driver, which can be checked in the device settings. Extreme lighting conditions or unconventional mounting positions may also trigger this alert.', 'Posenet Speed Invalid', 'Power Off', 'Press + or - on your cruise control inputs to adjust the max speed shown in the upper left corner.', 'Press + to confirm speed limit', 'Press - to confirm speed limit', 'Press Resume', 'Press Resume to Exit Brake Hold', 'Press Resume to Exit Standstill', 'Press Set to Engage', 'Prevent large data uploads when on a metered Wi-Fi connection', 'Prevent large data uploads when on a metered cellular connection', 'Prevent large uploads over the cellular connection.', 'Preview the cabin camera to check driver monitoring visibility. The vehicle must be off.', 'Preview the driver facing camera to ensure that driver monitoring has good visibility. (vehicle must be off)', 'Process Not Running', 'QR Code Error', 'REMOVE', 'RESET', 'REVIEW', 'Radar Error: Restart the Car', 'Radar Temporarily Unavailable', 'Re-enter the "sunnylink" panel to verify sponsorship status', 'React to unsafe situations like close vehicle cut-ins or road hazards.', 'Read more at docs.comma.ai/limitations.', 'Reboot', 'Reboot Device', 'Reboot and Update', 'Reboot your Device', 'Recalibrating', 'Receive alerts to steer back into the lane when your vehicle drifts over a detected lane line without a turn signal activated while driving over 31 mph (50 km/h).', 'Record and Upload Driver Camera', 'Record and Upload Microphone Audio', 'Record and store microphone audio while driving. The audio will be included in the dashcam video in comma connect.', 'Record microphone audio while driving.\nAudio is included in dashcam videos in sunnylink.', 'Regulatory', 'Relaxed', 'Release Brake to Engage', 'Remote access', 'Remote snapshots', 'Remount Detected: Recalibrating', 'Remount if your face is blocked, or driver monitoring has difficulty tracking your face.', 'Remove openpilot from this device.', 'Request timed out', 'Reset', 'Reset Calibration', 'Resetting erases all user content & data.', 'Restart', 'Restart the car to retry,\nsmall model is still available', 'Resume Driving Manually', 'Reverse', 'Reverse\nGear', 'Reverse Gear', 'Review Training Guide', 'Review the rules, features, and limitations of sunnypilot', 'Risk of Collision', 'Route', 'Run lateral maneuvers for testing steering control.', 'Run longitudinal maneuvers for testing gas and brake control.', 'SELECT', 'SN', 'SSH Keys', 'Scan the QR code to login to your GitHub account', "Scan the QR code to visit sunnyhaibin's GitHub Sponsors page", 'Scanning Wi-Fi networks...', 'Search', 'Seatbelt Unlatched', 'Security Key Not Available', 'See other cars during a lane change.', "See your car's manual for info and limits that may apply.", 'Select', 'Select a branch', 'Select a language', 'Select the software branch to download on the next update check.', 'Selfdrive Process Lagging: Reboot Your Device', 'Sensor Data Invalid', 'Serial', 'Set speed changed', 'Set the access point name required by your cellular carrier. Leave blank for automatic configuration.', 'Setup', "Share the device's internet connection through a Wi-Fi hotspot.", 'Sharing your data with comma helps improve openpilot and sunnypilot for everyone.', 'Show touch locations and the UI frame rate.', 'Sleep Detected', 'Slow down to engage', 'Smart/Adaptive Cruise Control: OFF', 'Snooze Update', 'Software', 'Speed Too High', 'Speed too low', 'Standard', 'Standard is recommended.\nAggressive follows closer, with firmer gas and braking.\nRelaxed follows at the same distance as Standard, with gentler acceleration.\nUse the steering wheel distance button on supported cars.', 'Standard is recommended. Aggressive follows closer, with firmer gas and braking. Relaxed follows at the same distance as Standard, with gentler acceleration. On supported cars, you can cycle through these personalities with your steering wheel distance button.', 'Stay engaged while the driver is distracted.', 'Steer Left', 'Steer Left to Start Lane Change Once Safe', 'Steer Right', 'Steer Right to Start Lane Change Once Safe', 'Steer ratio mismatch', 'Steering Assist Temporarily Unavailable', 'Steering Pressed', 'Steering Temporarily Unavailable', 'Steering misalignment detected', 'Stock AEB: Risk of Collision', 'Stock LKAS: Lane Departure Detected', 'Switch to Traffic-Aware Cruise Control to engage', 'System Initializing', 'System Lagging', 'System Overheated', 'System Reset', 'System Unresponsive', 'System Update', 'TAKE CONTROL', 'TAKE CONTROL IMMEDIATELY', 'TEMP', 'Take Control', 'Tap the alert to continue', 'Tap the brake pedal to continue', 'Tap the driver to continue', 'Tap the driving path to continue', 'Tap the lead car indicator', 'Tap the max speed to continue', 'Tap the steering wheel to continue', 'Tap “SET” in the image to continue', 'Target Branch', 'Terms of Service', 'Tethering Password', 'The Driving Path', 'The Lead Car Indicator', 'The lead car indicator is displayed as a triangle under the lead car.', 'The sequence of turn signal and wheel nudge will prompt openpilot to change lanes.', 'These are usually located on the steering wheel or on a control lever near the steering column.', 'This guide can be replayed at any time from the device settings.', 'This is only a maximum, not a set speed. openpilot may drive slower for curves, the road scene, red lights, and stop signs.', 'This means openpilot is designed to work with you, not without you.', 'To read more about openpilot, visit github.com/commaai/openpilot and join the community at discord.comma.ai.', 'Toggle stock LKAS on or off to engage', 'Toggles', 'Too Distracted', 'Touch Steering Wheel', 'Touch Steering Wheel: No Face Detected', 'Turn Exceeds Steering Limit', 'Turn-by-turn navigation with a route map. Set a destination from comma connect.', 'Turning Left', 'Turning Right', 'UI Debug Mode', 'UNINSTALL', 'UPDATE', 'Unavailable Until Restart', 'Uninstall', 'Unknown', 'Unknown Vehicle Variant', 'Update available. {}Tap to update. Read the release notes at blog.comma.ai.', "Update check needed. Connect to the internet to check for updates. If you don't connect, sunnypilot won't engage in %1.", 'Update failed. Ensure the software is correctly installed. Uninstall and re-install if this error persists, or reflash the device at flash.comma.ai.', 'Updates are only downloaded while the car is off.', 'Upgrade Now', 'Upload cabin camera data to help improve driver monitoring.', 'Upload data from the driver facing camera and help improve the driver monitoring algorithm.', 'Uploads ignored. Uploads are being ignored due to a potential safety policy violation. Contact comma.ai/support if you believe this was made in error.', 'Use Android Debug Bridge (ADB) over USB or the network.', 'Use Metric System', 'Use alpha openpilot longitudinal control instead of stock ACC. This may disable Automatic Emergency Braking (AEB).', 'Use the sunnypilot system for adaptive cruise control and lane keep driver assistance. Your attention is required at all times to use this feature.', 'VEHICLE', 'VIEW', 'Vehicle Sensors Calibrating', 'Vehicle Sensors Invalid', 'Vehicle Steering Time Limit', 'Version', 'WARNING: This branch is not tested', 'WARNING: alpha longitudinal control may disable Automatic Emergency Braking (AEB)', 'Waiting for route', 'Waiting to start', 'Warn when you drift across a detected lane line.\nOnly above 31 mph (50 km/h), with no turn signal.', 'Warning: This grants SSH access to all public keys in your GitHub settings. Never enter a GitHub username other than your own. A comma employee will NEVER ask you to add their GitHub username.', 'Welcome to openpilot', 'Welcome to sunnypilot', 'What is openpilot?', 'When enabled, pressing the accelerator pedal will disengage sunnypilot.', "When it's safe, gently nudge the steering wheel towards your desired lane.", 'When you are ready to engage openpilot at a comfortable speed, engage the cruise control system and press “SET” to begin.', 'When you encounter a potentially unsafe situation or need to exit a highway, disengage openpilot by pressing the brake pedal.', 'While engaged, you can override the accelerator and steering at any time.', "While openpilot is engaged, disengage at any time by pressing the brake pedal or your car's cancel button.", 'While openpilot is engaged, you can override the accelerator and steering at any time.', 'While openpilot is engaged, you may keep your hands on the wheel to override steering controls.', 'Wi-Fi', 'Wi-Fi Network Metered', 'With openpilot engaged, turn on your signal and check your surroundings.', 'Wrong password', 'Yes', 'You must accept the Terms of Service in order to use sunnypilot.', 'You must accept the Terms of Service to use sunnypilot.', 'You must accept the Terms of Service to use sunnypilot. Read the latest terms at https://sunnypilot.ai/terms before continuing.', 'You must pay attention at all times.', 'You must stay alert and be ready to retake control of the vehicle at all times.', 'Your attention is required at all times to drive with openpilot.', 'Your preference can be changed at any time in Settings. Would you like to share your data?', 'accept\nterms', 'account', 'active', 'active model', 'add profile', 'aggressive', 'allow data uploading', 'alpha longitudinal', 'always-on driver monitor', 'apn settings', 'available', 'back', 'backing up', 'backup', 'backup settings', 'become a sunnypilot sponsor', 'big model', 'big models', 'blendful (alpha)', 'branch', 'camera starting', 'cancel', 'cancel download', 'cancel verification', 'canceling...', 'caution: installing\n3rd party software', 'cellular metered', 'changing\nlanes', 'charging', 'check alerts', 'check for update', 'checking', 'checking...', 'choose software', 'claim\nprime trial', 'claim prime trial', 'clear cache', 'clearing...', 'connect', 'connect lets you review recent driving footage and bookmark events.', 'connect to\ncontinue', 'connect to\ninternet', 'connect to an\nunmetered network', 'connected', 'connecting...', 'custom model only', 'custom software URL...', 'decline &\nuninstall', 'default', 'developer', 'device', 'device ID', 'device id', 'disable\nsunnylink', 'disabled', 'disengage to enable always offroad', 'dismiss', 'do you want to share video data for training?', 'down', 'download\n& install', 'download failed', 'download update', 'downloaded', 'downloading', 'downloading...', 'driver\ncamera preview', 'driver camera data', 'driver detected', 'driver monitoring\ncheck', 'driving', 'driving personality', 'edit', 'enable\nsunnylink', 'enable ADB', 'enable SSH', 'enable alpha\nlongitudinal', 'enable roaming', 'enable sunnylink', 'enable sunnypilot', 'enable tethering', 'enabled', 'enabling alpha longitudinal', 'engaging\nsunnypilot', 'enter APN...', 'enter GitHub username...', 'enter a nickname...', 'enter password...', 'error', 'esim', 'esim error', 'factory reset', 'failed', 'failed to check for update', 'failed to update', 'favorites', 'fetching...', 'finalizing', 'finalizing update...', 'finish setup', 'firehose', 'firehose mode', 'for "{}"', 'forgetting...', 'full', 'getting ready', 'hold QR code to camera', 'how to restore to a\nfactory state later', 'iccid', 'idle', 'initial max speed', 'install now', 'install openpilot', 'installing', 'installing profile', 'joystick debug\nmode', 'kph', 'lane departure warnings', 'lateral maneuver mode', 'latest', 'leave blank for automatic configuration', 'left', 'loading', 'loading...', 'locationd Temporary Error', 'longitudinal maneuver mode', 'looking for driver', 'low', 'make sure comma\nfour can see your face', 'manage prime', 'metered', 'models', 'navigation (alpha)', 'network', 'network usage', 'never', 'next', 'nickname', 'no', 'no alerts', 'no internet', 'no sim', "no, don't upload", 'not a self-driving car', 'not an LPA code', 'not available', 'not connected', 'not in range', 'not set', 'not subscribed', 'now', 'obtaining IP...', 'off', 'on', 'openpilot Canceled', 'openpilot Unavailable', 'openpilot can detect 2 cars simultaneously. The second triangle will appear when a cut-in is detected.', "openpilot can't start", 'openpilot cannot:', 'openpilot is an advanced driver assistance system.', "openpilot is controlled using your car's cruise control inputs.", "openpilot monitors your awareness through the device's driver-facing camera.", 'openpilot starting', 'openpilot uses the road-facing camera to plan the best path to drive.', 'openpilot will disengage', 'or go to https://sunnypilot.ai/terms', 'pair', 'pair to connect', 'pair to connect\nto view', 'pair with sunnylink', 'paired', 'pairing device', 'paramsd Temporary Error', 'please connect to WiFi & try again', 'please reboot & try again', 'please wait', 'please wait...', 'please wait{}', 'power off', 'prime', 'prime adds 24/7 LTE to device and 1 year of cloud storage in connect.', 'prime also includes commacare extended device warranty.', 'prime lets you view live video and GPS location remotely in connect.', 'prime lite', 'progress', 'queued', 'read more about openpilot limitations', 'ready', 'reboot', 'reboot\ndevice', 'reboot to try again', 'record & upload cabin camera', 'record & upload mic audio', 'refresh models', 'regulatory info', 'relaxed', 'reset', 'reset &\nerase', 'reset calibration', 'reset failed', 'reset triggered by\ntapping the screen', 'resetting device', 'resetting erases\nall user content & data', 'restart', 'restore', 'restore settings', 'restoring', 'resuming...', 'review\ntraining guide', 'right', 'scan QR code', 'scan QR code or visit connect.comma.ai', 'scan to claim trial', 'scan to manage\nprime status', 'scan to open\ndevice prime settings', 'scroll for details', 'scroll to continue', 'searching for networks', 'select model', 'serial', 'settings backed up', 'sim', 'slide to', 'slide to\nuninstall', 'slide to\n{}', 'slide to backup', 'slide to delete', 'slide to exit always offroad', 'slide to force offroad', 'slide to forget', 'slide to install\ncustom software', 'slide to install\nopenpilot', 'slide to restart', 'slide to restore', 'small model', 'small models', 'software', 'sponsor', 'sponsor tier', 'ssh keys', 'standard', 'start', 'start the car', 'starting', 'starting...', 'status', 'straight', 'sunnylink', 'sunnylink dongle id not found', 'sunnylink enables secured remote access to your comma device from anywhere.', 'sunnylink uploader', 'sunnypilot ', 'sunnypilot Longitudinal Control (Alpha)', 'sunnypilot Unavailable', 'sunnypilot adaptive cruise control', 'sunnypilot can perform assisted lane changes.', 'sunnypilot is a driver assistance system.', 'sunnypilot is continuously calibrating, resetting is rarely required. Resetting calibration will restart sunnypilot if the car is powered on.', 'sunnypilot is not a self-driving car. You are fully responsible for driving the car.', 'sunnypilot learns to drive by watching humans, like you, drive.', "sunnypilot learns to drive by watching humans, like you, drive.\n\nFirehose Mode allows you to maximize your training data uploads to improve openpilot's driving models. More data means bigger models, which means better driving.", 'sunnypilot requires the device to be mounted within 4° left or right and within 5° up or 9° down.', 'sunnypilot uses the cabin camera to monitor driver attentiveness.', 'sunnypilot uses your set speed as a maximum, not a target speed to drive.', 'sunnypilot {} ({}) is ready to install. ', 'swipe down to go\nback and try again', 'swipe down to go back', 'swipe for QR code', 'switch', 'system booting', 'take control', 'target branch', 'terms &\nconditions', 'terms of\nservice', 'tethering', 'tethering password', 'thanks', 'the download size\nis approximately 1 GB', 'this may take up to\na minute', 'this may take up to\na minute...', 'to use sunnypilot', 'try again later.', 'try prime for\n30 days', 'turn exceeds limit', 'ui debug mode', 'unable to restore', 'unavailable', 'uninstall', 'uninstall sunnypilot', 'unknown', 'unmetered', 'unsupported', 'up', 'up to date', 'up to date, last checked never', 'up to date, last checked {}', 'update available', 'update failed', 'update required', 'updater failed\nto respond', 'upgrade\nto prime', 'upgrade to prime', 'uploaded segments:', 'use metric units', 'user data partition\ncould not be mounted', 'verifying', 'version', 'waiting', 'waiting for\ninternet...', 'welcome to sunnypilot', 'wi-fi', 'wrong password', 'yes', '{} ALERTS', '{} days ago', '{} hours ago', '{} minutes ago', '• It has not been tested by comma.', '• It may damage your device and/or vehicle.', '• It may not comply with safety standards.', '✓ SUBSCRIBED'])
