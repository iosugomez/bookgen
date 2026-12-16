from __future__ import annotations

import queue
import re
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .errors import BookgenError
from .service import GenerateOptions, project_root
from .util import slugify

COVER_GENERATED = "Generated automatically"
COVER_FIRST_PAGE = "First page of the file (not included in text)"
COVER_NONE = "No cover"


class PlaceholderEntry(ttk.Entry):
    def __init__(self, master, placeholder: str = "", **kwargs):
        self.var = tk.StringVar()
        super().__init__(master, textvariable=self.var, **kwargs)
        self.placeholder = placeholder
        self._is_placeholder = False
        self.bind("<FocusIn>", self._focus_in)
        self.bind("<FocusOut>", self._focus_out)
        if placeholder:
            self._show_placeholder()

    def _show_placeholder(self) -> None:
        self.var.set(self.placeholder)
        self._is_placeholder = True
        self.configure(style="Placeholder.TEntry")

    def _focus_in(self, _event=None) -> None:
        if self._is_placeholder:
            self.var.set("")
            self._is_placeholder = False
            self.configure(style="TEntry")

    def _focus_out(self, _event=None) -> None:
        if not self.var.get().strip() and self.placeholder:
            self._show_placeholder()

    def get_value(self) -> str:
        if self._is_placeholder:
            return ""
        return self.var.get().strip()

    def set_value(self, value: str) -> None:
        self._is_placeholder = False
        self.configure(style="TEntry")
        self.var.set(value)


class BookgenApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Bookgen — Convert scans to EPUB")
        self.root.geometry("820x820")
        self.root.minsize(720, 700)

        self.queue: queue.Queue = queue.Queue()
        self.worker: threading.Thread | None = None
        self.last_output_dir: Path | None = None

        self.source_type = tk.StringVar(value="pdf")
        self.source_path = tk.StringVar()
        self.pdf_dpi = tk.StringVar(value="300")
        self.split_vertical = tk.BooleanVar(value=False)
        self.language = tk.StringVar(value="es")
        self.ocr_language = tk.StringVar(value="spa")
        self.mode_label = tk.StringVar(value="Play")
        self.cover_mode = tk.StringVar(value=COVER_GENERATED)
        self.overwrite = tk.BooleanVar(value=False)
        self.output_dir = tk.StringVar(value=str(project_root()))
        self.status = tk.StringVar(value="Ready.")

        self._configure_style()
        self._build_ui()
        self._on_source_change()

    def _configure_style(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Placeholder.TEntry", foreground="#777777")
        style.configure("Accent.TButton", font=("TkDefaultFont", 11, "bold"))
        style.configure("Title.TLabel", font=("TkDefaultFont", 16, "bold"))

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=14)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(4, weight=1)

        header = ttk.Frame(outer)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ttk.Label(header, text="Bookgen", style="Title.TLabel").pack(side="left")
        ttk.Label(
            header,
            text="Images or PDF → OCR → Markdown → EPUB",
        ).pack(side="left", padx=(12, 0), pady=(4, 0))

        ttk.Label(
            header,
            text="Fully generated with AI",
            foreground="#666666",
        ).pack(side="right", pady=(5, 0))

        # Input
        source_box = ttk.LabelFrame(outer, text="Input", padding=10)
        source_box.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        source_box.columnconfigure(1, weight=1)

        radios = ttk.Frame(source_box)
        radios.grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
        ttk.Radiobutton(
            radios,
            text="PDF file",
            value="pdf",
            variable=self.source_type,
            command=self._on_source_change,
        ).pack(side="left", padx=(0, 16))
        ttk.Radiobutton(
            radios,
            text="Image directory",
            value="images",
            variable=self.source_type,
            command=self._on_source_change,
        ).pack(side="left")

        ttk.Label(source_box, text="Path:").grid(row=1, column=0, sticky="w")
        ttk.Entry(source_box, textvariable=self.source_path).grid(
            row=1, column=1, sticky="ew", padx=8
        )
        self.source_button = ttk.Button(
            source_box, text="Choose PDF...", command=self._choose_source
        )
        self.source_button.grid(row=1, column=2, sticky="e")

        self.pdf_options = ttk.Frame(source_box)
        self.pdf_options.grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Label(self.pdf_options, text="OCR resolution (DPI):").pack(side="left")
        ttk.Entry(
            self.pdf_options, textvariable=self.pdf_dpi, width=8
        ).pack(side="left", padx=(6, 0))

        self.image_options = ttk.Frame(source_box)
        self.image_options.grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Checkbutton(
            self.image_options,
            text="Split each sheet into two pages (vertical half)",
            variable=self.split_vertical,
        ).pack(side="left")

        # Book data
        data_box = ttk.LabelFrame(outer, text="Book data", padding=10)
        data_box.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        data_box.columnconfigure(1, weight=1)

        self.title_entry = PlaceholderEntry(data_box, placeholder="e.g.: My book")
        self.author_entry = PlaceholderEntry(data_box, placeholder="e.g.: Author Name")
        self.subtitle_entry = PlaceholderEntry(
            data_box, placeholder="e.g.: A novel"
        )
        self.cast_entry = PlaceholderEntry(
            data_box, placeholder="e.g.: ANA, LOUIS, IVAN (play only)"
        )

        ttk.Label(data_box, text="Title *").grid(row=0, column=0, sticky="w", pady=3)
        self.title_entry.grid(row=0, column=1, columnspan=3, sticky="ew", padx=(8, 0), pady=3)
        ttk.Label(data_box, text="Author").grid(row=1, column=0, sticky="w", pady=3)
        self.author_entry.grid(row=1, column=1, columnspan=3, sticky="ew", padx=(8, 0), pady=3)
        ttk.Label(data_box, text="Subtitle").grid(row=2, column=0, sticky="w", pady=3)
        self.subtitle_entry.grid(row=2, column=1, columnspan=3, sticky="ew", padx=(8, 0), pady=3)

        ttk.Label(data_box, text="Language").grid(row=3, column=0, sticky="w", pady=3)
        lang_frame = ttk.Frame(data_box)
        lang_frame.grid(row=3, column=1, sticky="w", padx=(8, 0), pady=3)
        ttk.Combobox(
            lang_frame,
            textvariable=self.language,
            values=["es", "en", "fr", "de", "it", "pt"],
            width=6,
        ).pack(side="left")
        ttk.Label(lang_frame, text="Mode").pack(side="left", padx=(18, 4))
        ttk.Combobox(
            lang_frame,
            textvariable=self.mode_label,
            values=["Play", "Prose"],
            width=8,
            state="readonly",
        ).pack(side="left")
        ttk.Label(lang_frame, text="OCR").pack(side="left", padx=(18, 4))
        ttk.Combobox(
            lang_frame,
            textvariable=self.ocr_language,
            values=["spa", "eng", "fra", "deu", "ita", "por"],
            width=6,
        ).pack(side="left")

        ttk.Label(data_box, text="Cast").grid(row=4, column=0, sticky="w", pady=3)
        self.cast_entry.grid(row=4, column=1, columnspan=3, sticky="ew", padx=(8, 0), pady=3)

        # Output
        output_box = ttk.LabelFrame(outer, text="Output", padding=10)
        output_box.grid(row=3, column=0, sticky="ew", pady=(0, 10))
        output_box.columnconfigure(1, weight=1)

        ttk.Label(output_box, text="Output folder:").grid(row=0, column=0, sticky="w")
        ttk.Entry(output_box, textvariable=self.output_dir).grid(
            row=0, column=1, sticky="ew", padx=8
        )
        ttk.Button(
            output_box, text="Choose folder...", command=self._choose_output
        ).grid(row=0, column=2, sticky="e")

        options = ttk.Frame(output_box)
        options.grid(row=1, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Label(options, text="Cover:").pack(side="left")
        ttk.Combobox(
            options,
            textvariable=self.cover_mode,
            values=[COVER_GENERATED, COVER_FIRST_PAGE, COVER_NONE],
            width=42,
            state="readonly",
        ).pack(side="left", padx=(6, 18))
        ttk.Checkbutton(
            options, text="Overwrite if exists", variable=self.overwrite
        ).pack(side="left")

        actions = ttk.Frame(outer)
        actions.grid(row=5, column=0, sticky="ew", pady=(4, 10))
        actions.columnconfigure(0, weight=1)
        self.generate_button = ttk.Button(
            actions,
            text="Generate EPUB",
            style="Accent.TButton",
            command=self._on_generate,
        )
        self.generate_button.grid(row=0, column=0, sticky="ew")
        self.open_button = ttk.Button(
            actions,
            text="Open folder",
            command=self._open_output,
            state="disabled",
        )
        self.open_button.grid(row=0, column=1, padx=(8, 0))

        # Status and log
        status_frame = ttk.Frame(outer)
        status_frame.grid(row=6, column=0, sticky="ew")
        status_frame.columnconfigure(0, weight=1)
        ttk.Label(status_frame, textvariable=self.status).grid(row=0, column=0, sticky="w")
        self.progress = ttk.Progressbar(
            status_frame, mode="indeterminate", length=140
        )
        self.progress.grid(row=0, column=1, sticky="e")

        log_box = ttk.LabelFrame(outer, text="Log", padding=6)
        log_box.grid(row=4, column=0, sticky="nsew", pady=(4, 8))
        log_box.columnconfigure(0, weight=1)
        log_box.rowconfigure(0, weight=1)
        self.log_text = tk.Text(
            log_box, height=10, wrap="word", state="disabled",
            relief="flat", background="#fafafa",
        )
        scroll = ttk.Scrollbar(log_box, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scroll.set)
        self.log_text.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")

    def _on_source_change(self) -> None:
        current_path = Path(self.source_path.get().strip()) if self.source_path.get().strip() else None
        if current_path is not None:
            if self.source_type.get() == "pdf" and not current_path.is_file():
                self.source_path.set("")
            elif self.source_type.get() == "images" and not current_path.is_dir():
                self.source_path.set("")
        if self.source_type.get() == "pdf":
            self.source_button.configure(text="Choose PDF...")
            self.pdf_options.grid()
            self.image_options.grid_remove()
        else:
            self.source_button.configure(text="Choose folder...")
            self.image_options.grid()
            self.pdf_options.grid_remove()

    def _choose_source(self) -> None:
        if self.source_type.get() == "pdf":
            selected = filedialog.askopenfilename(
                title="Choose PDF file",
                initialdir=str(project_root()),
                filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")],
            )
        else:
            selected = filedialog.askdirectory(
                title="Choose image directory",
                initialdir=str(project_root()),
            )
        if selected:
            self.source_path.set(selected)
            if not self.title_entry.get_value():
                self.title_entry.set_value(Path(selected).stem)

    def _choose_output(self) -> None:
        current = Path(self.output_dir.get().strip() or project_root())
        initial = current if current.exists() else project_root()
        selected = filedialog.askdirectory(
            title="Choose output folder", initialdir=str(initial)
        )
        if selected:
            self.output_dir.set(selected)

    def _open_output(self) -> None:
        if self.last_output_dir and self.last_output_dir.exists():
            try:
                subprocess.Popen(["xdg-open", str(self.last_output_dir)])
            except OSError as exc:
                messagebox.showerror("Error", f"Could not open folder: {exc}")

    def _log(self, message: str) -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert("end", message + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _collect_options(self) -> GenerateOptions | None:
        title = self.title_entry.get_value()
        if not title:
            messagebox.showwarning("Missing title", "Enter the book title.")
            self.title_entry.focus_set()
            return None
        source = self.source_path.get().strip()
        if not source:
            messagebox.showwarning("Missing input", "Choose a PDF or an image directory.")
            return None
        source_path = Path(source).expanduser()
        if self.source_type.get() == "pdf" and not source_path.is_file():
            messagebox.showerror("Invalid input", f"PDF file does not exist:\n{source_path}")
            return None
        if self.source_type.get() == "images" and not source_path.is_dir():
            messagebox.showerror(
                "Invalid input", f"Image directory does not exist:\n{source_path}"
            )
            return None
        output_text = self.output_dir.get().strip()
        if not output_text:
            messagebox.showwarning("Missing output", "Choose an output folder.")
            return None
        try:
            dpi = int(self.pdf_dpi.get().strip())
            if dpi <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid DPI", "Resolution must be a positive integer.")
            return None
        cast = [
            item.strip()
            for item in re.split(r"[,;\n]+", self.cast_entry.get_value())
            if item.strip()
        ]
        mode = "play" if self.mode_label.get() == "Play" else "prose"
        cover_mode = self.cover_mode.get()
        return GenerateOptions(
            source_type=self.source_type.get(),
            source_path=source_path,
            output_dir=Path(output_text).expanduser(),
            title=title,
            author=self.author_entry.get_value(),
            subtitle=self.subtitle_entry.get_value(),
            language=self.language.get().strip() or "es",
            mode=mode,
            cast=cast,
            split_vertical=bool(self.split_vertical.get()),
            ocr_language=self.ocr_language.get().strip() or "spa",
            dpi=dpi,
            cover=cover_mode != COVER_NONE,
            cover_source="first_page" if cover_mode == COVER_FIRST_PAGE else "generated",
            overwrite=bool(self.overwrite.get()),
        )

    def _on_generate(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        options = self._collect_options()
        if options is None:
            return

        book_id = slugify(options.title)
        target_epub = options.output_dir / f"{book_id}.epub"
        target_md = options.output_dir / f"{book_id}.md"
        if not options.overwrite and (target_epub.exists() or target_md.exists()):
            overwrite = messagebox.askyesno(
                "Overwrite",
                f"Files already exist for \"{book_id}\" in:\n{options.output_dir}\n\n"
                "Do you want to overwrite them?",
            )
            if not overwrite:
                return
            options.overwrite = True

        self._clear_log()
        self._log(f"Title: {options.title}")
        self._log(f"Input: {options.source_type} — {options.source_path}")
        self._log(f"Output: {options.output_dir}")
        self._set_running(True)
        self.worker = threading.Thread(
            target=self._worker, args=(options,), daemon=True
        )
        self.worker.start()
        self.root.after(100, self._poll_queue)

    def _set_running(self, running: bool) -> None:
        if running:
            self.generate_button.configure(state="disabled")
            self.open_button.configure(state="disabled")
            self.status.set("Processing...")
            self.progress.start(12)
        else:
            self.generate_button.configure(state="normal")
            self.progress.stop()

    def _worker(self, options: GenerateOptions) -> None:
        try:
            from .service import generate_book

            result = generate_book(
                options, progress=lambda message: self.queue.put(("log", message))
            )
            self.queue.put(("done", result))
        except Exception as exc:  # shown in the interface
            self.queue.put(("error", str(exc)))

    def _poll_queue(self) -> None:
        try:
            while True:
                kind, payload = self.queue.get_nowait()
                if kind == "log":
                    self._log(str(payload))
                    self.status.set(str(payload))
                elif kind == "done":
                    self._set_running(False)
                    self._finish(payload)
                    return
                elif kind == "error":
                    self._set_running(False)
                    self._fail(str(payload))
                    return
        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)

    def _finish(self, result) -> None:
        self.last_output_dir = result.epub_path.parent
        self.open_button.configure(state="normal")
        for warning in result.warnings:
            self._log(f"Warning: {warning}")
        self.status.set("Ready: EPUB generated.")
        if result.warnings:
            message = (
                f"EPUB generated with {len(result.warnings)} warning(s):\n"
                f"{result.epub_path}\n\nCheck the log."
            )
            messagebox.showwarning("Done with warnings", message)
        else:
            message = f"EPUB generated:\n{result.epub_path}\n\nMarkdown:\n{result.markdown_path}"
            messagebox.showinfo("Done", message)

    def _fail(self, message: str) -> None:
        self._log(f"ERROR: {message}")
        self.status.set("Error.")
        messagebox.showerror("Error", message)


def main() -> int:
    root = tk.Tk()
    BookgenApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
