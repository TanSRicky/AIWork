"""Tests for Screen.py's macro engine and the example workspace.

They run without a screen: harness.py swaps tkinter, pyautogui, pytesseract and
PIL for fakes that record each mouse and keyboard action.

Run from the project folder:  python -m unittest discover tests -v
"""
import glob, json, os, sys, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EX = os.path.join(ROOT, "example_workspace")
mod = harness.load_app(os.path.join(ROOT, "Screen.py"))

OPEN_NOTEPAD = [("hotkey", "win", "r"), ("write", "notepad"), ("press", "enter")]

def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)

def ex(name):
    return load_json(os.path.join(EX, name))

class Examples(unittest.TestCase):
    def setUp(self):
        self.app = harness.make_engine(mod, EX)
        harness.SCREEN_TEXT.update(words=[], string="")
        harness.FOUND_IMAGES.clear()

    def test_01_hello(self):
        sleeps = []
        calls, result = harness.run(self.app, ex("01 Hello Notepad.json"), sleeps)
        self.assertEqual(calls, OPEN_NOTEPAD + [("write", "Hello from AIWork!"), ("press", "enter")])
        self.assertEqual(result, "Sequence completed successfully!")
        self.assertIn(1.0, sleeps); self.assertIn(2.0, sleeps)   # the wait steps really wait

    def test_02_loop_runs_five_times_and_finishes(self):
        calls, result = harness.run(self.app, ex("02 Loop - repeat lines.json"))
        body = [("write", "This line was typed by a loop."), ("press", "enter")]
        self.assertEqual(calls, OPEN_NOTEPAD + body * 5 + [("write", "Done: 5 lines.")])
        self.assertEqual(result, "Sequence completed successfully!")

    def test_03_ocr_double_clicks_the_word(self):
        harness.SCREEN_TEXT["words"] = [("The", 100, 50), ("BANANA", 300, 50)]
        calls, result = harness.run(self.app, ex("03 OCR - find and click a word.json"))
        self.assertEqual(calls[-3:], [("move", 320, 55), ("doubleClick",), ("write", "APPLE ")])
        self.assertEqual(result, "Sequence completed successfully!")

    def test_03_ocr_word_missing_stops_with_step_number(self):
        calls, result = harness.run(self.app, ex("03 OCR - find and click a word.json"))
        self.assertEqual(result, "Failed at step 8.")
        self.assertNotIn(("write", "APPLE "), calls)

    def test_04_if_runs_only_matching_block(self):
        harness.SCREEN_TEXT["string"] = "Untitled - Notepad\nStatus: READY\n"
        calls, result = harness.run(self.app, ex("04 IF - react to what is on screen.json"))
        self.assertIn(("write", "  <- the robot saw READY"), calls)
        self.assertNotIn(("write", "  <- this should never be typed"), calls)
        self.assertEqual(result, "Sequence completed successfully!")

    def test_04_if_skips_when_text_absent(self):
        calls, result = harness.run(self.app, ex("04 IF - react to what is on screen.json"))
        self.assertEqual(calls[-1], ("write", "Status: READY"))
        self.assertEqual(result, "Sequence completed successfully!")

    def test_library_steps_all_run(self):
        lib = load_json(os.path.join(EX, "saved_steps_library.json"))
        calls, result = harness.run(self.app, list(lib.values()))
        self.assertEqual(calls, [("hotkey", "win", "r"), ("write", "notepad"), ("press", "enter"),
                                 ("hotkey", "ctrl", "a")])
        self.assertEqual(result, "Sequence completed successfully!")

class Tesseract(unittest.TestCase):
    def setUp(self):
        self.app = harness.make_engine(mod, EX)
        mod.pytesseract.pytesseract.tesseract_cmd = "tesseract"

    def test_ocr_macro_stops_with_clear_message_when_tesseract_missing(self):
        with mock.patch.object(mod, "find_tesseract", lambda: False):
            calls, result = harness.run(self.app, ex("03 OCR - find and click a word.json"))
        self.assertEqual(calls, [])          # nothing runs half-way
        self.assertIn("Step 8", result); self.assertIn("Tesseract OCR wasn't found", result)

    def test_macro_without_ocr_runs_without_tesseract(self):
        with mock.patch.object(mod, "find_tesseract", lambda: False):
            _, result = harness.run(self.app, ex("01 Hello Notepad.json"))
        self.assertEqual(result, "Sequence completed successfully!")

    def test_finds_tesseract_in_program_files_when_not_on_path(self):
        exe = os.path.join(r"C:\Program Files", "Tesseract-OCR", "tesseract.exe")
        with mock.patch.dict(os.environ, {"ProgramFiles": r"C:\Program Files"}), \
             mock.patch.object(mod.shutil, "which", lambda cmd: None), \
             mock.patch.object(mod.os.path, "isfile", lambda p: p == exe):
            self.assertTrue(mod.real_find_tesseract())
        self.assertEqual(mod.pytesseract.pytesseract.tesseract_cmd, exe)

    def test_reports_missing_tesseract(self):
        with mock.patch.object(mod.shutil, "which", lambda cmd: None), \
             mock.patch.object(mod.os.path, "isfile", lambda p: False):
            self.assertFalse(mod.real_find_tesseract())

class EngineFixes(unittest.TestCase):
    def setUp(self):
        self.app = harness.make_engine(mod, EX)

    def test_loop_finishes_instead_of_crashing(self):
        # Same shape as workspace_dir/find download.json, which used to crash
        # with a KeyError when its loop ended.
        seq = [{"type": "coords", "x": 636, "y": 204, "action": "Left Click"},
               {"type": "loop_start", "count": 22},
               {"type": "kb_press", "target": "tab"},
               {"type": "end_loop"}]
        calls, result = harness.run(self.app, seq)
        self.assertEqual(calls.count(("press", "tab")), 22)
        self.assertEqual(result, "Sequence completed successfully!")

    def test_nested_loops(self):
        seq = [{"type": "loop_start", "count": 3},
               {"type": "kb_press", "target": "a"},
               {"type": "loop_start", "count": 2}, {"type": "kb_press", "target": "b"}, {"type": "end_loop"},
               {"type": "end_loop"}]
        calls, _ = harness.run(self.app, seq)
        self.assertEqual([c[1] for c in calls], list("abb" * 3))

    def test_zero_count_loop_is_skipped(self):
        seq = [{"type": "loop_start", "count": 0}, {"type": "kb_press", "target": "x"},
               {"type": "end_loop"}, {"type": "kb_press", "target": "y"}]
        calls, result = harness.run(self.app, seq)
        self.assertEqual(calls, [("press", "y")])

    def test_bad_wait_fails_cleanly(self):
        _, result = harness.run(self.app, [{"type": "wait", "seconds": "soon"}])
        self.assertEqual(result, "Failed at step 1.")

    def test_relative_image_paths_resolve_against_workspace(self):
        harness.FOUND_IMAGES.add(os.path.join(EX, "button.png"))
        seq = [{"type": "if_image", "target": "button.png"},
               {"type": "image", "target": "button.png", "action": "Left Click", "region": None},
               {"type": "end_if"}]
        calls, result = harness.run(self.app, seq)
        self.assertIn(("move", 10, 20), calls)
        self.assertEqual(result, "Sequence completed successfully!")

    def test_absolute_image_paths_still_work(self):
        harness.FOUND_IMAGES.add("C:/old/snip.png" if os.name == "nt" else "/old/snip.png")
        p = next(iter(harness.FOUND_IMAGES))
        _, result = harness.run(self.app, [{"type": "image", "target": p, "action": "Left Click"}])
        self.assertEqual(result, "Sequence completed successfully!")

    def test_portable_path(self):
        pp = mod.MacroRecorderApp.portable_path
        self.assertEqual(pp(os.path.join(EX, "a.png"), EX), "a.png")
        self.assertEqual(pp(os.path.join(EX, "sub", "a.png"), EX), "sub/a.png")
        outside = os.path.abspath(os.path.join(os.sep, "elsewhere", "a.png"))
        self.assertEqual(pp(outside, EX), outside)
        self.assertEqual(pp(os.path.join(ROOT, "example_workspace")), "example_workspace")

    def test_sequence_list_describes_every_step(self):
        app = self.app
        app.listbox = mock.MagicMock()
        for path in glob.glob(os.path.join(EX, "*.json")) + glob.glob(os.path.join(ROOT, "workspace_dir", "*.json")):
            data = load_json(path)
            app.sequence = list(data.values()) if isinstance(data, dict) else data
            app.listbox.reset_mock()
            app.update_listbox()
            lines = [c.args[1] for c in app.listbox.insert.call_args_list]
            self.assertEqual(len(lines), len(app.sequence), path)
            self.assertFalse([l for l in lines if "UNKNOWN" in l], path)
        app.sequence = [{"type": "wait", "seconds": 2.5, "displayName": "Pause"}]
        app.listbox.reset_mock(); app.update_listbox()
        self.assertEqual(app.listbox.insert.call_args.args[1], "1. [Pause] ⏳ WAIT 2.5 s")

if __name__ == "__main__":
    unittest.main(verbosity=2)
