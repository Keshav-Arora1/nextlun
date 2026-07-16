import sys
import time
import threading
import pytest

def test_matplotlib_lazy_load():
    """Verify that matplotlib is loaded dynamically on a background thread and doesn't block imports."""
    # Reset sys.modules to ensure previous test imports don't trigger false positives
    for k in list(sys.modules.keys()):
        if k.startswith("matplotlib") or k == "apps.desktop.latex_renderer":
            del sys.modules[k]
            
    # 1. Verify matplotlib is not pre-loaded in sys.modules
    assert not any(k.startswith("matplotlib") for k in sys.modules), (
        "Matplotlib was pre-loaded, lazy load check is invalid"
    )
    
    # 2. Import latex_renderer and verify import is fast (under 500ms)
    t0 = time.perf_counter()
    import apps.desktop.latex_renderer as latex_renderer
    import_time = time.perf_counter() - t0
    assert import_time < 0.5, f"Import of latex_renderer took too long: {import_time:.4f}s"
    
    # 3. Wait for the background matplotlib thread to load it
    loaded = False
    for _ in range(50):  # Wait up to 5 seconds
        if latex_renderer.LaTeXRenderer._matplotlib_loaded:
            loaded = True
            break
        if latex_renderer.LaTeXRenderer._loading_error:
            pytest.fail(f"Background Matplotlib load reported an error: {latex_renderer.LaTeXRenderer._loading_error}")
        time.sleep(0.1)
        
    assert loaded, "Background matplotlib thread failed to load within 5 seconds"
    assert "matplotlib" in sys.modules, "Matplotlib was not found in sys.modules after loading"


def test_pygments_lazy_load():
    """Verify that pygments is loaded lazyly only when code rendering is triggered."""
    # Reset sys.modules to ensure previous test imports don't trigger false positives
    for k in list(sys.modules.keys()):
        if k.startswith("pygments") or k == "apps.desktop.carbon_generator":
            del sys.modules[k]
            
    # 1. Verify pygments is not pre-loaded in sys.modules
    assert not any(k.startswith("pygments") for k in sys.modules), (
        "Pygments was pre-loaded, lazy load check is invalid"
    )
    
    # 2. Import carbon_generator and verify pygments is still not loaded
    import apps.desktop.carbon_generator as carbon_generator
    assert not any(k.startswith("pygments") for k in sys.modules), (
        "Pygments was loaded prematurely upon importing carbon_generator"
    )
    
    # 3. Render dummy code to force pygments load
    dummy_code = "def hello():\n    print('Hello World!')"
    
    # Run in a background thread to verify thread safety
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
    
    assert not thread.error, f"CarbonGenerator raised error during dynamic load: {thread.error}"
    assert thread.result_image is not None, "CarbonGenerator failed to render dummy image"
    assert "pygments" in sys.modules, "Pygments was not loaded after rendering code"
