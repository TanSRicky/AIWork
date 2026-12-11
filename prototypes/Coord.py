import tkinter as tk
from tkinter import ttk
import pyautogui
import pytesseract
from pytesseract import Output
import time
import threading


# NOTE: If on Windows, update this path to your Tesseract installation
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

class ScreenScannerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Screen Text Clicker")
        self.root.geometry("350x180")
        self.root.attributes("-topmost", True)  # Keep window on top

        # --- UI Layout ---
        # Instruction Label
        self.label = ttk.Label(root, text="Enter text to find and click:", font=("Arial", 10))
        self.label.pack(pady=(15, 5))

        # Text Input Field
        self.text_entry = ttk.Entry(root, width=30, font=("Arial", 12))
        self.text_entry.pack(pady=5)

        # Search Button
        self.search_btn = ttk.Button(root, text="Search & Click", command=self.start_search)
        self.search_btn.pack(pady=10)

        # Status Label (Updates with success/failure messages)
        self.status_label = ttk.Label(root, text="Ready.", foreground="gray")
        self.status_label.pack(pady=5)

    def start_search(self):
        """Prepares the UI and starts the scan in a background thread."""
        target_text = self.text_entry.get().strip()

        if not target_text:
            self.status_label.config(text="Error: Please enter text first.", foreground="red")
            return

        self.status_label.config(text="Scanning...", foreground="blue")

        # Minimize the window so it doesn't block the screen
        self.root.iconify()

        # Run the actual scanning in a separate thread.
        # If we don't do this, the Tkinter UI will freeze while Tesseract is thinking.
        threading.Thread(target=self.scan_and_click, args=(target_text,), daemon=True).start()

    def scan_and_click(self, target_text):
        """The core logic for taking the screenshot and finding the text."""
        # Wait a moment for the window minimization animation to finish
        time.sleep(0.5)

        try:
            screenshot = pyautogui.screenshot()
            ocr_data = pytesseract.image_to_data(screenshot, output_type=Output.DICT)

            found = False
            for i in range(len(ocr_data['text'])):
                word_found = ocr_data['text'][i].strip()

                if target_text.lower() == word_found.lower():
                    confidence = int(ocr_data['conf'][i])
                    if confidence > 50:
                        x = ocr_data['left'][i]
                        y = ocr_data['top'][i]
                        width = ocr_data['width'][i]
                        height = ocr_data['height'][i]

                        center_x = x + (width / 2)
                        center_y = y + (height / 2)

                        pyautogui.moveTo(center_x, center_y, duration=0.3)
                        pyautogui.click()

                        found = True
                        # Schedule the success message to update on the main GUI thread
                        self.root.after(0, self.update_status, f"Clicked '{word_found}'!", "green")
                        break

            if not found:
                self.root.after(0, self.update_status, f"Could not find '{target_text}'.", "red")

        except Exception as e:
            self.root.after(0, self.update_status, f"Error: {str(e)}", "red")

        finally:
            # Restore the window when finished
            self.root.after(0, self.root.deiconify)

    def update_status(self, message, color):
        """Safely updates the status label from the main thread."""
        self.status_label.config(text=message, foreground=color)


# --- Run the App ---
if __name__ == "__main__":
    root = tk.Tk()
    app = ScreenScannerApp(root)
    root.mainloop()