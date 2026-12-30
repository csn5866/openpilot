import math
from enum import IntEnum
from collections.abc import Callable
from itertools import zip_longest
from typing import Union
import pyray as rl

from openpilot.system.ui.lib.application import gui_app, FontWeight, DEFAULT_TEXT_SIZE, DEFAULT_TEXT_COLOR, FONT_SCALE
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.lib.utils import GuiStyleContext
from openpilot.system.ui.lib.emoji import find_emoji, emoji_tex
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
  alignment: int = rl.GuiTextAlignment.TEXT_ALIGN_LEFT,
  alignment_vertical: int = rl.GuiTextAlignmentVertical.TEXT_ALIGN_MIDDLE,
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
    rl.GuiTextAlignment.TEXT_ALIGN_LEFT: 0,
    rl.GuiTextAlignment.TEXT_ALIGN_CENTER: (rect.width - text_size.x) / 2,
    rl.GuiTextAlignment.TEXT_ALIGN_RIGHT: rect.width - text_size.x,
  }.get(alignment, 0)

  # Calculate vertical position based on alignment
  text_y = rect.y + {
    rl.GuiTextAlignmentVertical.TEXT_ALIGN_TOP: 0,
    rl.GuiTextAlignmentVertical.TEXT_ALIGN_MIDDLE: (rect.height - text_size.y) / 2,
    rl.GuiTextAlignmentVertical.TEXT_ALIGN_BOTTOM: rect.height - text_size.y,
  }.get(alignment_vertical, 0)

  # Draw the text in the specified rectangle
  # TODO: add wrapping and proper centering for multiline text
  rl.draw_text_ex(font, display_text, rl.Vector2(text_x, text_y), font_size, 0, color)


def gui_text_box(
  rect: rl.Rectangle,
  text: str,
  font_size: int = DEFAULT_TEXT_SIZE,
  color: rl.Color = DEFAULT_TEXT_COLOR,
  alignment: int = rl.GuiTextAlignment.TEXT_ALIGN_LEFT,
  alignment_vertical: int = rl.GuiTextAlignmentVertical.TEXT_ALIGN_TOP,
  font_weight: FontWeight = FontWeight.NORMAL,
  line_scale: float = 1.0,
):
  styles = [
    (rl.GuiControl.DEFAULT, rl.GuiControlProperty.TEXT_COLOR_NORMAL, rl.color_to_int(color)),
    (rl.GuiControl.DEFAULT, rl.GuiDefaultProperty.TEXT_SIZE, round(font_size * FONT_SCALE)),
    (rl.GuiControl.DEFAULT, rl.GuiDefaultProperty.TEXT_LINE_SPACING, round(font_size * FONT_SCALE * line_scale)),
    (rl.GuiControl.DEFAULT, rl.GuiControlProperty.TEXT_ALIGNMENT, alignment),
    (rl.GuiControl.DEFAULT, rl.GuiDefaultProperty.TEXT_ALIGNMENT_VERTICAL, alignment_vertical),
    (rl.GuiControl.DEFAULT, rl.GuiDefaultProperty.TEXT_WRAP_MODE, rl.GuiTextWrapMode.TEXT_WRAP_WORD)
  ]
  if font_weight != FontWeight.NORMAL:
    rl.gui_set_font(gui_app.font(font_weight))

  with GuiStyleContext(styles):
    rl.gui_label(rect, text)

  if font_weight != FontWeight.NORMAL:
    rl.gui_set_font(gui_app.font(FontWeight.NORMAL))


# Non-interactive text area. Can render emojis and an optional specified icon.
class Label(Widget):
  def __init__(self,
               text: str | Callable[[], str],
               font_size: int = DEFAULT_TEXT_SIZE,
               font_weight: FontWeight = FontWeight.NORMAL,
               text_alignment: int = rl.GuiTextAlignment.TEXT_ALIGN_CENTER,
               text_alignment_vertical: int = rl.GuiTextAlignmentVertical.TEXT_ALIGN_MIDDLE,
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
    text = _tw_display(text)
    self._emojis = []
    self._text_size = []
    text = _resolve_value(text)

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
      self._emojis.append(find_emoji(t))
      self._text_size.append(measure_text_cached(self._font, t, self._font_size))

  def _render(self, _):
    # Text can be a callable
    # TODO: cache until text changed
    self._update_text(self._text)

    text_size = self._text_size[0] if self._text_size else rl.Vector2(0.0, 0.0)
    if self._text_alignment_vertical == rl.GuiTextAlignmentVertical.TEXT_ALIGN_MIDDLE:
      total_text_height = sum(ts.y for ts in self._text_size) or self._font_size * FONT_SCALE
      text_pos = rl.Vector2(self._rect.x, (self._rect.y + (self._rect.height - total_text_height) // 2))
    else:
      text_pos = rl.Vector2(self._rect.x, self._rect.y)

    if self._icon:
      icon_y = self._rect.y + (self._rect.height - self._icon.height) / 2
      if len(self._text_wrapped) > 0:
        if self._text_alignment == rl.GuiTextAlignment.TEXT_ALIGN_LEFT:
          icon_x = self._rect.x + self._text_padding
          text_pos.x = self._icon.width + ICON_PADDING
        elif self._text_alignment == rl.GuiTextAlignment.TEXT_ALIGN_CENTER:
          total_width = self._icon.width + ICON_PADDING + text_size.x
          icon_x = self._rect.x + (self._rect.width - total_width) / 2
          text_pos.x = self._icon.width + ICON_PADDING
        else:
          icon_x = (self._rect.x + self._rect.width - text_size.x - self._text_padding) - ICON_PADDING - self._icon.width
      else:
        icon_x = self._rect.x + (self._rect.width - self._icon.width) / 2
      rl.draw_texture_v(self._icon, rl.Vector2(icon_x, icon_y), rl.WHITE)

    for text, text_size, emojis in zip_longest(self._text_wrapped, self._text_size, self._emojis, fillvalue=[]):
      line_pos = rl.Vector2(text_pos.x, text_pos.y)
      if self._text_alignment == rl.GuiTextAlignment.TEXT_ALIGN_LEFT:
        line_pos.x += self._text_padding
      elif self._text_alignment == rl.GuiTextAlignment.TEXT_ALIGN_CENTER:
        line_pos.x += (self._rect.width - text_size.x) // 2
      elif self._text_alignment == rl.GuiTextAlignment.TEXT_ALIGN_RIGHT:
        line_pos.x += self._rect.width - text_size.x - self._text_padding

      prev_index = 0
      for start, end, emoji in emojis:
        text_before = text[prev_index:start]
        width_before = measure_text_cached(self._font, text_before, self._font_size)
        rl.draw_text_ex(self._font, text_before, line_pos, self._font_size, 0, self._text_color)
        line_pos.x += width_before.x

        tex = emoji_tex(emoji)
        rl.draw_texture_ex(tex, line_pos, 0.0, self._font_size / tex.height * FONT_SCALE, self._text_color)
        line_pos.x += self._font_size * FONT_SCALE
        prev_index = end
      rl.draw_text_ex(self._font, text[prev_index:], line_pos, self._font_size, 0, self._text_color)
      text_pos.y += (text_size.y or self._font_size * FONT_SCALE) * self._line_scale


class UnifiedLabel(Widget):
  """
  Unified label widget that combines functionality from gui_label, gui_text_box, and Label.

  Supports:
  - Emoji rendering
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
               alignment: int = rl.GuiTextAlignment.TEXT_ALIGN_LEFT,
               alignment_vertical: int = rl.GuiTextAlignmentVertical.TEXT_ALIGN_TOP,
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

    # Cached data
    self._cached_text: str | None = None
    self._cached_wrapped_lines: list[str] = []
    self._cached_line_sizes: list[rl.Vector2] = []
    self._cached_line_emojis: list[list[tuple[int, int, str]]] = []
    self._cached_total_height: float | None = None
    self._cached_width: int = -1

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

  def set_letter_spacing(self, letter_spacing: float):
    """Update letter spacing (as percentage, e.g., 0.1 = 10%)."""
    if self._letter_spacing != letter_spacing:
      self._letter_spacing = letter_spacing
      self._spacing_pixels = self._font_size * letter_spacing
      self._cached_text = None  # Invalidate cache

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

  def _update_text_cache(self, available_width: int):
    """Update cached text processing data."""
    text = _tw_display(self.text)

    # Check if cache is still valid
    if (self._cached_text == text and
        self._cached_width == available_width and
        self._cached_wrapped_lines):
      return

    self._cached_text = text
    self._cached_width = available_width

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

    # Process each line: measure and find emojis
    self._cached_line_sizes = []
    self._cached_line_emojis = []

    for line in self._cached_wrapped_lines:
      emojis = find_emoji(line)
      self._cached_line_emojis.append(emojis)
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

  def _elide_line(self, line: str, max_width: int, force: bool = False) -> str:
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

  def get_content_height(self, max_width: int) -> float:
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
    visible_emojis: list[list[tuple[int, int, str]]] = []

    current_height = 0.0
    broke_early = False
    for line, size, emojis in zip(
      self._cached_wrapped_lines,
      self._cached_line_sizes,
      self._cached_line_emojis,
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
      visible_emojis.append(emojis)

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

    # Calculate total visible text block height
    # First line is not changed by line_height scaling
    total_visible_height = 0.0
    for idx, size in enumerate(visible_sizes):
      if idx == 0:
        total_visible_height += size.y
      else:
        total_visible_height += size.y * self._line_height

    # Calculate vertical alignment offset
    if self._alignment_vertical == rl.GuiTextAlignmentVertical.TEXT_ALIGN_TOP:
      start_y = self._rect.y
    elif self._alignment_vertical == rl.GuiTextAlignmentVertical.TEXT_ALIGN_BOTTOM:
      start_y = self._rect.y + self._rect.height - total_visible_height
    else:  # TEXT_ALIGN_MIDDLE
      start_y = self._rect.y + (self._rect.height - total_visible_height) / 2

    # Only scissor when we know there is a single scrolling line
    # Pad a little since descenders like g or j may overflow below rect from font_scale
    if self._needs_scroll:
      rl.begin_scissor_mode(int(self._rect.x), int(self._rect.y - self._font_size / 2), int(self._rect.width), int(self._rect.height + self._font_size))

    # Render each line
    current_y = start_y
    for idx, (line, size, emojis) in enumerate(zip(visible_lines, visible_sizes, visible_emojis, strict=True)):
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

      self._render_line(line, size, emojis, current_y)

      # Draw 2nd instance for scrolling
      if self._needs_scroll and self._scroll_state != ScrollState.STARTING:
        text2_scroll_offset = size.x + self._rect.width / 3
        self._render_line(line, size, emojis, current_y, text2_scroll_offset)

      # Move to next line (if not last line)
      if idx < len(visible_lines) - 1:
        # Use current line's height * line_height for spacing to next line
        current_y += size.y * self._line_height

    if self._needs_scroll:
      # draw black fade on left and right
      fade_width = 20
      rl.draw_rectangle_gradient_h(int(self._rect.x + self._rect.width - fade_width), int(self._rect.y), fade_width, int(self._rect.height), rl.BLANK, rl.BLACK)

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

  def _render_line(self, line, size, emojis, current_y, x_offset=0.0):
    # Calculate horizontal position
    if self._alignment == rl.GuiTextAlignment.TEXT_ALIGN_LEFT:
      line_x = self._rect.x + self._text_padding
    elif self._alignment == rl.GuiTextAlignment.TEXT_ALIGN_CENTER:
      line_x = self._rect.x + (self._rect.width - size.x) / 2
    elif self._alignment == rl.GuiTextAlignment.TEXT_ALIGN_RIGHT:
      line_x = self._rect.x + self._rect.width - size.x - self._text_padding
    else:
      line_x = self._rect.x + self._text_padding
    line_x += self._scroll_offset + x_offset

    if self._shimmer:
      self._render_line_shimmer(line, line_x, current_y)
    else:
      # Render line with emojis
      self._render_line_normal(line, emojis, line_x, current_y)

  def _render_line_normal(self, line, emojis, line_x, current_y):
    line_pos = rl.Vector2(line_x, current_y)
    prev_index = 0

    for start, end, emoji in emojis:
      # Draw text before emoji
      text_before = line[prev_index:start]
      if text_before:
        rl.draw_text_ex(self._font, text_before, line_pos, self._font_size, self._spacing_pixels, self._text_color)
        width_before = measure_text_cached(self._font, text_before, self._font_size, self._spacing_pixels)
        line_pos.x += width_before.x

      # Draw emoji
      tex = emoji_tex(emoji)
      emoji_scale = self._font_size / tex.height * FONT_SCALE
      rl.draw_texture_ex(tex, line_pos, 0.0, emoji_scale, self._text_color)
      # Emoji width is font_size * FONT_SCALE (as per measure_text_cached)
      line_pos.x += self._font_size * FONT_SCALE
      prev_index = end

    # Draw remaining text after last emoji
    text_after = line[prev_index:]
    if text_after:
      rl.draw_text_ex(self._font, text_after, line_pos, self._font_size, self._spacing_pixels, self._text_color)

  def _render_line_shimmer(self, line, line_x, current_y):
    # Shimmer range based on widest line so sweep is even across all lines
    max_width = self.text_width
    if self._alignment == rl.GuiTextAlignment.TEXT_ALIGN_RIGHT:
      shimmer_left = self._rect.x + self._rect.width - self._text_padding - max_width
    elif self._alignment == rl.GuiTextAlignment.TEXT_ALIGN_CENTER:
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


# Translate displayed labels only. Keep selection values and callback arguments unchanged.
from openpilot.system.ui.lib.multilang import multilang as _tw_lang
_TW_LABELS = {'dashy': '整合控制台', 'scan to access': '掃碼存取', 'or open browser': '或開啟瀏覽器', 'dragonpilot': 'DragonPilot', 'no alerts': '沒有警示', 'next': '下一步', 'back': '返回', 'allow data uploading': '允許上傳資料', "no, don't upload": '不，不要上傳', 'accept\nterms': '接受條款', 'decline &\nuninstall': '拒絕並\n解除安裝', 'terms and\nconditions': '使用條款', 'scroll to continue': '捲動以繼續', 'You must accept the Terms & Conditions to use openpilot.': '必須接受使用條款才能使用 openpilot。', 'camera starting': '鏡頭啟動中', 'driver monitoring\ncheck': '駕駛監控\n檢查', "Next, we'll check if comma four can detect the driver properly.": '接下來將確認 comma 4 能否正確偵測駕駛。', 'openpilot uses the cabin camera to check if the driver is distracted.': 'openpilot 會使用車內鏡頭檢查駕駛是否分心。', 'If it does not have a clear view of the driver, unplug and remount before continuing.': '若鏡頭看不清楚駕駛，請拔除電源並重新安裝後再繼續。', 'looking for driver': '正在尋找駕駛', 'make sure comma\nfour can see your face': '請確保 comma 4\n能看清楚您的臉', 'Remount if your face is blocked, or driver monitoring has difficulty tracking your face.': '若臉部受到遮擋或駕駛監控難以追蹤臉部，請重新安裝裝置。', 'driver camera data': '駕駛鏡頭資料', 'do you want to share video data for training?': '要分享影片資料供訓練使用嗎？', 'Sharing your data with comma helps improve openpilot for everyone.': '與 comma 分享資料有助於為所有人改善 openpilot。', 'what is openpilot?': '什麼是 openpilot？', '1. openpilot is a driver assistance system.': '1. openpilot 是駕駛輔助系統。', '2. You must pay attention at all times.': '2. 您必須隨時專心駕駛。', '3. You must be ready to take over at any time.': '3. 您必須隨時準備接手。', '4. You are fully responsible for driving the car.': '4. 您須對駕車負完全責任。', 'swipe for QR code': '滑動以顯示行動條碼', 'or go to https://comma.ai/terms': '或前往 https://comma.ai/terms', 'enable alpha\nlongitudinal': '啟用測試版\n縱向控制', 'SSH keys': 'SSH 金鑰', 'Not set': '尚未設定', 'joystick debug mode': '搖桿除錯模式', 'longitudinal maneuver mode': '縱向操控測試模式', 'lateral maneuver mode': '橫向操控測試模式', 'alpha longitudinal': '測試版縱向控制', 'ui debug mode': '介面除錯模式', 'enter GitHub username...': '輸入 GitHub 使用者名稱…', 'enabling alpha longitudinal': '啟用測試版縱向控制', 'WARNING: alpha longitudinal control may disable Automatic Emergency Braking (AEB)': '警告：測試版縱向控制可能會停用自動緊急煞車（AEB）。', "On this car, openpilot defaults to the stock system's built-in ACC.": '此車預設由原廠自適應巡航控制（ACC）負責加減速。', 'Enabling this will switch to openpilot longitudinal control.': '啟用後將改用 openpilot 縱向控制。', 'Using Experimental mode is recommended with openpilot longitudinal control alpha.': '使用 openpilot 測試版縱向控制時，建議搭配實驗模式。', 'Changing this setting will restart openpilot if the car is powered on.': '若車輛通電，變更此設定將重新啟動 openpilot。', 'Loading...': '載入中…', 'Please connect to Wi-Fi to fetch your key.': '請連上 Wi-Fi 以取得 SSH 金鑰。', 'device ID': '裝置識別碼', 'serial': '序號', 'pair': '配對', 'update openpilot': '更新 openpilot', 'reset calibration': '重設校正', 'reset': '重設', 'uninstall openpilot': '解除安裝 openpilot', 'uninstall': '解除安裝', 'reboot': '重新啟動', 'power off': '關機', 'regulatory info': '法規資訊', 'driver\ncamera preview': '駕駛鏡頭預覽', 'review\ntraining guide': '複習教學指南', 'terms &\nconditions': '使用條款', 'paired': '已配對', 'subscribed': '已訂閱', 'upgrade to prime': '升級 Prime', 'Please connect to Wi-Fi to complete initial pairing.': '請連接 Wi-Fi 以完成首次配對。', 'Please connect to Wi-Fi to update.': '請連接 Wi-Fi 以更新。', 'update now': '立即更新', 'Device must be registered with the comma.ai backend to pair.': '裝置必須先向 comma.ai 伺服器註冊才能配對。', 'updater failed\nto respond': '更新程式無回應', 'failed to update': '更新失敗', 'download update': '下載更新', 'up to date': '已是最新版本', 'slide to\n': '滑動以', 'Disengage to ': '請先解除駕駛輔助以', 'checking...': '檢查中…', 'Firehose Mode': '大量上傳模式', 'openpilot learns to drive by watching humans, like you, drive.\n\n': 'openpilot 透過觀察人類駕駛來學習。\n\n', 'Firehose Mode allows you to maximize your training data uploads to improve ': '大量上傳模式可增加訓練資料的上傳量，協助改善', "openpilot's driving models. More data means bigger models, which means better Experimental Mode.": 'openpilot 的駕駛模型。資料越多，模型就能越大，實驗模式也能更完善。', 'For maximum effectiveness, bring your device inside and connect to a good USB-C adapter and Wi-Fi weekly.\n\n': '為獲得最佳效果，建議每週將裝置帶回室內，接上合適的 USB-C 電源及 Wi-Fi。\n\n', "Firehose Mode can also work while you're driving if connected to a hotspot or unlimited SIM card.": '行駛時若已連上熱點或使用不限流量的 SIM 卡，也能使用大量上傳模式。', 'Frequently Asked Questions': '常見問題', 'Does it matter how or where I drive?': '行駛方式或地點有影響嗎？', 'Nope, just drive as you normally would.': '沒有，照平常的方式駕駛即可。', 'Do all of my segments get pulled in Firehose Mode?': '大量上傳模式會擷取所有行駛片段嗎？', 'No, we selectively pull a subset of your segments.': '不會，我們只會選取部分片段。', "What's a good USB-C adapter?": '適合使用哪種 USB-C 充電器？', 'Any fast phone or laptop charger should be fine.': '支援快速充電的手機或筆電充電器都可以。', 'Does it matter which software I run?': '使用的軟體版本有影響嗎？', 'Yes, only upstream openpilot (and particular forks) are able to be used for training.': '有，只有原版 openpilot 和特定衍生版本的資料可供訓練。', 'ACTIVE': '使用中', 'INACTIVE: connect to an unmetered network': '未啟用：請連接不限流量網路', '{} segment of your driving is in the training dataset so far.': '目前訓練資料集已收錄您的 {} 段行駛資料。', '{} segments of your driving is in the training dataset so far.': '目前訓練資料集已收錄您的 {} 段行駛資料。', "openpilot learns to drive by watching humans, like you, drive.\n\nFirehose Mode allows you to maximize your training data uploads to improve openpilot's driving models. More data means bigger models, which means better Experimental Mode.": 'openpilot 透過觀察人類（也就是您）的駕駛方式來學習。\n\nFirehose 模式可讓您最大化上傳訓練資料，以改進 openpilot 的駕駛模型。更多資料代表更大的模型，也就代表更好的實驗模式。', "For maximum effectiveness, bring your device inside and connect to a good USB-C adapter and Wi-Fi weekly.\n\nFirehose Mode can also work while you're driving if connected to a hotspot or unlimited SIM card.": '為獲得最佳效果，建議每週將裝置帶回室內，接上合適的 USB-C 電源及 Wi-Fi。\n\n行駛時若已連上熱點或使用不限流量的 SIM 卡，也能使用大量上傳模式。', 'wi-fi': 'Wi-Fi', 'not connected': '未連線', 'starting': '啟動中', 'connecting...': '連線中…', 'enable tethering': '啟用網路共享', 'tethering password': '熱點密碼', 'network usage': '網路用量', 'default': '預設', 'metered': '按流量計量', 'unmetered': '不限流量', 'enable roaming': '啟用漫遊', 'apn settings': '存取點設定', 'edit': '編輯', 'cellular metered': '行動數據計量', 'enter APN...': '輸入 APN…', 'enter password...': '請輸入密碼…', 'slide to forget': '滑動以移除網路', 'searching for networks': '搜尋網路中', 'wrong password': '密碼錯誤', 'connect': '連線', 'forgetting...': '移除中…', 'starting...': '啟動中…', 'tethering': '熱點分享中', 'connected': '已連線', 'not in range': '不在範圍內', 'unsupported': '不支援', 'toggles': '功能開關', 'network': '網路', 'device': '裝置', 'developer': '開發人員', 'firehose': '大量上傳', 'driving personality': '駕駛風格', 'aggressive': '積極', 'standard': '標準', 'relaxed': '舒適', 'experimental mode': '實驗模式', 'use metric units': '使用公制單位', 'lane departure warnings': '車道偏離警示', 'always-on driver monitor': '持續監控駕駛', 'record & upload driver camera': '錄製並上傳駕駛影像', 'record & upload mic audio': '錄製並上傳麥克風音訊', 'enable openpilot': '啟用 openpilot', 'calibrating: ': '校正中：', 'calibrating:\n': '校正中：', 'start the car to\nuse openpilot': '請啟動車輛以使用 openpilot', 'system booting': '系統啟動中', "openpilot can't start\ncheck alerts": 'openpilot 無法啟動\n請查看警示', 'Pay Attention': '請專心駕駛', 'Touch Wheel': '請握住方向盤', 'MAX': '最大', 'km/h': '公里/時', 'mph': '英里／小時', 'pair with comma connect': '與 comma connect 配對', 'QR Code Error': '行動條碼錯誤', 'pairing device': '正在配對裝置', 'openpilot Unavailable': 'openpilot 無法使用', 'Waiting to start': '等待開始', 'TAKE CONTROL IMMEDIATELY': '請立刻接手控制', 'System Unresponsive': '系統無回應', 'Reboot Device': '重新啟動裝置', 'EXPERIMENTAL MODE ON': '實驗模式已開啟', 'CHILL MODE ON': '安穩模式已開啟', 'Close': '關閉', 'Snooze Update': '延後更新', 'Acknowledge Excessive Actuation': '確認過度作動', 'Reboot and Update': '重新啟動並更新', 'No release notes available.': '無可用發行說明。', 'Pair your device to your comma account': '將裝置配對至您的 comma 帳號', 'Go to https://connect.comma.ai on your phone': '在手機上前往 https://connect.comma.ai', 'Click "add new device" and scan the QR code on the right': '點選「新增裝置」，掃描右側 QR 碼', 'Bookmark connect.comma.ai to your home screen to use it like an app': '將 connect.comma.ai 加到主畫面，像 App 一樣使用', 'Upgrade Now': '立即升級', 'PRIME FEATURES:': 'PRIME 功能：', 'Remote access': '遠端存取', '24/7 LTE connectivity': '全年無休 LTE 連線', '1 year of drive storage': '1 年行駛資料儲存', 'Remote snapshots': '遠端擷圖', '✓ SUBSCRIBED': '✓ 已訂閱', 'Become a comma prime member at connect.comma.ai': '前往 connect.comma.ai 成為 comma prime 會員', 'Pair your device with comma connect (connect.comma.ai) and claim your comma prime offer.': '將裝置與 comma connect（connect.comma.ai）配對，領取您的 comma prime 優惠。', "Maximize your training data uploads to improve openpilot's driving models.": '最大化上傳訓練資料，以改進 openpilot 的駕駛模型。', 'Finish Setup': '完成設定', 'Pair device': '配對裝置', 'Open': '開放', '🔥 Firehose Mode 🔥': '🔥 Firehose 模式 🔥', 'Please connect to Wi-Fi to complete initial pairing': '請連線至 Wi‑Fi 以完成初始化配對', 'LOADING': '載入中', 'ADD': '新增', 'REMOVE': '移除', 'Request timed out': '要求逾時', 'Enter your GitHub username': '輸入您的 GitHub 使用者名稱', "No SSH keys found for user '{}'": "找不到使用者 '{}' 的 SSH 金鑰", 'start': '開始', 'downloading...': '下載中…', 'connect to\ninternet': '連接網際網路', 'swipe down to go back': '向下滑動以返回', 'connect to\ncontinue': '連線以繼續', 'install openpilot': '安裝 openpilot', 'choose software': '選擇軟體', 'waiting for\ninternet...': '等待網路連線…', 'custom software URL...': '自訂軟體網址…', 'caution: installing\n3rd party software': '注意：正在安裝第三方軟體', '• It has not been tested by comma.': '• 未經 comma 測試。', '• It may not comply with safety standards.': '• 可能不符合安全標準。', '• It may damage your device and/or vehicle.': '• 可能損壞裝置或車輛。', 'how to restore to a\nfactory state later': '日後如何還原原廠設定', 'reboot\ndevice': '重新啟動裝置', 'download failed': '下載失敗', 'restart': '重新啟動', 'OK': '確定', 'Cancel': '取消', 'Error': '錯誤', 'Advanced': '進階', 'Back': '返回', 'Enter APN': '輸入 APN', 'leave blank for automatic configuration': '留空以自動設定', 'Enter SSID': '輸入 SSID', 'Enter new tethering password': '輸入新的網路共享密碼', 'Enable Tethering': '啟用網路共享', 'EDIT': '編輯', 'Tethering Password': '熱點密碼', 'Enable Roaming': '啟用漫遊', 'Cellular Metered': '行動數據計量', 'APN Setting': 'APN 設定', 'Wi-Fi Network Metered': 'Wi‑Fi 計量網路', 'Enter password': '輸入密碼', 'Scanning Wi-Fi networks...': '正在掃描 Wi‑Fi 網路…', 'CONNECTING...': '連線中…', 'Forget': '忘記此網路', 'Prevent large data uploads when on a metered cellular connection': '在計量制行動網路時避免大量上傳', 'Prevent large data uploads when on a metered Wi-Fi connection': '在計量制 Wi‑Fi 連線時避免大量上傳', 'IP Address': 'IP 位址', 'Hidden Network': '隱藏網路', 'CONNECT': '連線', 'Wrong password': '密碼錯誤', 'FORGETTING...': '移除中…', 'for "{}"': '適用於「{}」', 'Forget Wi-Fi Network "{}"?': '要忘記 Wi‑Fi 網路「{}」嗎？', 'Select': '選取'}
def _tw_display(value):
  if isinstance(value, str) and _tw_lang.language == "zh-CHT":
    return _TW_LABELS.get(value, value)
  return value
