import threading
import logging
from PIL import Image, ImageDraw, ImageFont, ImageFilter

logger = logging.getLogger("Nextlun.CarbonGenerator")

class CarbonGenerator:
    @staticmethod
    def render_code_to_image(code: str, language: str = None) -> Image.Image:
        """
        Renders code onto a Pillow canvas at 2x resolution with a macOS-style title bar,
        line numbers, syntax highlighting using pygments, and a blurred drop shadow.
        """
        try:
            from pygments.lexers import get_lexer_by_name, guess_lexer
            from pygments.token import Token
        except ImportError as e:
            logger.error("Failed to import pygments: %s", e)
            raise RuntimeError("pygments library is required for syntax highlighting.") from e

        # Resolve Lexer
        if language:
            try:
                lexer = get_lexer_by_name(language)
            except Exception:
                lexer = guess_lexer(code)
        else:
            try:
                lexer = guess_lexer(code)
            except Exception:
                from pygments.lexers.special import TextLexer
                lexer = TextLexer()

        # Tokenize code and split into lines
        tokens = list(lexer.get_tokens(code))
        lines = []
        current_line = []
        for token_type, value in tokens:
            subparts = value.split('\n')
            for i, part in enumerate(subparts):
                if i > 0:
                    lines.append(current_line)
                    current_line = []
                if part:
                    current_line.append((token_type, part))
        if current_line or not lines:
            lines.append(current_line)

        # Scale factor for High-DPI (2x)
        scale = 2
        font_size = 14 * scale
        line_height = int(22 * scale)
        char_width = int(8.5 * scale)

        # Try to load DejaVuSansMono or Consolas from system/matplotlib
        font = None
        font_paths = [
            "/nix/store/rnz71n33myx329xw28arv59jajk35yzl-python3.11-matplotlib-3.8.0/lib/python3.11/site-packages/matplotlib/mpl-data/fonts/ttf/DejaVuSansMono.ttf",
            "consola.ttf",
            "DejaVuSansMono.ttf",
            "Courier New.ttf"
        ]
        for path in font_paths:
            try:
                font = ImageFont.truetype(path, font_size)
                break
            except Exception:
                continue
        if font is None:
            font = ImageFont.load_default()

        # Compute max dimensions
        num_lines = len(lines)
        line_num_chars = len(str(num_lines))
        line_num_width = (line_num_chars + 2) * char_width

        max_text_width = 0
        for line in lines:
            line_width = 0
            for token_type, val in line:
                try:
                    line_width += int(font.getlength(val))
                except AttributeError:
                    line_width += len(val) * char_width
            if line_width > max_text_width:
                max_text_width = line_width

        editor_width = max(max_text_width + line_num_width + int(40 * scale), int(400 * scale))
        editor_height = num_lines * line_height + int(70 * scale)

        bg_padding_x = int(60 * scale)
        bg_padding_y = int(60 * scale)

        total_width = editor_width + bg_padding_x * 2
        total_height = editor_height + bg_padding_y * 2

        # Create canvas with a beautiful gradient background (resizing a 1px wide gradient is extremely fast)
        gradient = Image.new("RGBA", (1, total_height))
        pixels = [
            (
                int(142 + (y / total_height) * 82),
                int(197 - (y / total_height) * 2),
                252,
                255
            )
            for y in range(total_height)
        ]
        gradient.putdata(pixels)
        canvas = gradient.resize((total_width, total_height), Image.Resampling.BILINEAR)
        draw = ImageDraw.Draw(canvas)

        # Create drop shadow layer
        shadow_layer = Image.new("RGBA", (total_width, total_height), (0, 0, 0, 0))
        shadow_draw = ImageDraw.Draw(shadow_layer)

        ed_x1 = bg_padding_x
        ed_y1 = bg_padding_y
        ed_x2 = total_width - bg_padding_x
        ed_y2 = total_height - bg_padding_y

        shadow_offset = int(12 * scale)
        shadow_blur = int(18 * scale)
        shadow_draw.rounded_rectangle(
            [ed_x1, ed_y1 + shadow_offset, ed_x2, ed_y2 + shadow_offset],
            radius=int(12 * scale),
            fill=(0, 0, 0, 140)
        )

        shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(shadow_blur))
        canvas = Image.alpha_composite(canvas, shadow_layer)
        draw = ImageDraw.Draw(canvas)

        # Editor window background
        editor_bg = (30, 30, 30, 255)
        draw.rounded_rectangle(
            [ed_x1, ed_y1, ed_x2, ed_y2],
            radius=int(12 * scale),
            fill=editor_bg
        )

        # Draw macOS window controls
        title_bar_height = int(36 * scale)
        btn_y = ed_y1 + title_bar_height // 2
        btn_radius = int(6 * scale)
        btn_spacing = int(16 * scale)

        red_x = ed_x1 + int(20 * scale)
        draw.ellipse([red_x - btn_radius, btn_y - btn_radius, red_x + btn_radius, btn_y + btn_radius], fill=(255, 95, 86, 255))

        yellow_x = red_x + btn_spacing
        draw.ellipse([yellow_x - btn_radius, btn_y - btn_radius, yellow_x + btn_radius, btn_y + btn_radius], fill=(255, 189, 46, 255))

        green_x = yellow_x + btn_spacing
        draw.ellipse([green_x - btn_radius, btn_y - btn_radius, green_x + btn_radius, btn_y + btn_radius], fill=(39, 201, 63, 255))

        # Highlighting Colors (Dracula Theme)
        TOKEN_COLORS = {
            Token.Comment: (108, 121, 134),
            Token.Comment.Multiline: (108, 121, 134),
            Token.Comment.Single: (108, 121, 134),
            Token.Keyword: (255, 121, 198),
            Token.Keyword.Constant: (255, 121, 198),
            Token.Keyword.Declaration: (255, 121, 198),
            Token.Keyword.Namespace: (255, 121, 198),
            Token.Keyword.Reserved: (255, 121, 198),
            Token.Keyword.Type: (139, 233, 253),
            Token.Operator: (255, 121, 198),
            Token.Punctuation: (248, 248, 242),
            Token.Name.Builtin: (139, 233, 253),
            Token.Name.Class: (80, 250, 123),
            Token.Name.Function: (80, 250, 123),
            Token.Name.Decorator: (80, 250, 123),
            Token.Name.Exception: (139, 233, 253),
            Token.Number: (189, 147, 249),
            Token.String: (241, 250, 140),
        }

        def get_color(token_type):
            t = token_type
            while t is not None:
                if t in TOKEN_COLORS:
                    return TOKEN_COLORS[t]
                t = t.parent
            return (248, 248, 242)

        code_start_y = ed_y1 + title_bar_height + int(16 * scale)

        for idx, line in enumerate(lines):
            line_y = code_start_y + idx * line_height

            # Line numbers
            num_str = f"{idx + 1:>{line_num_chars}} "
            num_x = ed_x1 + int(16 * scale)
            draw.text((num_x, line_y), num_str, font=font, fill=(98, 114, 164, 255))

            # Code
            current_x = num_x + line_num_width
            for token_type, value in line:
                color = get_color(token_type)
                draw.text((current_x, line_y), value, font=font, fill=(*color, 255))
                try:
                    current_x += int(font.getlength(value))
                except AttributeError:
                    current_x += len(value) * char_width

        return canvas.convert("RGB")

    @classmethod
    def export_clipboard_to_file(cls, filepath: str, parent=None, on_success=None, on_error=None):
        """
        Grabs code snippet from the clipboard, renders it in a daemon thread,
        and saves it to filepath. Calls on_success or on_error callbacks.
        """
        import tkinter as tk
        if not parent:
            logger.error("Tkinter parent widget is required to access clipboard.")
            return

        try:
            code_text = parent.clipboard_get()
        except tk.TclError as e:
            error_msg = f"Clipboard is empty or does not contain text: {e}"
            if on_error:
                parent.after(0, lambda: on_error(error_msg))
            return

        def async_worker():
            try:
                img = cls.render_code_to_image(code_text)
                img.save(filepath)
                if on_success:
                    parent.after(0, lambda: on_success(filepath))
            except Exception as e:
                # Store in a local variable first to avoid scoping errors inside lambdas
                error_msg = str(e)
                logger.error("Error generating Carbon image: %s", error_msg)
                if on_error:
                    parent.after(0, lambda: on_error(error_msg))

        thread = threading.Thread(target=async_worker, daemon=True)
        thread.start()
