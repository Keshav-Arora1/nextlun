import pytest
from unittest.mock import MagicMock
from PIL import Image
from apps.desktop.overlays import MatrixGridOverlay

def test_matrix_grid_render():
    """Verify that MatrixGridOverlay rendering paints grid lines and labels on the image."""
    controller = MagicMock()
    grid = MatrixGridOverlay(controller)
    grid.grid_size = 3
    
    # 1. Image shouldn't change when active = False
    img = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
    grid.active = False
    grid.render(img)
    assert img.getpixel((0, 0)) == (0, 0, 0, 0)
    
    # 2. Image should be painted on when active = True
    grid.active = True
    grid.render(img)
    # Check that it's no longer entirely transparent
    pixels = list(img.getdata())
    colored_pixels = [p for p in pixels if p[3] > 0]
    assert len(colored_pixels) > 0, "Grid lines and labels should be rendered when active is True"

@pytest.mark.parametrize("px, py, expected_row_col", [
    (50, 50, (0, 0)),
    (150, 50, (0, 1)),
    (250, 50, (0, 2)),
    (50, 150, (1, 0)),
    (150, 150, (1, 1)),
    (250, 150, (1, 2)),
    (50, 250, (2, 0)),
    (150, 250, (2, 1)),
    (250, 250, (2, 2)),
    (-10, 50, None),     # Out of bounds left
    (310, 50, None),     # Out of bounds right
    (50, -10, None),     # Out of bounds top
    (50, 310, None),     # Out of bounds bottom
])
def test_matrix_grid_coordinate_translation_3x3(px, py, expected_row_col):
    """Verify coordinate to row/col translation for a 3x3 grid with no offset and 1.0 DPI scale."""
    controller = MagicMock()
    overlay_window = MagicMock()
    overlay_window.screen_x = 0
    overlay_window.screen_y = 0
    overlay_window.screen_width = 300
    overlay_window.screen_height = 300
    overlay_window.dpi_scale = 1.0
    controller.overlay_window = overlay_window
    
    grid = MatrixGridOverlay(controller)
    grid.grid_size = 3
    
    res = grid.get_cell_from_coords(px, py)
    assert res == expected_row_col

def test_matrix_grid_dpi_and_offset_scaling():
    """Verify translation calculation with virtual screen offsets and high-DPI scaling."""
    controller = MagicMock()
    overlay_window = MagicMock()
    overlay_window.screen_x = 100       # Offset screen by 100px X
    overlay_window.screen_y = 200       # Offset screen by 200px Y
    overlay_window.screen_width = 300   # 300 logical width
    overlay_window.screen_height = 300  # 300 logical height
    overlay_window.dpi_scale = 2.0      # 2.0 DPI scale -> physical size 600x600
    controller.overlay_window = overlay_window
    
    grid = MatrixGridOverlay(controller)
    grid.grid_size = 3
    
    # lx = px - screen_x = 200 - 100 = 100
    # ly = py - screen_y = 400 - 200 = 200
    # lx relative to physical width (600): 100/600 -> col 0
    # ly relative to physical height (600): 200/600 -> row 1
    # Expected cell: (1, 0)
    assert grid.get_cell_from_coords(200, 400) == (1, 0)
    
    # lx = 400 - 100 = 300 -> 300/600 -> col 1
    # ly = 600 - 200 = 400 -> 400/600 -> row 2
    # Expected cell: (2, 1)
    assert grid.get_cell_from_coords(400, 600) == (2, 1)
