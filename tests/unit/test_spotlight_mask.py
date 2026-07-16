import pytest
from unittest.mock import MagicMock
import numpy as np
from PIL import Image
from apps.desktop.overlays import SpotlightRenderer

def test_spotlight_renderer_init():
    """Verify that SpotlightRenderer precomputes correct radial gradient mask dimensions and values."""
    controller = MagicMock()
    renderer = SpotlightRenderer(controller)
    
    assert renderer.mask_size == 500
    assert renderer.inner_radius == 220
    assert renderer.outer_radius == 250
    assert isinstance(renderer.spotlight_mask_img, Image.Image)
    assert renderer.spotlight_mask_img.size == (500, 500)
    assert renderer.spotlight_mask_img.mode == "L"
    
    # Verify values at specific points
    mask_arr = np.array(renderer.spotlight_mask_img)
    
    # Center (250, 250) must be 0 (transparent)
    assert mask_arr[250, 250] == 0
    
    # Pixels inside 220px radius must be 0
    assert mask_arr[250, 250 + 200] == 0
    assert mask_arr[250, 250 - 200] == 0
    
    # Pixels outside 250px radius must be 102
    assert mask_arr[0, 0] == 102
    assert mask_arr[250, 0] == 102
    
    # Transition gradient check (220 to 250)
    v_235 = mask_arr[250, 250 + 235]
    assert 0 < v_235 < 102

def test_spotlight_renderer_render():
    """Verify that rendering pastes the precomputed spotlight cutout mask onto the screen mask at cursor coordinates."""
    controller = MagicMock()
    renderer = SpotlightRenderer(controller)
    
    screen_mask = Image.new("L", (1920, 1080), 102)
    # Cursor at (960, 540), screen offset is (100, 200)
    # lx = 960 - 100 = 860
    # ly = 540 - 200 = 340
    # paste_x = lx - 250 = 610
    # paste_y = ly - 250 = 90
    renderer.render(screen_mask, screen_mask, cx=960, cy=540, screen_x=100, screen_y=200)
    
    # Check that center of spotlight is transparent (0) on the screen mask
    # lx = 860, ly = 340
    assert screen_mask.getpixel((860, 340)) == 0
    
    # Check that outside the spotlight mask is still 102
    assert screen_mask.getpixel((10, 10)) == 102
