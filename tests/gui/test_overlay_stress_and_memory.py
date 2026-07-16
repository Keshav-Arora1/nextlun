import os
import time
import pytest
from PIL import Image
import psutil

def test_overlay_stress_and_memory():
    """Simulate 500 frames of 60 FPS updates and assert memory footprint."""
    import customtkinter as ctk
    import apps.desktop.overlays as overlays
    
    process = psutil.Process(os.getpid())
    
    # 1. Setup Headless CustomTkinter Environment
    root = ctk.CTk()
    root.withdraw()
    
    # Instantiate Overlay Controller
    controller = overlays.OverlayController(root)
    
    # Activate all overlay features simultaneously to maximize CPU/memory load
    controller.is_spotlight_active = True
    controller.is_keystroke_active = True
    controller.is_trail_active = True
    controller.matrix_grid.active = True
    controller.jupyter_isolator.active = True
    
    # Seed mock values for Jupyter Isolator so the full CV rendering and composite path executes
    controller.jupyter_isolator.active_cell_rect = (100, 100, 600, 400)
    controller.jupyter_isolator.blurred_screen_img = Image.new("RGBA", (1920, 1080), (30, 30, 30, 255))
    
    total_frames = 500
    start_rss = process.memory_info().rss / (1024 * 1024)
    
    t_start = time.perf_counter()
    
    for frame in range(1, total_frames + 1):
        if frame % 10 == 0:
            # Simulate key downs (VK_A to VK_Z)
            controller.event_queue.put(("key", (0x41 + (frame % 26), True)))
        if frame % 25 == 0:
            # Simulate clicks (WM_LBUTTONDOWN)
            controller.event_queue.put(("click", (400 + (frame % 200), 300 + (frame % 150), 0x0201)))
            
        controller.process_queue_events()
        controller.render_overlay_frame()
        time.sleep(0.002)
        
    t_end = time.perf_counter()
    fps = total_frames / (t_end - t_start)
    
    # Cleanup
    controller.stop_overlays()
    root.destroy()
    
    final_rss = process.memory_info().rss / (1024 * 1024)
    growth = final_rss - start_rss
    
    assert final_rss < 250.0, f"Overlay memory footprint is too high: {final_rss:.2f} MB (limit 250 MB)"
    assert growth < 40.0, f"Overlay loop leaked too much memory: {growth:.2f} MB growth (limit 40 MB)"
