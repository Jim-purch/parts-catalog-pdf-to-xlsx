import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

try:
    from converter_engine import DEFAULT_TEMPLATE_PATH, PDFConverterEngine
except ImportError:
    from tools.converter_engine import DEFAULT_TEMPLATE_PATH, PDFConverterEngine


class PDFToXLSXGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("PDF 转 XLSX 工具 (带图片提取)")
        self.root.geometry("700x610")
        self.root.configure(bg="#f0f0f0")

        self.pdf_files = []
        self.queue = queue.Queue()
        default_template = (
            DEFAULT_TEMPLATE_PATH if os.path.isfile(DEFAULT_TEMPLATE_PATH) else ""
        )
        self.template_path_var = tk.StringVar(value=default_template)
        self.engine = PDFConverterEngine(
            progress_callback=self.queue_progress,
            log_callback=self.queue_log,
            template_path=default_template or None,
        )

        self.setup_ui()
        self.check_queue()

    def setup_ui(self):
        # Header
        header_frame = tk.Frame(self.root, bg="#2c3e50", height=60)
        header_frame.pack(fill=tk.X)
        header_label = tk.Label(
            header_frame,
            text="PDF 零件目录转 Excel 工具",
            fg="white",
            bg="#2c3e50",
            font=("Arial", 16, "bold"),
        )
        header_label.pack(pady=15)

        # File Selection Frame
        selection_frame = tk.LabelFrame(self.root, text="文件选择", padx=10, pady=10)
        selection_frame.pack(fill=tk.X, padx=20, pady=10)

        self.btn_select_files = tk.Button(
            selection_frame,
            text="选择 PDF 文件",
            command=self.select_files,
            width=15,
        )
        self.btn_select_files.pack(side=tk.LEFT, padx=5)

        self.file_listbox = tk.Listbox(selection_frame, height=4, width=60)
        self.file_listbox.pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)

        # Template Configuration Frame
        template_frame = tk.LabelFrame(
            self.root, text="模板配置 (JSON)", padx=10, pady=10
        )
        template_frame.pack(fill=tk.X, padx=20, pady=5)

        tk.Label(template_frame, text="模板文件:").pack(side=tk.LEFT)
        self.entry_template = tk.Entry(
            template_frame, textvariable=self.template_path_var, width=50
        )
        self.entry_template.pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)

        self.btn_select_template = tk.Button(
            template_frame,
            text="选择模板",
            command=self.select_template,
        )
        self.btn_select_template.pack(side=tk.LEFT)

        # Output Selection Frame
        output_frame = tk.LabelFrame(self.root, text="输出设置", padx=10, pady=10)
        output_frame.pack(fill=tk.X, padx=20, pady=5)

        tk.Label(output_frame, text="项目目录:").pack(side=tk.LEFT)
        self.output_dir_var = tk.StringVar(value=os.getcwd())
        self.entry_output = tk.Entry(
            output_frame, textvariable=self.output_dir_var, width=50
        )
        self.entry_output.pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)

        self.btn_select_output = tk.Button(
            output_frame,
            text="浏览",
            command=self.select_output_dir,
        )
        self.btn_select_output.pack(side=tk.LEFT)

        # Progress Frame
        progress_frame = tk.Frame(self.root, padx=20, pady=10)
        progress_frame.pack(fill=tk.X)

        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(
            progress_frame,
            variable=self.progress_var,
            maximum=100,
        )
        self.progress_bar.pack(fill=tk.X, pady=5)

        # Log Frame
        log_frame = tk.LabelFrame(self.root, text="日志信息", padx=10, pady=10)
        log_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=5)

        self.log_text = tk.Text(log_frame, height=8, font=("Courier", 9))
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Scrollbar for log
        scrollbar = tk.Scrollbar(log_frame, command=self.log_text.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_text.config(yscrollcommand=scrollbar.set)

        # Action Button
        self.btn_start = tk.Button(
            self.root,
            text="开始转换",
            bg="#27ae60",
            fg="white",
            font=("Arial", 12, "bold"),
            command=self.start_conversion,
            height=2,
        )
        self.btn_start.pack(fill=tk.X, padx=20, pady=10)

    def select_files(self):
        files = filedialog.askopenfilenames(
            title="选择 PDF 文件",
            filetypes=[("PDF files", "*.pdf")],
        )
        if files:
            self.pdf_files = list(files)
            self.file_listbox.delete(0, tk.END)
            for f in self.pdf_files:
                self.file_listbox.insert(tk.END, os.path.basename(f))

            # Auto set output dir to the first file's dir if not set
            if (
                not self.output_dir_var.get()
                or self.output_dir_var.get() == os.getcwd()
            ):
                self.output_dir_var.set(os.path.dirname(self.pdf_files[0]))

    def select_template(self):
        initial_dir = (
            os.path.dirname(self.template_path_var.get())
            if self.template_path_var.get()
            else os.path.dirname(DEFAULT_TEMPLATE_PATH)
        )
        file_path = filedialog.askopenfilename(
            title="选择模板配置文件",
            initialdir=initial_dir if os.path.isdir(initial_dir) else os.getcwd(),
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
        )
        if file_path:
            self.template_path_var.set(file_path)

    def select_output_dir(self):
        dir_path = filedialog.askdirectory(title="选择输出目录")
        if dir_path:
            self.output_dir_var.set(dir_path)

    def queue_progress(self, value):
        self.queue.put(("progress", value))

    def queue_log(self, message):
        self.queue.put(("log", message))

    def check_queue(self):
        """Poll the queue periodically to update the GUI."""
        try:
            while True:
                task_type, value = self.queue.get_nowait()
                if task_type == "progress":
                    self.update_progress(value)
                elif task_type == "log":
                    self.update_log(value)
                elif task_type == "done":
                    self.on_conversion_finished(value)
                elif task_type == "error":
                    self.on_conversion_error(value)
        except queue.Empty:
            pass
        finally:
            self.root.after(100, self.check_queue)

    def update_progress(self, value):
        self.progress_var.set(value)

    def update_log(self, message):
        self.log_text.insert(tk.END, f"{message}\n")
        self.log_text.see(tk.END)

    def _set_controls_state(self, state):
        self.btn_start.config(state=state)
        self.btn_select_files.config(state=state)
        self.btn_select_template.config(state=state)
        self.btn_select_output.config(state=state)

    def start_conversion(self):
        if not self.pdf_files:
            messagebox.showwarning("警告", "请先选择 PDF 文件！")
            return

        output_dir = self.output_dir_var.get().strip()
        if not output_dir:
            messagebox.showwarning("警告", "请选择输出路径！")
            return

        template_path = self.template_path_var.get().strip() or None
        if template_path and not os.path.isfile(template_path):
            messagebox.showwarning("警告", f"模板文件不存在：\n{template_path}")
            return

        self._set_controls_state(tk.DISABLED)
        self.log_text.delete(1.0, tk.END)
        self.progress_var.set(0)

        output_xlsx = os.path.join(output_dir, "extracted_parts.xlsx")

        # Run conversion in a separate thread to keep UI responsive
        thread = threading.Thread(
            target=self.run_engine,
            args=(list(self.pdf_files), output_xlsx, template_path),
            daemon=True,
        )
        thread.start()

    def run_engine(self, pdf_files, output_path, template_path):
        try:
            self.engine = PDFConverterEngine(
                progress_callback=self.queue_progress,
                log_callback=self.queue_log,
                template_path=template_path,
            )
            self.engine.convert(pdf_files, output_path)
            self.queue.put(("done", output_path))
        except Exception as e:
            self.queue.put(("error", str(e)))

    def on_conversion_finished(self, output_path):
        messagebox.showinfo("完成", f"转换任务已完成！\n文件保存在: {output_path}")
        self._set_controls_state(tk.NORMAL)

    def on_conversion_error(self, error_msg):
        self.update_log(f"程序崩溃: {error_msg}")
        messagebox.showerror("错误", f"转换过程中出错: {error_msg}")
        self._set_controls_state(tk.NORMAL)


if __name__ == "__main__":
    root = tk.Tk()
    app = PDFToXLSXGUI(root)
    root.mainloop()
