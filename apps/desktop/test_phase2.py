import os
import sys
import time
import py_compile
import threading
import logging
from PIL import Image

# Add apps directory to path to ensure correct relative imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

# Configure basic logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("Phase2TestHarness")

def test_compilation():
    logger.info("=========================================")
    logger.info("1. Running Compilation Checks")
    logger.info("=========================================")
    
    files = [
        "apps/desktop/latex_renderer.py",
        "apps/desktop/carbon_generator.py",
        "apps/desktop/overlays.py",
        "apps/desktop/main.py"
    ]
    
    compilation_results = {}
    all_passed = True
    
    for f in files:
        path = os.path.abspath(f)
        if not os.path.exists(path):
            logger.error(f"File not found: {f} (expected path: {path})")
            compilation_results[f] = "FAILED: File not found"
            all_passed = False
            continue
            
        try:
            py_compile.compile(path, doraise=True)
            logger.info(f"OK: {f} compiled successfully.")
            compilation_results[f] = "PASSED"
        except py_compile.PyCompileError as e:
            logger.error(f"COMPILE ERROR in {f}: {e}")
            compilation_results[f] = f"FAILED: {e}"
            all_passed = False
            
    return all_passed, compilation_results

def test_imports_and_dynamic_loading():
    logger.info("\n=========================================")
    logger.info("2. Running Import Audits & Dynamic Load Verifications")
    logger.info("=========================================")
    
    # 2.1 Verify matplotlib is NOT initially loaded in sys.modules
    matplotlib_initial = "matplotlib" in sys.modules or any(k.startswith("matplotlib.") for k in sys.modules)
    logger.info(f"Matplotlib in sys.modules before import: {matplotlib_initial} (Expected: False)")
    
    # 2.2 Verify pygments is NOT initially loaded in sys.modules
    pygments_initial = "pygments" in sys.modules or any(k.startswith("pygments.") for k in sys.modules)
    logger.info(f"Pygments in sys.modules before import: {pygments_initial} (Expected: False)")
    
    # 2.3 Import latex_renderer and measure import time
    t0 = time.perf_counter()
    import apps.desktop.latex_renderer as latex_renderer
    import_time = time.perf_counter() - t0
    logger.info(f"Imported latex_renderer in {import_time:.4f} seconds (Expected: fast, non-blocking)")
    
    # 2.4 Wait for background matplotlib thread to complete
    logger.info("Waiting for background Matplotlib loading thread to complete...")
    loaded = False
    for i in range(50):  # up to 5 seconds
        if latex_renderer.LaTeXRenderer._matplotlib_loaded:
            loaded = True
            break
        if latex_renderer.LaTeXRenderer._loading_error:
            logger.error(f"Background Matplotlib load reported an error: {latex_renderer.LaTeXRenderer._loading_error}")
            break
        time.sleep(0.1)
        
    matplotlib_after = "matplotlib" in sys.modules
    logger.info(f"Matplotlib loading completed: {loaded}")
    logger.info(f"Matplotlib in sys.modules after loading: {matplotlib_after} (Expected: True)")
    
    # 2.5 Import carbon_generator
    import apps.desktop.carbon_generator as carbon_generator
    pygments_after_import = "pygments" in sys.modules or any(k.startswith("pygments.") for k in sys.modules)
    logger.info(f"Pygments in sys.modules after importing carbon_generator: {pygments_after_import} (Expected: False/Lazy)")
    
    # 2.6 Invoke code rendering in a background thread to verify pygments loads dynamically and thread-safely
    logger.info("Triggering Carbon code rendering to force dynamic pygments import...")
    dummy_code = "def hello():\n    print('Hello World!')"
    
    class RenderThread(threading.Thread):
        def __init__(self):
            super().__init__()
            self.result_image = None
            self.error = None
            
        def run(self):
            try:
                self.result_image = carbon_generator.CarbonGenerator.render_code_to_image(dummy_code, "python")
            except Exception as e:
                self.error = e
                
    thread = RenderThread()
    thread.start()
    thread.join(timeout=3.0)
    
    if thread.error:
        logger.error(f"CarbonGenerator raised error during dynamic load: {thread.error}")
        pygments_loaded_ok = False
    elif thread.result_image:
        logger.info("CarbonGenerator rendered dummy image successfully.")
        pygments_loaded_ok = True
    else:
        logger.error("CarbonGenerator thread timed out.")
        pygments_loaded_ok = False
        
    pygments_after_render = "pygments" in sys.modules
    logger.info(f"Pygments in sys.modules after render: {pygments_after_render} (Expected: True)")
    
    # Evaluate passes
    passed = (
        not matplotlib_initial and
        not pygments_initial and
        import_time < 0.5 and
        loaded and
        not pygments_after_import and
        pygments_loaded_ok and
        pygments_after_render
    )
    
    audit_logs = {
        "matplotlib_initial_absent": not matplotlib_initial,
        "pygments_initial_absent": not pygments_initial,
        "latex_renderer_import_seconds": import_time,
        "matplotlib_bg_loaded_ok": loaded,
        "pygments_lazy_after_import": not pygments_after_import,
        "pygments_bg_loaded_ok": pygments_loaded_ok
    }
    
    return passed, audit_logs

def test_overlay_stress_and_memory():
    logger.info("\n=========================================")
    logger.info("3. Stress Testing Overlay Loop & Memory Footprint (60 FPS)")
    logger.info("=========================================")
    
    import customtkinter as ctk
    import apps.desktop.overlays as overlays
    import psutil
    
    process = psutil.Process(os.getpid())
    
    # 3.1 Setup Headless CustomTkinter Environment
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
    
    # Simulate 500 frames of 60 FPS updates (~8.3 seconds of stress redraws)
    total_frames = 500
    memory_table = []
    
    logger.info(f"Simulating {total_frames} overlay redraw frames at 60 FPS...")
    
    start_rss = process.memory_info().rss / (1024 * 1024)
    start_vms = process.memory_info().vms / (1024 * 1024)
    logger.info(f"Initial Memory - RSS: {start_rss:.2f} MB, VMS: {start_vms:.2f} MB")
    
    t_start = time.perf_counter()
    
    for frame in range(1, total_frames + 1):
        # 1. Periodically queue random inputs to exercise cursor trails, keystrokes, and click ripples
        if frame % 10 == 0:
            # Simulate key downs
            controller.event_queue.put(("key", (0x41 + (frame % 26), True))) # VK_A to VK_Z
        if frame % 25 == 0:
            # Simulate clicks for ripple drawing
            controller.event_queue.put(("click", (400 + (frame % 200), 300 + (frame % 150), 0x0201))) # WM_LBUTTONDOWN
            
        # 2. Process queued events and render
        controller.process_queue_events()
        controller.render_overlay_frame()
        
        # 3. Log memory usage at milestones
        if frame == 1 or frame % 100 == 0 or frame == total_frames:
            current_rss = process.memory_info().rss / (1024 * 1024)
            current_vms = process.memory_info().vms / (1024 * 1024)
            memory_table.append({
                "Frame": frame,
                "RSS_MB": current_rss,
                "VMS_MB": current_vms
            })
            logger.info(f"Frame {frame:03d}/{total_frames} - RSS: {current_rss:.2f} MB, VMS: {current_vms:.2f} MB")
            
        # Optional: yield control briefly to simulate real time (keep it fast for unit test)
        time.sleep(0.002)
        
    t_end = time.perf_counter()
    fps = total_frames / (t_end - t_start)
    logger.info(f"Stress test completed. Simulated FPS: {fps:.2f}")
    
    # Cleanup Tkinter GUI objects
    controller.stop_overlays()
    root.destroy()
    
    # Analyze memory footprint
    final_rss = memory_table[-1]["RSS_MB"]
    final_vms = memory_table[-1]["VMS_MB"]
    logger.info(f"Final Memory Footprint - RSS: {final_rss:.2f} MB, VMS: {final_vms:.2f} MB")
    
    # Baseline checks:
    # Memory stays strictly under <250MB RSS
    rss_ok = final_rss < 250.0
    
    # Check if there is massive memory leak (e.g. RSS grows by > 40MB from start to end of overlay loop)
    growth = final_rss - start_rss
    leak_ok = growth < 40.0
    
    passed = rss_ok and leak_ok
    
    results = {
        "start_rss_mb": start_rss,
        "final_rss_mb": final_rss,
        "rss_under_limit": rss_ok,
        "growth_mb": growth,
        "leak_check_ok": leak_ok,
        "memory_table": memory_table
    }
    
    return passed, results

if __name__ == "__main__":
    logger.info("Starting Phase 2 Hyper QA Test Suite...")
    
    comp_ok, comp_results = test_compilation()
    import_ok, import_logs = test_imports_and_dynamic_loading()
    stress_ok, stress_results = test_overlay_stress_and_memory()
    
    # Construct Markdown Report
    report = []
    report.append("# Phase 2 QA & Testing Report")
    report.append(f"Timestamp: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    
    report.append("## 1. Compilation Verification")
    report.append("| File | Status |")
    report.append("| :--- | :--- |")
    for f, status in comp_results.items():
        report.append(f"| {f} | {status} |")
    report.append("")
    
    report.append("## 2. Dynamic Thread-Safe Imports Audit")
    report.append(f"- Matplotlib dynamic loading: **{'PASSED' if import_logs['matplotlib_bg_loaded_ok'] else 'FAILED'}**")
    report.append(f"  - Initial absence in sys.modules: {import_logs['matplotlib_initial_absent']}")
    report.append(f"  - Import of latex_renderer module: {import_logs['latex_renderer_import_seconds']:.4f}s (Non-blocking)")
    report.append(f"- Pygments lazy-loading: **{'PASSED' if import_logs['pygments_bg_loaded_ok'] else 'FAILED'}**")
    report.append(f"  - Absence after importing carbon_generator: {import_logs['pygments_lazy_after_import']}")
    report.append(f"  - Loaded on-demand during render: {import_logs['pygments_bg_loaded_ok']}")
    report.append("")
    
    report.append("## 3. 60 FPS Overlay Redraw Stress Test")
    report.append(f"- RSS Memory under 250MB limit: **{'PASSED' if stress_results['rss_under_limit'] else 'FAILED'}** (Final RSS: {stress_results['final_rss_mb']:.2f} MB)")
    report.append(f"- Memory Leak Check (<40MB growth): **{'PASSED' if stress_results['leak_check_ok'] else 'FAILED'}** (Growth: {stress_results['growth_mb']:.2f} MB)")
    report.append("")
    report.append("### Memory Footprint Table")
    report.append("| Frame | RSS (RAM) Footprint | Virtual Memory Size (VMS) |")
    report.append("| :--- | :--- | :--- |")
    for row in stress_results["memory_table"]:
        report.append(f"| {row['Frame']} | {row['RSS_MB']:.2f} MB | {row['VMS_MB']:.2f} MB |")
    report.append("")
    
    overall_passed = comp_ok and import_ok and stress_ok
    report.append(f"## Overall Status: **{'PASSED' if overall_passed else 'FAILED'}**")
    
    markdown_report = "\n".join(report)
    
    # Save report to a file
    report_path = os.path.abspath("apps/desktop/test_report.md")
    with open(report_path, "w") as rf:
        rf.write(markdown_report)
        
    logger.info(f"Test Report saved to {report_path}")
    logger.info(f"Overall Test Success: {overall_passed}")
    
    # Print the markdown report to console as well
    print("\n" + markdown_report)
    
    if overall_passed:
        sys.exit(0)
    else:
        sys.exit(1)
