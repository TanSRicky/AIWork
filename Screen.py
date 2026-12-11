import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import pyautogui
import pytesseract
from pytesseract import Output
import time
import threading
import os
import json
import re
import copy
import shutil
from PIL import Image, ImageTk


# Tesseract is found on PATH or in its usual Windows install folders (see
# find_tesseract). If yours is somewhere else, set its full path here:
# pytesseract.pytesseract.tesseract_cmd = r'D:\Tools\Tesseract-OCR\tesseract.exe'

OCR_STEP_TYPES = ('text', 'bulk_text', 'if_text')

def find_tesseract():
    """Return True if Tesseract can be run, pointing pytesseract at it when it
    is installed but not on PATH (the Windows installer doesn't add it)."""
    cmd = pytesseract.pytesseract.tesseract_cmd
    if os.path.isfile(cmd) or shutil.which(cmd):
        return True
    folders = [os.environ.get("ProgramFiles", r"C:\Program Files"),
               os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
               os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")]
    for folder in folders:
        exe = os.path.join(folder, "Tesseract-OCR", "tesseract.exe")
        if os.path.isfile(exe):
            pytesseract.pytesseract.tesseract_cmd = exe
            return True
    return False

# Paths are resolved from this file's folder, so the app works from any
# machine and any current working directory.
APP_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_NAME = "macro_config.json"
DEFAULT_WORKSPACE = "workspace_dir"
# Tesseract misses small UI text (such as Notepad's 11pt font) in a
# full-size screenshot, so OCR runs on a copy enlarged by this factor.
OCR_SCALE = 2

class MacroRecorderApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Screen Automation Studio PRO")
        self.root.geometry("900x920")
        self.root.attributes("-topmost", True)

        self.sequence = []
        self.saved_steps = {}
        self.drag_start_index = None
        self.mouse_actions = ["Left Click", "Right Click", "Double Click", "Move/Hover Only"]
        self.special_keys = ["enter", "tab", "esc", "space", "backspace", "delete", "up", "down", "left", "right",
                             "win", "f5"]
        self.modifiers = ["ctrl", "shift", "alt", "none"]

        # --- Native Menu Bar ---
        self.menu_bar = tk.Menu(self.root)
        self.root.config(menu=self.menu_bar)
        self.file_menu = tk.Menu(self.menu_bar, tearoff=0)
        self.file_menu.add_command(label="Change Workspace...", command=self.change_workspace)
        self.file_menu.add_command(label="Save Sequence...", command=self.save_sequence)
        self.file_menu.add_separator()
        self.file_menu.add_command(label="Exit", command=self.root.quit)
        self.menu_bar.add_cascade(label="File", menu=self.file_menu, underline=0)

        self.config_file = os.path.join(APP_DIR, CONFIG_NAME)
        self.workspace_dir = os.path.join(APP_DIR, DEFAULT_WORKSPACE)
        self.load_config()

        workspace_frame = ttk.Frame(root)
        workspace_frame.pack(fill='x', padx=10, pady=(10, 0))
        ttk.Label(workspace_frame, text="Workspace:", font=("Arial", 9, "bold")).pack(side="left")
        self.lbl_workspace = ttk.Label(workspace_frame, text=self.workspace_dir, foreground="blue", cursor="hand2")
        self.lbl_workspace.pack(side="left", padx=5)
        ttk.Button(workspace_frame, text="Change Folder", command=self.change_workspace).pack(side="right")

        # --- Middle: Input Tabs ---
        self.notebook = ttk.Notebook(root)
        self.notebook.pack(pady=10, expand=False, fill='x', padx=10)

        # 1. Text Tab
        self.tab_text = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_text, text=" OCR Text ")
        ttk.Label(self.tab_text, text="Text to find:").pack(pady=(5, 0))
        self.text_entry = ttk.Entry(self.tab_text, width=30)
        self.text_entry.pack(pady=2)

        reg_frame = ttk.Frame(self.tab_text)
        reg_frame.pack(pady=2)
        ttk.Label(reg_frame, text="Scan Region (Optional):").pack(side="left")
        self.text_region_var = tk.StringVar()
        ttk.Entry(reg_frame, textvariable=self.text_region_var, width=15).pack(side="left", padx=5)
        ttk.Button(reg_frame, text="🎯 Pick Box", command=lambda: self.pick_bounding_box(self.text_region_var)).pack(
            side="left")

        self.text_action_combo = ttk.Combobox(self.tab_text, values=self.mouse_actions, state="readonly", width=15)
        self.text_action_combo.set("Left Click")
        self.text_action_combo.pack(pady=5)

        btn_frame_text = ttk.Frame(self.tab_text)
        btn_frame_text.pack(pady=5)
        ttk.Button(btn_frame_text, text="Add Single", command=self.add_text_action).grid(row=0, column=0, padx=5)
        ttk.Button(btn_frame_text, text="Add BULK (All)", command=self.add_bulk_text_action).grid(row=0, column=1,
                                                                                                  padx=5)

        # 2. Image Tab
        self.tab_image = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_image, text=" Image Match ")
        ttk.Label(self.tab_image, text="Target Image:").pack(pady=(5, 0))

        img_pick_frame = ttk.Frame(self.tab_image)
        img_pick_frame.pack(pady=2)
        self.image_path = tk.StringVar()
        ttk.Label(img_pick_frame, textvariable=self.image_path, width=20).pack(side="left")
        ttk.Button(img_pick_frame, text="Browse...", command=self.browse_image).pack(side="left", padx=2)
        ttk.Button(img_pick_frame, text="✂️ Snip Screen", command=self.snip_screen_to_image).pack(side="left", padx=2)

        reg_frame_img = ttk.Frame(self.tab_image)
        reg_frame_img.pack(pady=2)
        ttk.Label(reg_frame_img, text="Scan Region (Optional):").pack(side="left")
        self.img_region_var = tk.StringVar()
        ttk.Entry(reg_frame_img, textvariable=self.img_region_var, width=15).pack(side="left", padx=5)
        ttk.Button(reg_frame_img, text="🎯 Pick Box", command=lambda: self.pick_bounding_box(self.img_region_var)).pack(
            side="left")

        self.img_action_combo = ttk.Combobox(self.tab_image, values=self.mouse_actions, state="readonly", width=15)
        self.img_action_combo.set("Left Click")
        self.img_action_combo.pack(pady=5)

        btn_frame_img = ttk.Frame(self.tab_image)
        btn_frame_img.pack(pady=5)
        ttk.Button(btn_frame_img, text="Add Single", command=self.add_image_action).grid(row=0, column=0, padx=5)
        ttk.Button(btn_frame_img, text="Add BULK (All)", command=self.add_bulk_image_action).grid(row=0, column=1,
                                                                                                  padx=5)

        # 3. Coordinates Tab
        self.tab_coords = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_coords, text=" Coordinates ")
        coord_frame = ttk.Frame(self.tab_coords)
        coord_frame.pack(pady=10)
        ttk.Label(coord_frame, text="X:").grid(row=0, column=0, padx=2)
        self.x_entry = ttk.Entry(coord_frame, width=8)
        self.x_entry.grid(row=0, column=1, padx=2)
        ttk.Label(coord_frame, text="Y:").grid(row=0, column=2, padx=2)
        self.y_entry = ttk.Entry(coord_frame, width=8)
        self.y_entry.grid(row=0, column=3, padx=2)
        self.coord_action_combo = ttk.Combobox(self.tab_coords, values=self.mouse_actions, state="readonly", width=15)
        self.coord_action_combo.set("Left Click")
        self.coord_action_combo.pack(pady=5)
        btn_frame_coords = ttk.Frame(self.tab_coords)
        btn_frame_coords.pack(pady=5)
        ttk.Button(btn_frame_coords, text="🎯 Pick", command=self.pick_coordinates).grid(row=0, column=0, padx=5)
        ttk.Button(btn_frame_coords, text="Add Coord Action", command=self.add_coord_action).grid(row=0, column=1,
                                                                                                  padx=5)
        ttk.Button(btn_frame_coords, text="🔴 Record Bulk Route", command=self.record_bulk_coords).grid(row=0, column=2,
                                                                                                       padx=5)

        # 4. Keyboard Tab
        self.tab_keyboard = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_keyboard, text=" Keyboard ")
        kb_type_frame = ttk.Frame(self.tab_keyboard)
        kb_type_frame.pack(pady=5)
        ttk.Label(kb_type_frame, text="Type Text:").grid(row=0, column=0, padx=5)
        self.kb_type_entry = ttk.Entry(kb_type_frame, width=25)
        self.kb_type_entry.grid(row=0, column=1, padx=5)
        ttk.Button(kb_type_frame, text="Add Type", command=self.add_kb_type).grid(row=0, column=2, padx=5)

        kb_press_frame = ttk.Frame(self.tab_keyboard)
        kb_press_frame.pack(pady=5)
        ttk.Label(kb_press_frame, text="Press Key:").grid(row=0, column=0, padx=5)
        self.kb_press_combo = ttk.Combobox(kb_press_frame, values=self.special_keys, state="readonly", width=15)
        self.kb_press_combo.set("enter")
        self.kb_press_combo.grid(row=0, column=1, padx=5)
        ttk.Button(kb_press_frame, text="Add Press", command=self.add_kb_press).grid(row=0, column=2, padx=5)

        kb_hotkey_frame = ttk.Frame(self.tab_keyboard)
        kb_hotkey_frame.pack(pady=5)
        ttk.Label(kb_hotkey_frame, text="Hotkey:").grid(row=0, column=0, padx=5)
        self.kb_hotkey_mod = ttk.Combobox(kb_hotkey_frame, values=self.modifiers, state="readonly", width=8)
        self.kb_hotkey_mod.set("ctrl")
        self.kb_hotkey_mod.grid(row=0, column=1, padx=2)
        ttk.Label(kb_hotkey_frame, text="+").grid(row=0, column=2)
        self.kb_hotkey_key = ttk.Entry(kb_hotkey_frame, width=5)
        self.kb_hotkey_key.grid(row=0, column=3, padx=2)
        ttk.Button(kb_hotkey_frame, text="Add Hotkey", command=self.add_kb_hotkey).grid(row=0, column=4, padx=5)

        # 5. Flow Control Tab
        self.tab_flow = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_flow, text=" 🔀 Flow Control ")
        flow_loop = ttk.Frame(self.tab_flow)
        flow_loop.pack(pady=10)
        ttk.Label(flow_loop, text="Repeat next steps").grid(row=0, column=0)
        self.loop_count = ttk.Entry(flow_loop, width=5)
        self.loop_count.insert(0, "5")
        self.loop_count.grid(row=0, column=1, padx=5)
        ttk.Label(flow_loop, text="times.").grid(row=0, column=2)
        ttk.Button(flow_loop, text="Add [LOOP Start]", command=self.add_loop_start).grid(row=0, column=3, padx=10)
        flow_if = ttk.Frame(self.tab_flow)
        flow_if.pack(pady=10)
        ttk.Label(flow_if, text="If Exists on Screen:").grid(row=0, column=0)
        self.if_type = ttk.Combobox(flow_if, values=["Image Path", "OCR Text"], state="readonly", width=12)
        self.if_type.set("Image Path")
        self.if_type.grid(row=0, column=1, padx=5)
        self.if_target = ttk.Entry(flow_if, width=20)
        self.if_target.grid(row=0, column=2, padx=5)
        ttk.Button(flow_if, text="Add [IF Start]", command=self.add_if_start).grid(row=0, column=3, padx=10)
        flow_wait = ttk.Frame(self.tab_flow)
        flow_wait.pack(pady=10)
        ttk.Label(flow_wait, text="Wait").grid(row=0, column=0)
        self.wait_seconds = ttk.Entry(flow_wait, width=5)
        self.wait_seconds.insert(0, "1")
        self.wait_seconds.grid(row=0, column=1, padx=5)
        ttk.Label(flow_wait, text="seconds.").grid(row=0, column=2)
        ttk.Button(flow_wait, text="Add [WAIT]", command=self.add_wait).grid(row=0, column=3, padx=10)
        flow_ends = ttk.Frame(self.tab_flow)
        flow_ends.pack(pady=10)
        ttk.Button(flow_ends, text="Add [END LOOP]", command=lambda: self.add_end_tag("end_loop")).grid(row=0, column=0,
                                                                                                        padx=10)
        ttk.Button(flow_ends, text="Add [END IF]", command=lambda: self.add_end_tag("end_if")).grid(row=0, column=1,
                                                                                                    padx=10)

        # --- Step Naming ---
        name_frame = ttk.Frame(root)
        name_frame.pack(fill="x", padx=10, pady=(0, 5))
        ttk.Label(name_frame, text="Step Name (Optional):", font=("Arial", 9, "italic")).pack(side="left")
        self.step_name_entry = ttk.Entry(name_frame, width=40)
        self.step_name_entry.pack(side="left", padx=5)

        # --- Bottom Half: Dual Panes ---
        bottom_frame = ttk.Frame(root)
        bottom_frame.pack(fill="both", expand=True, padx=10, pady=5)

        # --- Left Pane Notebook ---
        self.left_notebook = ttk.Notebook(bottom_frame)
        self.left_notebook.pack(side="left", fill="both", expand=True, padx=(0, 5))

        # Tab A: Sequences Files
        seq_tab = ttk.Frame(self.left_notebook)
        self.left_notebook.add(seq_tab, text="📁 Sequences")
        self.file_listbox = tk.Listbox(seq_tab, selectmode=tk.SINGLE)
        self.file_listbox.pack(fill="both", expand=True, padx=5, pady=5)
        self.file_listbox.bind('<Double-1>', self.load_selected_file)
        btn_frame_files = ttk.Frame(seq_tab)
        btn_frame_files.pack(fill="x", padx=5, pady=(0, 5))
        ttk.Button(btn_frame_files, text="Load", command=self.load_selected_file).pack(side="left", expand=True,
                                                                                       fill="x")

        # Tab B: Saved Steps
        step_tab = ttk.Frame(self.left_notebook)
        self.left_notebook.add(step_tab, text="🧩 Steps")
        self.steps_listbox = tk.Listbox(step_tab, selectmode=tk.SINGLE)
        self.steps_listbox.pack(fill="both", expand=True, padx=5, pady=5)
        self.steps_listbox.bind('<Double-1>', self.append_saved_step)
        btn_frame_steps = ttk.Frame(step_tab)
        btn_frame_steps.pack(fill="x", padx=5, pady=(0, 5))
        ttk.Button(btn_frame_steps, text="Add", command=self.append_saved_step).pack(side="left", expand=True, fill="x")
        ttk.Button(btn_frame_steps, text="Delete", command=self.delete_saved_step).pack(side="right", expand=False)

        # Tab C: Saved Images (NEW)
        img_lib_tab = ttk.Frame(self.left_notebook)
        self.left_notebook.add(img_lib_tab, text="🖼️ Images")

        self.img_listbox = tk.Listbox(img_lib_tab, selectmode=tk.SINGLE, height=6)
        self.img_listbox.pack(fill="both", expand=True, padx=5, pady=5)
        self.img_listbox.bind('<<ListboxSelect>>', self.preview_library_image)
        self.img_listbox.bind('<Double-1>', lambda e: self.use_library_image())

        self.img_preview_label = ttk.Label(img_lib_tab, text="No image selected", anchor="center")
        self.img_preview_label.pack(fill="x", padx=5, pady=5)
        self.current_preview_img = None

        btn_frame_img_lib = ttk.Frame(img_lib_tab)
        btn_frame_img_lib.pack(fill="x", padx=5, pady=(0, 5))
        ttk.Button(btn_frame_img_lib, text="Use Image", command=self.use_library_image).pack(side="left", expand=True,
                                                                                             fill="x", padx=(0, 2))
        ttk.Button(btn_frame_img_lib, text="Delete", command=self.delete_library_image).pack(side="right", expand=False)

        # --- Right Pane: Action Sequence ---
        right_pane = ttk.Frame(bottom_frame)
        right_pane.pack(side="right", fill="both", expand=True, padx=(5, 0))

        list_frame = ttk.LabelFrame(right_pane, text=" Current Sequence (Right Click to Edit) ")
        list_frame.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(list_frame, selectmode=tk.SINGLE, height=12)
        self.listbox.pack(fill="both", expand=True, padx=5, pady=5)
        self.listbox.bind('<Button-1>', self.on_drag_start)
        self.listbox.bind('<ButtonRelease-1>', self.on_drag_release)
        self.listbox.bind('<<ListboxSelect>>', self.update_preview_pane)

        self.sequence_menu = tk.Menu(self.root, tearoff=0)
        self.sequence_menu.add_command(label="✏️ Edit Step Name", command=self.edit_step_name)
        self.sequence_menu.add_command(label="💾 Save Step to Library", command=self.save_step_to_library)
        self.sequence_menu.add_separator()
        self.sequence_menu.add_command(label="❌ Delete Step", command=self.delete_selected)
        self.listbox.bind("<Button-3>", self.show_sequence_menu)

        preview_frame = ttk.LabelFrame(right_pane, text=" Step Details ")
        preview_frame.pack(fill="x", expand=False, pady=(5, 0))
        self.preview_listbox = tk.Listbox(preview_frame, selectmode=tk.SINGLE, height=3, foreground="gray")
        self.preview_listbox.pack(fill="both", expand=True, padx=5, pady=5)

        self.preview_menu = tk.Menu(self.root, tearoff=0)
        self.preview_menu.add_command(label="📋 Copy as JSON", command=lambda: self.export_coordinate("json"))
        self.preview_menu.add_command(label="📋 Copy as Python Dictionary",
                                      command=lambda: self.export_coordinate("dict"))
        self.preview_menu.add_command(label="📋 Copy as Tuple (x, y)", command=lambda: self.export_coordinate("tuple"))
        self.preview_listbox.bind("<Button-3>", self.show_preview_menu)
        self.preview_listbox.bind("<Button-2>", self.show_preview_menu)

        # --- Controls Bar ---
        btn_frame = ttk.Frame(root)
        btn_frame.pack(fill="x", padx=10, pady=5)
        ttk.Button(btn_frame, text="Unpack Bulk", command=self.unpack_bulk).pack(side="left", padx=2)
        ttk.Button(btn_frame, text="Clear All", command=self.clear_sequence).pack(side="left", padx=2)
        self.run_btn = ttk.Button(btn_frame, text="▶ RUN CURRENT", command=self.start_execution)
        self.run_btn.pack(side="right", padx=2)

        self.status_label = ttk.Label(root, text="Ready.", foreground="gray", font=("Arial", 9, "bold"))
        self.status_label.pack(pady=5)

        self.refresh_file_list()
        self.load_steps_library()

        # --- NEW: Image Library Logic ---

    def preview_library_image(self, event=None):
        """Displays a thumbnail of the selected image in the left pane."""
        selected = self.img_listbox.curselection()
        if not selected: return
        filename = self.img_listbox.get(selected[0])
        filepath = os.path.join(self.workspace_dir, filename)
        try:
            img = Image.open(filepath)
            img.thumbnail((150, 80))  # Resize for thumbnail preview
            self.current_preview_img = ImageTk.PhotoImage(img)
            self.img_preview_label.config(image=self.current_preview_img, text="")
        except Exception:
            self.img_preview_label.config(image='', text="Preview not available")

    def use_library_image(self):
        """Loads the selected image into the 'Target Image' field."""
        selected = self.img_listbox.curselection()
        if not selected: return
        filename = self.img_listbox.get(selected[0])
        filepath = os.path.join(self.workspace_dir, filename)

        # Load path and jump to the correct tab
        self.image_path.set(filepath)
        self.notebook.select(self.tab_image)
        self.status(f"Loaded image into builder: {filename}", "blue")

    def delete_library_image(self):
        """Deletes the image file from the hard drive."""
        selected = self.img_listbox.curselection()
        if not selected: return
        filename = self.img_listbox.get(selected[0])
        filepath = os.path.join(self.workspace_dir, filename)

        if messagebox.askyesno("Confirm Delete", f"Delete '{filename}' from hard drive?", parent=self.root):
            try:
                os.remove(filepath)
                self.refresh_file_list()
                self.img_preview_label.config(image='', text="No image selected")

                # Clear the input box if we just deleted the image it was using
                if self.image_path.get() == filepath:
                    self.image_path.set("")

                self.status(f"Deleted {filename}", "green")
            except Exception as e:
                self.status(f"Error deleting file: {e}", "red")

    # --- Bounding Box / Snipping Logic ---
    def create_overlay_canvas(self, on_complete_callback):
        self.root.iconify()
        time.sleep(0.3)
        self.overlay = tk.Toplevel(self.root)
        self.overlay.attributes('-fullscreen', True, '-topmost', True, '-alpha', 0.3)
        self.overlay.config(cursor="crosshair")

        self.canvas = tk.Canvas(self.overlay, bg="black", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        self.start_x = None
        self.start_y = None
        self.rect = None

        def on_press(event):
            self.start_x = event.x
            self.start_y = event.y
            self.rect = self.canvas.create_rectangle(self.start_x, self.start_y, self.start_x, self.start_y,
                                                     outline='red', width=3)

        def on_drag(event):
            curX, curY = (event.x, event.y)
            self.canvas.coords(self.rect, self.start_x, self.start_y, curX, curY)

        def on_release(event):
            end_x, end_y = event.x, event.y
            self.overlay.destroy()
            self.root.deiconify()

            x1, x2 = sorted([self.start_x, end_x])
            y1, y2 = sorted([self.start_y, end_y])
            w, h = x2 - x1, y2 - y1

            if w > 5 and h > 5:
                on_complete_callback(x1, y1, w, h)

        self.canvas.bind("<ButtonPress-1>", on_press)
        self.canvas.bind("<B1-Motion>", on_drag)
        self.canvas.bind("<ButtonRelease-1>", on_release)
        self.overlay.bind("<Escape>", lambda e: [self.overlay.destroy(), self.root.deiconify()])

    def pick_bounding_box(self, tk_var):
        def set_val(x, y, w, h):
            tk_var.set(f"{x},{y},{w},{h}")

        self.create_overlay_canvas(set_val)

    def snip_screen_to_image(self):
        def save_snip(x, y, w, h):
            img = pyautogui.screenshot(region=(x, y, w, h))
            filename = os.path.join(self.workspace_dir, f"snip_{int(time.time())}.png")
            img.save(filename)
            self.image_path.set(filename)
            self.refresh_file_list()  # Updates the Images tab immediately
            self.status(f"Saved snip to workspace.", "green")

        self.create_overlay_canvas(save_snip)

    # --- Config & Workspace Logic ---
    def load_config(self):
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    config = json.load(f)
                path = os.path.expanduser(config.get("workspace_dir", ""))
                if path:
                    # Relative paths in the config are relative to the app folder
                    path = os.path.normpath(os.path.join(APP_DIR, path))
                    if os.path.isdir(path):
                        self.workspace_dir = path
            except (OSError, ValueError):
                pass
        os.makedirs(self.workspace_dir, exist_ok=True)

    def save_config(self):
        try:
            with open(self.config_file, 'w') as f:
                json.dump({"workspace_dir": self.portable_path(self.workspace_dir)}, f, indent=4)
        except OSError:
            pass

    @staticmethod
    def portable_path(path, base=APP_DIR):
        """Store paths inside `base` as relative paths, so configs and macros
        work for anyone who clones the project or copies the workspace."""
        path = os.path.abspath(path)
        try:
            if os.path.commonpath([path, base]) == base:
                return os.path.relpath(path, base).replace(os.sep, "/")
        except ValueError:  # different drives on Windows
            pass
        return path

    def resolve_image(self, path):
        """Image paths in macros may be relative to the workspace folder."""
        path = os.path.expanduser(path)
        return path if os.path.isabs(path) else os.path.join(self.workspace_dir, path)

    def change_workspace(self):
        new_dir = filedialog.askdirectory(title="Select Workspace Folder", initialdir=self.workspace_dir, parent=self.root)
        if new_dir:
            self.workspace_dir = new_dir
            self.lbl_workspace.config(text=self.workspace_dir)
            self.save_config()
            self.refresh_file_list()
            self.load_steps_library()

    def refresh_file_list(self):
        self.file_listbox.delete(0, tk.END)
        self.img_listbox.delete(0, tk.END)  # Clear image list

        if os.path.exists(self.workspace_dir):
            for file in os.listdir(self.workspace_dir):
                if file.endswith(".json") and file not in [CONFIG_NAME, "saved_steps_library.json"]:
                    self.file_listbox.insert(tk.END, file)
                # Parse image files for the new Images Tab
                elif file.lower().endswith(('.png', '.jpg', '.jpeg')):
                    self.img_listbox.insert(tk.END, file)

    def load_selected_file(self, event=None):
        selected = self.file_listbox.curselection()
        if not selected: return
        filepath = os.path.join(self.workspace_dir, self.file_listbox.get(selected[0]))
        try:
            with open(filepath, 'r') as f:
                self.sequence = json.load(f)
            self.update_listbox()
            self.status(f"Loaded successfully", "green")
        except:
            pass

    def append_selected_file(self, event=None):
        selected = self.file_listbox.curselection()
        if not selected: return
        filepath = os.path.join(self.workspace_dir, self.file_listbox.get(selected[0]))
        try:
            with open(filepath, 'r') as f:
                self.sequence.extend(json.load(f))
            self.update_listbox()
            self.status(f"Appended successfully", "green")
        except:
            pass

    def save_sequence(self):
        if not self.sequence: return
        filepath = filedialog.asksaveasfilename(initialdir=self.workspace_dir, defaultextension=".json",
                                                filetypes=[("JSON files", "*.json")], parent=self.root)
        if filepath:
            with open(filepath, 'w') as f: json.dump(self.sequence, f, indent=4)
            self.refresh_file_list()
            self.status("Saved", "green")

    def clear_sequence(self):
        self.sequence = []
        self.update_listbox()
        self.preview_listbox.delete(0, tk.END)

    # --- Saved Steps Library Management ---
    def load_steps_library(self):
        path = os.path.join(self.workspace_dir, "saved_steps_library.json")
        if os.path.exists(path):
            try:
                with open(path, 'r') as f:
                    self.saved_steps = json.load(f)
            except:
                self.saved_steps = {}
        else:
            self.saved_steps = {}
        self.refresh_saved_steps_ui()

    def save_steps_library(self):
        path = os.path.join(self.workspace_dir, "saved_steps_library.json")
        try:
            with open(path, 'w') as f:
                json.dump(self.saved_steps, f, indent=4)
        except Exception as e:
            self.status(f"Error saving library: {e}", "red")

    def refresh_saved_steps_ui(self):
        self.steps_listbox.delete(0, tk.END)
        for name in self.saved_steps.keys(): self.steps_listbox.insert(tk.END, name)

    def append_saved_step(self, event=None):
        selected = self.steps_listbox.curselection()
        if not selected: return
        name = self.steps_listbox.get(selected[0])
        act = copy.deepcopy(self.saved_steps[name])
        self.sequence.append(act)
        self.update_listbox()
        self.status(f"Appended step: {name}", "green")

    def delete_saved_step(self):
        selected = self.steps_listbox.curselection()
        if not selected: return
        name = self.steps_listbox.get(selected[0])
        if messagebox.askyesno("Confirm Delete", f"Delete '{name}' from library?", parent=self.root):
            self.saved_steps.pop(name, None)
            self.save_steps_library()
            self.refresh_saved_steps_ui()

    # --- UI Management & Helpers ---
    def delete_selected(self):
        selected = self.listbox.curselection()
        if selected:
            self.sequence.pop(selected[0])
            self.update_listbox()
            self.preview_listbox.delete(0, tk.END)

    def get_step_name(self):
        name = self.step_name_entry.get().strip()
        self.step_name_entry.delete(0, tk.END)
        return name if name else None

    def show_sequence_menu(self, event):
        index = self.listbox.nearest(event.y)
        if index >= 0:
            self.listbox.selection_clear(0, tk.END)
            self.listbox.selection_set(index)
            self.update_preview_pane()
            self.sequence_menu.tk_popup(event.x_root, event.y_root)

    def edit_step_name(self):
        selected = self.listbox.curselection()
        if not selected: return
        index = selected[0]
        current_name = self.sequence[index].get("displayName", "")
        new_name = simpledialog.askstring("Edit Step Name", "Enter a display name for this step:",
                                          initialvalue=current_name, parent=self.root)
        if new_name is not None:
            if new_name.strip() == "":
                self.sequence[index].pop("displayName", None)
            else:
                self.sequence[index]["displayName"] = new_name.strip()
            self.update_listbox()

    def save_step_to_library(self):
        selected = self.listbox.curselection()
        if not selected: return
        index = selected[0]
        act = copy.deepcopy(self.sequence[index])
        current_name = act.get("displayName", f"Saved Step")
        lib_name = simpledialog.askstring("Save to Library", "Enter a name for this reusable step:",
                                          initialvalue=current_name, parent=self.root)
        if lib_name:
            act["displayName"] = lib_name.strip()
            self.saved_steps[lib_name.strip()] = act
            self.save_steps_library()
            self.refresh_saved_steps_ui()
            self.status(f"Saved step to library: {lib_name}", "green")

    def show_preview_menu(self, event):
        index = self.preview_listbox.nearest(event.y)
        if index >= 0:
            self.preview_listbox.selection_clear(0, tk.END)
            self.preview_listbox.selection_set(index)
            text = self.preview_listbox.get(index)
            if "X=" in text and "Y=" in text:
                self.preview_menu.tk_popup(event.x_root, event.y_root)

    def export_coordinate(self, export_format):
        selected = self.preview_listbox.curselection()
        if not selected: return
        text = self.preview_listbox.get(selected[0])
        match = re.search(r'X=(\d+),\s*Y=(\d+)', text)
        if match:
            x, y = int(match.group(1)), int(match.group(2))
            if export_format == "json":
                output = f'{{"x": {x}, "y": {y}}}'
            elif export_format == "dict":
                output = f"{{'x': {x}, 'y': {y}}}"
            elif export_format == "tuple":
                output = f"({x}, {y})"
            self.root.clipboard_clear()
            self.root.clipboard_append(output)
            self.root.update()
            self.status(f"Copied to clipboard: {output}", "green")

    def update_preview_pane(self, event=None):
        self.preview_listbox.delete(0, tk.END)
        selected = self.listbox.curselection()
        if not selected: return
        act = self.sequence[selected[0]]

        if act['type'] == 'bulk_coords':
            self.preview_listbox.insert(tk.END, f"--- {len(act['coords'])} Recorded Clicks ---")
            for i, (x, y) in enumerate(act['coords'], 1):
                self.preview_listbox.insert(tk.END, f"Point {i}: X={x}, Y={y}")
        elif act['type'] == 'coords':
            self.preview_listbox.insert(tk.END, f"Single Action: X={act['x']}, Y={act['y']}")
        elif act['type'] in ['bulk_text', 'bulk_image']:
            self.preview_listbox.insert(tk.END, "Dynamic Bulk Action.")
            self.preview_listbox.insert(tk.END, "Will scan screen at runtime and click ALL matches.")
        else:
            self.preview_listbox.insert(tk.END, "Standard Action Step.")

    def unpack_bulk(self):
        selected = self.listbox.curselection()
        if not selected: return
        index = selected[0]
        act = self.sequence[index]

        if act['type'] == 'bulk_coords':
            self.sequence.pop(index)
            action_type = act.get('action', 'Left Click')
            base_name = act.get('displayName')
            for i, (x, y) in enumerate(act['coords']):
                single_act = {"type": "coords", "x": x, "y": y, "action": action_type}
                if base_name: single_act["displayName"] = f"{base_name} (Pt {i + 1})"
                self.sequence.insert(index + i, single_act)
            self.update_listbox()
            self.preview_listbox.delete(0, tk.END)
            self.status("Unpacked bulk coordinates into individual steps.", "green")
        else:
            self.status("You can only unpack 'Bulk Route' coordinate steps.", "red")

    def on_drag_start(self, event):
        index = self.listbox.nearest(event.y)
        if index >= 0: self.drag_start_index = index

    def on_drag_release(self, event):
        if self.drag_start_index is None: return
        drag_end_index = self.listbox.nearest(event.y)
        if self.drag_start_index != drag_end_index:
            moved_item = self.sequence.pop(self.drag_start_index)
            self.sequence.insert(drag_end_index, moved_item)
            self.update_listbox()
            self.listbox.selection_clear(0, tk.END)
            self.listbox.selection_set(drag_end_index)
            self.update_preview_pane()
        self.drag_start_index = None

    def pick_coordinates(self):
        self.root.iconify()
        time.sleep(0.3)
        overlay = tk.Toplevel(self.root)
        overlay.attributes('-fullscreen', True, '-topmost', True, '-alpha', 0.3)
        overlay.config(bg='black', cursor="crosshair")

        def on_click(event):
            self.x_entry.delete(0, tk.END)
            self.x_entry.insert(0, str(event.x_root))
            self.y_entry.delete(0, tk.END)
            self.y_entry.insert(0, str(event.y_root))
            overlay.destroy()
            self.root.deiconify()

        overlay.bind('<Button-1>', on_click)

    def record_bulk_coords(self):
        name = self.get_step_name()
        self.root.iconify()
        time.sleep(0.3)
        self.bulk_temp_list = []
        self.overlay = tk.Toplevel(self.root)
        self.overlay.attributes('-fullscreen', True, '-topmost', True, '-alpha', 0.3)
        self.overlay.config(bg='black', cursor="crosshair")

        def on_left_click(event):
            self.bulk_temp_list.append((event.x_root, event.y_root))

        def on_stop(event):
            self.overlay.destroy()
            if self.bulk_temp_list:
                act = {"type": "bulk_coords", "coords": self.bulk_temp_list, "action": self.coord_action_combo.get()}
                if name: act["displayName"] = name
                self.sequence.append(act)
                self.update_listbox()
            self.root.deiconify()

        self.overlay.bind('<Button-1>', on_left_click)
        self.overlay.bind('<Button-3>', on_stop)
        self.overlay.bind('<Escape>', on_stop)

    # --- Action Builders ---
    def _parse_region(self, reg_string):
        if not reg_string: return None
        try:
            return tuple(map(int, reg_string.split(',')))
        except:
            return None

    def add_text_action(self):
        target = self.text_entry.get().strip()
        if target:
            act = {"type": "text", "target": target, "action": self.text_action_combo.get(),
                   "region": self._parse_region(self.text_region_var.get())}
            name = self.get_step_name()
            if name: act["displayName"] = name
            self.sequence.append(act)
            self.update_listbox()

    def add_bulk_text_action(self):
        target = self.text_entry.get().strip()
        if target:
            act = {"type": "bulk_text", "target": target, "action": self.text_action_combo.get(),
                   "region": self._parse_region(self.text_region_var.get())}
            name = self.get_step_name()
            if name: act["displayName"] = name
            self.sequence.append(act)
            self.update_listbox()

    def browse_image(self):
        filepath = filedialog.askopenfilename(initialdir=self.workspace_dir,
                                              filetypes=(("Images", "*.png *.jpg"), ("All", "*.*")), parent=self.root)
        if filepath: self.image_path.set(filepath)

    def add_image_action(self):
        target = self.image_path.get()
        if target and os.path.exists(self.resolve_image(target)):
            act = {"type": "image", "target": self.portable_path(self.resolve_image(target), self.workspace_dir), "action": self.img_action_combo.get(),
                   "region": self._parse_region(self.img_region_var.get())}
            name = self.get_step_name()
            if name: act["displayName"] = name
            self.sequence.append(act)
            self.update_listbox()

    def add_bulk_image_action(self):
        target = self.image_path.get()
        if target and os.path.exists(self.resolve_image(target)):
            act = {"type": "bulk_image", "target": self.portable_path(self.resolve_image(target), self.workspace_dir), "action": self.img_action_combo.get(),
                   "region": self._parse_region(self.img_region_var.get())}
            name = self.get_step_name()
            if name: act["displayName"] = name
            self.sequence.append(act)
            self.update_listbox()

    def add_coord_action(self):
        try:
            x, y = int(self.x_entry.get()), int(self.y_entry.get())
            act = {"type": "coords", "x": x, "y": y, "action": self.coord_action_combo.get()}
            name = self.get_step_name()
            if name: act["displayName"] = name
            self.sequence.append(act)
            self.update_listbox()
        except ValueError:
            messagebox.showerror("Error", "Coordinates must be numbers.", parent=self.root)

    def add_kb_type(self):
        text = self.kb_type_entry.get()
        if text:
            act = {"type": "kb_type", "target": text}
            name = self.get_step_name()
            if name: act["displayName"] = name
            self.sequence.append(act)
            self.update_listbox()
            self.kb_type_entry.delete(0, tk.END)

    def add_kb_press(self):
        key = self.kb_press_combo.get()
        act = {"type": "kb_press", "target": key}
        name = self.get_step_name()
        if name: act["displayName"] = name
        self.sequence.append(act)
        self.update_listbox()

    def add_kb_hotkey(self):
        mod = self.kb_hotkey_mod.get()
        key = self.kb_hotkey_key.get().strip().lower()
        if key:
            act = {"type": "kb_hotkey", "mod": mod, "target": key}
            if mod == "none": act["mod"] = ""
            name = self.get_step_name()
            if name: act["displayName"] = name
            self.sequence.append(act)
            self.update_listbox()
            self.kb_hotkey_key.delete(0, tk.END)

    def add_loop_start(self):
        try:
            count = int(self.loop_count.get())
            act = {"type": "loop_start", "count": count}
            self.sequence.append(act)
            self.update_listbox()
        except:
            messagebox.showerror("Error", "Loop count must be a number.", parent=self.root)

    def add_wait(self):
        try:
            seconds = float(self.wait_seconds.get())
            if seconds < 0: raise ValueError
        except ValueError:
            messagebox.showerror("Error", "Wait time must be a number of seconds, 0 or more.", parent=self.root)
            return
        act = {"type": "wait", "seconds": seconds}
        name = self.get_step_name()
        if name: act["displayName"] = name
        self.sequence.append(act)
        self.update_listbox()

    def add_if_start(self):
        t_type = "if_image" if self.if_type.get() == "Image Path" else "if_text"
        target = self.if_target.get().strip()
        if target:
            act = {"type": t_type, "target": target}
            self.sequence.append(act)
            self.update_listbox()

    def add_end_tag(self, tag_type):
        self.sequence.append({"type": tag_type})
        self.update_listbox()

    def update_listbox(self):
        self.listbox.delete(0, tk.END)
        indent_level = 0

        for i, act in enumerate(self.sequence, 1):
            t = act['type']
            prefix = "    " * indent_level

            if t in ['end_loop', 'end_if']:
                indent_level = max(0, indent_level - 1)
                prefix = "    " * indent_level

            if t == 'text':
                desc = f"TEXT ({act['action']}) -> '{act['target']}'"
            elif t == 'bulk_text':
                desc = f"BULK TEXT -> '{act['target']}'"
            elif t == 'image':
                desc = f"IMAGE ({act['action']}) -> {os.path.basename(act['target'])}"
            elif t == 'bulk_image':
                desc = f"BULK IMG -> {os.path.basename(act['target'])}"
            elif t == 'coords':
                desc = f"COORDS ({act['action']}) -> ({act['x']}, {act['y']})"
            elif t == 'bulk_coords':
                desc = f"BULK ROUTE -> [{len(act['coords'])} spots]"
            elif t == 'kb_type':
                desc = f"KEYBOARD -> Type '{act['target']}'"
            elif t == 'kb_press':
                desc = f"KEYBOARD -> Press [{act['target'].upper()}]"
            elif t == 'kb_hotkey':
                desc = f"HOTKEY -> {act.get('mod', '').upper()} + {act['target'].upper()}"
            elif t == 'loop_start':
                desc = f"🔁 LOOP START ({act['count']} times)"
            elif t == 'end_loop':
                desc = f"🔄 LOOP END"
            elif t == 'if_image':
                desc = f"❓ IF IMAGE EXISTS -> {os.path.basename(act['target'])}"
            elif t == 'if_text':
                desc = f"❓ IF TEXT EXISTS -> '{act['target']}'"
            elif t == 'end_if':
                desc = f"🛑 END IF"
            elif t == 'wait':
                desc = f"⏳ WAIT {act['seconds']:g} s"
            else:
                desc = f"UNKNOWN STEP TYPE '{t}'"

            if act.get('region'): desc += f" [ROI: {act['region']}]"

            name_str = f"[{act['displayName']}] " if act.get('displayName') else ""
            self.listbox.insert(tk.END, f"{i}. {prefix}{name_str}{desc}")

            if t in ['loop_start', 'if_image', 'if_text']:
                indent_level += 1

    # --- Execution Engine ---
    def status(self, message, color):
        self.root.after(0, lambda: self.status_label.config(text=message, foreground=color))

    def end_execution(self, message, color):
        self.status(message, color)
        self.root.after(0, self.root.deiconify)

    def start_execution(self):
        if not self.sequence: return
        self.root.iconify()
        self.status("Running script...", "blue")
        threading.Thread(target=self.run_sequence_thread, daemon=True).start()

    def _find_matching_end(self, start_pc, start_tag, end_tag):
        depth = 0
        for i in range(start_pc + 1, len(self.sequence)):
            t = self.sequence[i]['type']
            if t == start_tag:
                depth += 1
            elif t == end_tag:
                if depth == 0: return i
                depth -= 1
        return len(self.sequence)

    def _find_matching_start(self, end_pc, start_tag, end_tag):
        depth = 0
        for i in range(end_pc - 1, -1, -1):
            t = self.sequence[i]['type']
            if t == end_tag:
                depth += 1
            elif t == start_tag:
                if depth == 0: return i
                depth -= 1
        return 0

    def run_sequence_thread(self):
        ocr_steps = [i for i, a in enumerate(self.sequence) if a['type'] in OCR_STEP_TYPES]
        if ocr_steps and not find_tesseract():
            self.end_execution(f"Step {ocr_steps[0] + 1} reads the screen, but Tesseract OCR wasn't found. "
                               "Install it, or set tesseract_cmd at the top of Screen.py.", "red")
            return
        time.sleep(1.0)
        pc = 0
        loop_iterations = {}

        while pc < len(self.sequence):
            act = self.sequence[pc]
            t = act['type']
            success = True

            if t == 'loop_start':
                if pc not in loop_iterations: loop_iterations[pc] = int(act['count'])
                if loop_iterations[pc] <= 0:
                    del loop_iterations[pc]
                    pc = self._find_matching_end(pc, 'loop_start', 'end_loop')
            elif t == 'end_loop':
                start_pc = self._find_matching_start(pc, 'loop_start', 'end_loop')
                loop_iterations[start_pc] -= 1
                pc = start_pc - 1
            elif t in ['if_image', 'if_text']:
                condition_met = False
                if t == 'if_image':
                    try:
                        loc = pyautogui.locateOnScreen(self.resolve_image(act['target']), confidence=0.8)
                        condition_met = loc is not None
                    except:
                        pass
                else:
                    try:
                        ocr_text = pytesseract.image_to_string(self._ocr_screenshot())
                        condition_met = act['target'].lower() in ocr_text.lower()
                    except:
                        pass
                if not condition_met: pc = self._find_matching_end(pc, t, 'end_if')
            elif t == 'end_if':
                pass
            else:
                if t == 'text':
                    success = self._execute_text(act)
                elif t == 'bulk_text':
                    success = self._execute_bulk_text(act)
                elif t == 'image':
                    success = self._execute_image(act)
                elif t == 'bulk_image':
                    success = self._execute_bulk_image(act)
                elif t == 'coords':
                    success = self._execute_coords(act)
                elif t == 'bulk_coords':
                    success = self._execute_bulk_coords(act)
                elif t == 'kb_type':
                    success = self._execute_kb_type(act['target'])
                elif t == 'kb_press':
                    success = self._execute_kb_press(act['target'])
                elif t == 'kb_hotkey':
                    success = self._execute_kb_hotkey(act.get('mod', ''), act['target'])
                elif t == 'wait':
                    success = self._execute_wait(act)

                if not success:
                    self.end_execution(f"Failed at step {pc + 1}.", "red")
                    return
                time.sleep(0.5)
            pc += 1

        self.end_execution("Sequence completed successfully!", "green")

    def perform_mouse_action(self, x, y, action_type):
        pyautogui.moveTo(x, y, duration=0.2)
        if action_type == "Left Click":
            pyautogui.click()
        elif action_type == "Right Click":
            pyautogui.click(button='right')
        elif action_type == "Double Click":
            pyautogui.doubleClick()

    def _ocr_screenshot(self, region=None):
        """Screenshot (of region, if given) enlarged by OCR_SCALE for Tesseract.
        Divide OCR coordinates by OCR_SCALE to get back to screen pixels."""
        shot = pyautogui.screenshot(region=region) if region else pyautogui.screenshot()
        return shot.resize((shot.width * OCR_SCALE, shot.height * OCR_SCALE), Image.LANCZOS)

    def _execute_text(self, act):
        try:
            reg = act.get('region')
            screenshot = self._ocr_screenshot(reg)
            offset_x, offset_y = (reg[0], reg[1]) if reg else (0, 0)
            ocr_data = pytesseract.image_to_data(screenshot, output_type=Output.DICT)
            for i in range(len(ocr_data['text'])):
                if act['target'].lower() == ocr_data['text'][i].strip().lower() and int(ocr_data['conf'][i]) > 50:
                    x, y, w, h = (ocr_data[k][i] / OCR_SCALE for k in ('left', 'top', 'width', 'height'))
                    self.perform_mouse_action(offset_x + x + (w / 2), offset_y + y + (h / 2), act['action'])
                    return True
            return False
        except:
            return False

    def _execute_image(self, act):
        try:
            reg = act.get('region')
            location = pyautogui.locateCenterOnScreen(self.resolve_image(act['target']), confidence=0.8, region=reg)
            if location:
                self.perform_mouse_action(location.x, location.y, act['action'])
                return True
            return False
        except:
            return False

    def _execute_coords(self, act):
        try:
            self.perform_mouse_action(act['x'], act['y'], act['action'])
            return True
        except:
            return False

    def _execute_bulk_text(self, act):
        try:
            reg = act.get('region')
            screenshot = self._ocr_screenshot(reg)
            offset_x, offset_y = (reg[0], reg[1]) if reg else (0, 0)
            ocr_data = pytesseract.image_to_data(screenshot, output_type=Output.DICT)
            clicks = 0
            for i in range(len(ocr_data['text'])):
                if act['target'].lower() == ocr_data['text'][i].strip().lower() and int(ocr_data['conf'][i]) > 50:
                    x, y, w, h = (ocr_data[k][i] / OCR_SCALE for k in ('left', 'top', 'width', 'height'))
                    self.perform_mouse_action(offset_x + x + (w / 2), offset_y + y + (h / 2), act['action'])
                    time.sleep(0.2)
                    clicks += 1
            return clicks > 0
        except:
            return False

    def _execute_bulk_image(self, act):
        try:
            reg = act.get('region')
            locations = pyautogui.locateAllOnScreen(self.resolve_image(act['target']), confidence=0.8, region=reg)
            clicks = 0
            for loc in locations:
                center_x, center_y = pyautogui.center(loc)
                self.perform_mouse_action(center_x, center_y, act['action'])
                time.sleep(0.2)
                clicks += 1
            return clicks > 0
        except:
            return False

    def _execute_bulk_coords(self, act):
        try:
            for x, y in act['coords']:
                self.perform_mouse_action(x, y, act['action'])
                time.sleep(0.2)
            return True
        except:
            return False

    def _execute_wait(self, act):
        try:
            time.sleep(max(0.0, float(act['seconds'])))
            return True
        except (KeyError, TypeError, ValueError):
            return False

    def _execute_kb_type(self, text):
        try:
            pyautogui.write(text, interval=0.05)
            return True
        except:
            return False

    def _execute_kb_press(self, key):
        try:
            pyautogui.press(key)
            return True
        except:
            return False

    def _execute_kb_hotkey(self, mod, key):
        try:
            if mod and mod != "none":
                pyautogui.hotkey(mod, key)
            else:
                pyautogui.press(key)
            return True
        except:
            return False


if __name__ == "__main__":
    root = tk.Tk()
    app = MacroRecorderApp(root)
    root.mainloop()