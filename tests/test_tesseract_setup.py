import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import detect_video


class TesseractSetupTests(unittest.TestCase):
    def setUp(self):
        self.fake_pytesseract = types.SimpleNamespace(
            pytesseract=types.SimpleNamespace(tesseract_cmd="tesseract")
        )
        self.modules = patch.dict(
            sys.modules, {"pytesseract": self.fake_pytesseract}
        )
        self.modules.start()
        self.addCleanup(self.modules.stop)

    def test_prefers_executable_found_on_path(self):
        executable = r"D:\Tools\Tesseract-OCR\tesseract.exe"
        with patch("detect_video.shutil.which", return_value=executable):
            module, reason = detect_video._setup_tesseract()

        self.assertIs(module, self.fake_pytesseract)
        self.assertEqual(reason, "")
        self.assertEqual(module.pytesseract.tesseract_cmd, executable)

    def test_uses_windows_install_location_when_not_on_path(self):
        executable = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
        with patch("detect_video.shutil.which", return_value=None), patch.object(
            Path, "exists", autospec=True,
            side_effect=lambda path: str(path) == executable,
        ):
            module, reason = detect_video._setup_tesseract()

        self.assertIs(module, self.fake_pytesseract)
        self.assertEqual(reason, "")
        self.assertEqual(module.pytesseract.tesseract_cmd, executable)


if __name__ == "__main__":
    unittest.main()
