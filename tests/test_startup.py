import subprocess
import sys


def test_gui_import_does_not_load_download_libraries():
    """sunpy and goessolarretriever are slow to import, so they should only load when data is downloaded"""
    code = ("import sys, solarannotator.gui; "
            "print(sorted(m for m in ('sunpy', 'goessolarretriever', 'reproject') if m in sys.modules))")
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "[]"
