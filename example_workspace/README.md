# Example workspace

Sample macros for `Screen.py` that run on any Windows PC. They drive Notepad and
find things by keyboard and OCR rather than fixed screen positions, so they
don't depend on your screen size.

## Try it

1. Install the requirements (`pip install -r requirements.txt`) and
   [Tesseract OCR](https://github.com/tesseract-ocr/tesseract), which examples 03
   and 04 need.
2. Run `python Screen.py`, choose **File > Change Workspace...**, and pick this
   `example_workspace` folder.
3. Double-click a sequence in the **Sequences** list, then press **RUN CURRENT**.
   Keep your hands off the mouse and keyboard while it runs.

Each example opens a new Notepad window. Close it afterwards without saving.

## The examples

| File | Shows |
|------|-------|
| `01 Hello Notepad.json` | Hotkeys, typing, key presses and waits |
| `02 Loop - repeat lines.json` | A loop that types 5 lines |
| `03 OCR - find and click a word.json` | Finds the word BANANA on screen with OCR, double-clicks it, and types APPLE over it |
| `04 IF - react to what is on screen.json` | IF blocks that run only when given text is visible: the first runs, the second doesn't |

`saved_steps_library.json` fills the **Steps** tab with reusable steps (open the
Run dialog, press Enter, wait, select all) that you can add to any sequence.

## Notes

- Image steps store their picture's path relative to the workspace, so you can
  copy a workspace folder to another PC. Image matching still depends on screen
  scale and theme, which is why these examples avoid it.
- If a step fails, the run stops and the status bar shows which step.
