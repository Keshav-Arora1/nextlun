import os
import py_compile
import pytest

@pytest.mark.parametrize("filepath", [
    "apps/desktop/latex_renderer.py",
    "apps/desktop/carbon_generator.py",
    "apps/desktop/overlays.py",
    "apps/desktop/main.py",
    "apps/audio/noise_killer.py"
])
def test_compilation(filepath):
    """Verify that all Python files compile cleanly without syntax errors."""
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    full_path = os.path.join(project_root, filepath)
    
    assert os.path.exists(full_path), f"File {filepath} not found at {full_path}"
    
    try:
        py_compile.compile(full_path, doraise=True)
    except py_compile.PyCompileError as e:
        pytest.fail(f"Compilation failed for {filepath}: {e}")
