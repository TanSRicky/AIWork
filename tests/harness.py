"""Fakes for running Screen.py's execution engine without a screen: tkinter,
pyautogui, pytesseract and PIL are replaced with stand-ins that record what a
macro would do. Used by test_engine.py."""
import importlib.util, json, sys, types
from unittest import mock

calls = []          # every mouse/keyboard action, in order
SCREEN_TEXT = {"words": [], "string": ""}   # what fake OCR "sees"
FOUND_IMAGES = set()                         # image paths fake matching "finds"

class FakeShot:
    """Stands in for a PIL screenshot; remembers how much it was enlarged."""
    def __init__(self, scale=1, width=1920, height=1080):
        self.scale, self.width, self.height = scale, width, height
    def resize(self, size, resample=None):
        return FakeShot(self.scale * size[0] // self.width, *size)

def install_fakes():
    tk = types.ModuleType("tkinter")
    for name in ["ttk", "filedialog", "messagebox", "simpledialog"]:
        setattr(tk, name, mock.MagicMock())
        sys.modules["tkinter." + name] = getattr(tk, name)
    tk.END = "end"; tk.SINGLE = "single"
    sys.modules["tkinter"] = tk

    pag = types.ModuleType("pyautogui")
    pag.moveTo = lambda x, y, duration=0: calls.append(("move", round(x), round(y)))
    pag.click = lambda button="left": calls.append(("click", button))
    pag.doubleClick = lambda: calls.append(("doubleClick",))
    pag.write = lambda text, interval=0: calls.append(("write", text))
    pag.press = lambda key: calls.append(("press", key))
    pag.hotkey = lambda *keys: calls.append(("hotkey",) + keys)
    pag.screenshot = lambda region=None: FakeShot()
    def locate_center(path, confidence=None, region=None):
        calls.append(("locate", path))
        return types.SimpleNamespace(x=10, y=20) if path in FOUND_IMAGES else None
    pag.locateCenterOnScreen = locate_center
    pag.locateOnScreen = lambda path, confidence=None: (calls.append(("locate", path)) or
                                                       ((0, 0, 5, 5) if path in FOUND_IMAGES else None))
    pag.locateAllOnScreen = lambda path, confidence=None, region=None: (
        [(0, 0, 4, 4)] if path in FOUND_IMAGES else [])
    pag.center = lambda box: (box[0] + box[2] // 2, box[1] + box[3] // 2)
    sys.modules["pyautogui"] = pag

    tess = types.ModuleType("pytesseract")
    tess.pytesseract = types.SimpleNamespace(tesseract_cmd="tesseract")
    tess.Output = types.SimpleNamespace(DICT="dict")
    def image_to_data(img, output_type=None):
        # Real OCR reports positions in the pixels of the image it was given,
        # so an enlarged screenshot gives enlarged positions.
        words, k = SCREEN_TEXT["words"], img.scale
        return {"text": [w for w, *_ in words], "conf": [95] * len(words),
                "left": [x * k for _, x, _ in words], "top": [y * k for *_, y in words],
                "width": [40 * k] * len(words), "height": [10 * k] * len(words)}
    tess.image_to_data = image_to_data
    tess.image_to_string = lambda img: SCREEN_TEXT["string"]
    sys.modules["pytesseract"] = tess

    pil = types.ModuleType("PIL")
    pil.Image = mock.MagicMock(); pil.ImageTk = mock.MagicMock()
    sys.modules["PIL"] = pil

def load_app(screen_path):
    install_fakes()
    spec = importlib.util.spec_from_file_location("Screen", screen_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    # Pretend Tesseract is installed; tests of the real search use real_find_tesseract.
    mod.real_find_tesseract, mod.find_tesseract = mod.find_tesseract, lambda: True
    return mod

def make_engine(mod, workspace):
    app = mod.MacroRecorderApp.__new__(mod.MacroRecorderApp)   # skip the GUI
    app.workspace_dir = workspace
    app.root = mock.MagicMock()
    app.root.after = lambda delay, fn, *a: fn(*a)
    app.status_label = mock.MagicMock()
    app.result = None
    app.status = lambda msg, color: setattr(app, "result", msg)
    return app

def run(app, sequence, sleeps=None):
    calls.clear()
    app.sequence = sequence
    app.result = None
    def fake_sleep(s):
        if sleeps is not None: sleeps.append(s)
    with mock.patch("time.sleep", fake_sleep):
        app.run_sequence_thread()
    return list(calls), app.result
