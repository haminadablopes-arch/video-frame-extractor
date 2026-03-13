import sys
with open('extractor.py', 'r', encoding='utf-8') as f:
    code = f.read()

# 1. Inject windnd
import_target = """import customtkinter as ctk  # Biblioteca moderna
    from tkinter import filedialog, messagebox"""
import_replacement = """import customtkinter as ctk  # Biblioteca moderna
    from tkinter import filedialog, messagebox
    import windnd"""
code = code.replace(import_target, import_replacement)

# 2. Update extract_frames_engine signature
engine_target_sig = """def extract_frames_engine(video_path, output_ext=".png", frame_skip=1, selected_frames=None, progress_callback=None, finished_callback=None, stop_event=None):"""
engine_replacement_sig = """def extract_frames_engine(video_path, output_ext=".png", frame_skip=1, selected_frames=None, progress_callback=None, finished_callback=None, stop_event=None, output_dir=None):"""
code = code.replace(engine_target_sig, engine_replacement_sig)

engine_target_body = """    # Criar pasta
    output_dir = video_path.parent / f"{video_path.stem}_frames"
    try:
        output_dir.mkdir(exist_ok=True)"""
engine_replacement_body = """    # Criar pasta
    if not output_dir:
        output_dir = video_path.parent / f"{video_path.stem}_frames"
    else:
        output_dir = Path(output_dir)
        
    try:
        output_dir.mkdir(exist_ok=True, parents=True)"""
code = code.replace(engine_target_body, engine_replacement_body)

# 3. Update GalleryWindow to respect output_dir
gallery_target = """        # Iniciar extração seletiva
        def run_extraction():
            extract_frames_engine(
                self.video_path,
                output_ext=self.output_ext,
                selected_frames=selected_list,
                progress_callback=self.parent_app.update_progress,
                finished_callback=self.parent_app.extraction_finished,
                stop_event=self.parent_app.stop_event
            )"""
gallery_replacement = """        # Iniciar extração seletiva
        def run_extraction():
            extract_frames_engine(
                self.video_path,
                output_ext=self.output_ext,
                selected_frames=selected_list,
                progress_callback=self.parent_app.update_progress,
                finished_callback=self.parent_app.extraction_finished,
                stop_event=self.parent_app.stop_event,
                output_dir=getattr(self.parent_app, 'output_dir', None)
            )"""
code = code.replace(gallery_target, gallery_replacement)

# 4. Overhaul ExtractAppV2
app_target_start = "class ExtractAppV2(ctk.CTk):\n    def __init__(self, video_path):"
app_target_end = "class AutoProgressAppV2"
app_body = code[code.find(app_target_start):code.find(app_target_end)]

new_app_body = """class ExtractAppV2(ctk.CTk):
    def __init__(self, video_path):
        super().__init__()
        
        self.stop_event = threading.Event()
        
        # Cores (Dark Navy Palette)
        self.c_bg = "#050912"         # Fundo Principal
        self.c_card = "#111827"       # Fundo dos Cards
        self.c_card_hover = "#1f2937" # Hover do Card
        self.c_primary = "#2563eb"    # Azul Vibrante (Botões)
        self.c_primary_hover = "#1d4ed8"
        self.c_text_main = "#ffffff"
        self.c_text_sub = "#9ca3af"   # Cinza claro
        self.c_border = "#1f2937"     # Bordas sutis
        self.c_accent_green = "#4ade80" # Status online/ok
        self.c_error = "#ef4444"

        self.setup_ui()
        self.load_video(video_path)
        
        try:
            windnd.hook_dropfiles(self, func=self.on_drop)
        except Exception as e:
            log(f"Drag and drop hook failed: {e}")

    def load_video(self, path):
        self.video_path = Path(path)
        self.output_dir = self.video_path.parent / f"{self.video_path.stem}_frames"
        
        cap = cv2.VideoCapture(str(self.video_path))
        if cap.isOpened():
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            fps = cap.get(cv2.CAP_PROP_FPS)
            if fps > 0:
                duration = total_frames / fps
                mins = int(duration // 60)
                secs = int(duration % 60)
                duration_str = f"{mins}:{secs:02d}"
            else:
                duration_str = "N/A"
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            res_str = f"{width}x{height}"
            
            cap.set(cv2.CAP_PROP_POS_FRAMES, min(30, max(0, total_frames-1)))
            ret, frame = cap.read()
            if not ret:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ret, frame = cap.read()
                
            if ret:
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                pil_img = Image.fromarray(rgb)
                pil_img.thumbnail((80, 80), Image.Resampling.LANCZOS)
                self.thumb_img = ctk.CTkImage(pil_img, size=pil_img.size)
            else:
                self.thumb_img = None
            cap.release()
        else:
            total_frames = 0
            duration_str = "N/A"
            res_str = "N/A"
            self.thumb_img = None

        filename = self.video_path.name
        if len(filename) > 25: filename = filename[:22] + "..."
        self.lbl_filename.configure(text=filename)
        
        try:
            size_mb = self.video_path.stat().st_size / (1024 * 1024)
            size_str = f"{size_mb:.1f} MB"
        except:
            size_str = "N/A"
            
        subtext = f"{size_str} • {duration_str} • {res_str} • {total_frames} frames"
        self.lbl_fileinfo.configure(text=subtext)
        
        if self.thumb_img:
            self.lbl_icon.configure(image=self.thumb_img, text="")
        else:
            self.lbl_icon.configure(image="", text="▶")

        self.lbl_outdir.configure(text=str(self.output_dir))

    def on_drop(self, files):
        if files:
            path = files[0]
            if isinstance(path, bytes):
                try: path = path.decode('utf-8')
                except: path = path.decode('mbcs')
            self.load_video(path)

    def change_outdir(self):
        new_dir = filedialog.askdirectory(title="Selecione a Pasta de Destino", initialdir=self.output_dir)
        if new_dir:
            self.output_dir = Path(new_dir)
            self.lbl_outdir.configure(text=str(self.output_dir))

    def setup_ui(self):
        self.title("Framey")
        self.geometry("450x700")
        self.resizable(False, False)
        self.configure(fg_color=self.c_bg)
        
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(8, weight=1)

        # 1. Header
        self.header = ctk.CTkFrame(self, fg_color="transparent", height=40)
        self.header.grid(row=0, column=0, sticky="ew", padx=20, pady=(15, 20))
        ctk.CTkLabel(self.header, text="FRAMEY", font=("Roboto Medium", 13), text_color=self.c_text_sub).pack(side="left")
        
        # 2. Arquivo de Entrada
        ctk.CTkLabel(self, text="ARQUIVO DE ENTRADA (Arraste e Solte)", font=("Roboto", 11, "bold"), text_color=self.c_text_sub).grid(row=1, column=0, sticky="w", padx=25, pady=(0, 10))
        
        self.file_card = ctk.CTkFrame(self, fg_color=self.c_card, corner_radius=12, border_width=1, border_color=self.c_border)
        self.file_card.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 15))
        
        self.icon_frame = ctk.CTkFrame(self.file_card, fg_color="#1e293b", width=80, height=80, corner_radius=8)
        self.icon_frame.pack(side="left", padx=15, pady=15)
        self.icon_frame.pack_propagate(False)
        self.lbl_icon = ctk.CTkLabel(self.icon_frame, text="▶", text_color=self.c_primary, font=("Arial", 20))
        self.lbl_icon.place(relx=0.5, rely=0.5, anchor="center")
        
        info_frame = ctk.CTkFrame(self.file_card, fg_color="transparent")
        info_frame.pack(side="left", pady=15, fill="x", expand=True)
        
        self.lbl_filename = ctk.CTkLabel(info_frame, text="--", font=("Roboto Medium", 13), text_color=self.c_text_main)
        self.lbl_filename.pack(anchor="w")
        
        self.lbl_fileinfo = ctk.CTkLabel(info_frame, text="--", font=("Roboto", 11), text_color=self.c_text_sub)
        self.lbl_fileinfo.pack(anchor="w")
        
        ctk.CTkLabel(self.file_card, text="●", font=("Arial", 10), text_color=self.c_accent_green).pack(side="right", padx=15, anchor="n", pady=15)

        # 3. Formato de Saída e Destino
        ctk.CTkLabel(self, text="SAÍDA E DESTINO", font=("Roboto", 11, "bold"), text_color=self.c_text_sub).grid(row=3, column=0, sticky="w", padx=25, pady=(0, 10))
        
        outdir_frame = ctk.CTkFrame(self, fg_color=self.c_card, corner_radius=8, height=40)
        outdir_frame.grid(row=4, column=0, sticky="ew", padx=20, pady=(0, 10))
        outdir_frame.pack_propagate(False)
        
        self.lbl_outdir = ctk.CTkLabel(outdir_frame, text="...", font=("Roboto", 11), text_color=self.c_text_sub)
        self.lbl_outdir.pack(side="left", padx=15, fill="x", expand=True)
        
        btn_outdir = ctk.CTkButton(outdir_frame, text="Trocar...", width=70, height=26, font=("Roboto Medium", 11), fg_color=self.c_primary, hover_color=self.c_primary_hover, command=self.change_outdir)
        btn_outdir.pack(side="right", padx=10)

        self.formats_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.formats_frame.grid(row=5, column=0, sticky="new", padx=20)
        self.formats_frame.grid_columnconfigure(0, weight=1)
        self.formats_frame.grid_columnconfigure(1, weight=1)
        
        self.format_var = ctk.StringVar(value=".png")
        
        self.card_png = self.create_format_card(self.formats_frame, "PNG", "Melhor Qualidade", 0, ".png")
        self.card_jpg = self.create_format_card(self.formats_frame, "JPG", "Menor Tamanho", 1, ".jpg")
        
        self.update_selection(".png")

        # 4. Intervalo de Frames
        ctk.CTkLabel(self, text="INTERVALO DE FRAMES", font=("Roboto", 11, "bold"), text_color=self.c_text_sub).grid(row=6, column=0, sticky="w", padx=25, pady=(20, 10))
        
        self.skip_frame = ctk.CTkFrame(self, fg_color=self.c_card, corner_radius=12, border_width=1, border_color=self.c_border)
        self.skip_frame.grid(row=7, column=0, sticky="ew", padx=20, pady=(0, 10))
        
        self.skip_var = ctk.IntVar(value=1)
        skip_inner = ctk.CTkFrame(self.skip_frame, fg_color="transparent")
        skip_inner.pack(fill="x", padx=15, pady=15)
        
        ctk.CTkLabel(skip_inner, text="Extrair 1 a cada", font=("Roboto", 12), text_color=self.c_text_main).pack(side="left")
        
        self.skip_slider = ctk.CTkSlider(skip_inner, from_=1, to=10, number_of_steps=9, variable=self.skip_var, 
                                          command=self.update_skip_label, width=120,
                                          progress_color=self.c_primary, button_color=self.c_primary)
        self.skip_slider.pack(side="left", padx=15)
        
        self.lbl_skip_value = ctk.CTkLabel(skip_inner, text="Todos", font=("Roboto Medium", 12), text_color=self.c_primary)
        self.lbl_skip_value.pack(side="left")

        # 5. Status
        self.status_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.status_frame.grid(row=8, column=0, sticky="ew", padx=30, pady=(15, 0))
        
        self.lbl_status = ctk.CTkLabel(self.status_frame, text="Pronto para iniciar.", font=("RobotoItalic", 11), text_color=self.c_text_sub)
        self.lbl_status.pack()
        
        self.progress_bar = ctk.CTkProgressBar(self.status_frame, height=3, progress_color=self.c_primary)
        self.progress_bar.set(0)
        
        # 6. Footer
        self.footer = ctk.CTkFrame(self, fg_color="#0b101b", height=80, corner_radius=0)
        self.footer.grid(row=9, column=0, sticky="ew", pady=(15,0))
        self.footer.grid_columnconfigure(0, weight=1)
        self.footer.grid_columnconfigure(1, weight=1)
        self.footer.grid_columnconfigure(2, weight=1)
        
        self.btn_cancel = ctk.CTkButton(self.footer, text="Cancelar", fg_color="transparent", hover_color=self.c_card_hover, text_color=self.c_text_sub, font=("Roboto Medium", 13), command=self.cancel_extraction, state="disabled", width=100)
        self.btn_cancel.grid(row=0, column=0, pady=20)
        
        self.btn_gallery = ctk.CTkButton(self.footer, text="🖼 Visualizar", fg_color="transparent", border_width=1, border_color="#374151", text_color=self.c_text_main, font=("Roboto Medium", 12), command=self.open_gallery, width=110, height=35)
        self.btn_gallery.grid(row=0, column=1, pady=20)
        
        self.btn_extract = ctk.CTkButton(self.footer, text="▶ Iniciar Extração", fg_color=self.c_primary, hover_color=self.c_primary_hover, text_color="white", font=("Roboto Medium", 13), height=40, width=180, corner_radius=8, command=self.start_extraction)
        self.btn_extract.grid(row=0, column=2, pady=20)

    def create_format_card(self, parent, title, subtitle, col, value):
        f_card = ctk.CTkFrame(parent, fg_color=self.c_card, corner_radius=12, border_width=1, border_color=self.c_border)
        f_card.grid(row=0, column=col, sticky="ew", padx=5)
        f_card.bind("<Button-1>", lambda e, v=value: self.select_format(v))
        
        l_title = ctk.CTkLabel(f_card, text=title, font=("Roboto Medium", 16), text_color=self.c_text_main)
        l_title.pack(pady=(25, 5))
        l_title.bind("<Button-1>", lambda e, v=value: self.select_format(v))
        
        l_sub = ctk.CTkLabel(f_card, text=subtitle, font=("Roboto", 11), text_color=self.c_text_sub)
        l_sub.pack(pady=(0, 25))
        l_sub.bind("<Button-1>", lambda e, v=value: self.select_format(v))
        
        indicator = ctk.CTkLabel(f_card, text="●", text_color=self.c_bg, font=("Arial", 10)) 
        indicator.place(relx=0.9, rely=0.1, anchor="center")
        
        return {"frame": f_card, "indicator": indicator, "value": value}

    def select_format(self, value):
        self.format_var.set(value)
        self.update_selection(value)

    def update_selection(self, selected_value):
        for card in [self.card_png, self.card_jpg]:
            if card["value"] == selected_value:
                card["frame"].configure(border_color=self.c_primary, fg_color="#1e293b")
                card["indicator"].configure(text_color=self.c_primary)
            else:
                card["frame"].configure(border_color=self.c_border, fg_color=self.c_card)
                card["indicator"].configure(text_color=self.c_card)

    def update_skip_label(self, value):
        v = int(value)
        if v == 1:
            self.lbl_skip_value.configure(text="Todos")
        else:
            self.lbl_skip_value.configure(text=f"{v} frames")

    def open_gallery(self):
        ext = self.format_var.get()
        gallery = GalleryWindow(self, self.video_path, output_ext=ext)
        gallery.grab_set()

    def start_extraction(self):
        self.btn_extract.configure(state="disabled", text="Extraindo...")
        self.btn_cancel.configure(state="normal")
        self.progress_bar.pack(pady=(5,0), fill="x")
        self.lbl_status.configure(text="Inicializando...", text_color=self.c_text_main)
        self.stop_event.clear()
        
        ext = self.format_var.get()
        skip = self.skip_var.get()
        outdir = self.output_dir
        
        t = threading.Thread(target=extract_frames_engine, args=(
            self.video_path, 
            ext, 
            skip,
            None,
            self.update_progress, 
            self.extraction_finished,
            self.stop_event,
            outdir
        ))
        t.start()

    def cancel_extraction(self):
        self.stop_event.set()
        self.lbl_status.configure(text="Cancelando...", text_color=self.c_error)
        self.btn_cancel.configure(state="disabled")

    def update_progress(self, pct, count):
        self.after(0, lambda: self._update_ui_progress(pct, count))

    def _update_ui_progress(self, pct, count):
        self.progress_bar.set(pct)
        self.lbl_status.configure(text=f"Processando frame {count}...")

    def extraction_finished(self, success, message):
        self.after(0, lambda: self._finish_ui(success, message))

    def _finish_ui(self, success, message):
        self.btn_extract.configure(state="normal", text="Iniciar Extração")
        self.btn_cancel.configure(state="disabled")
        
        if success:
             self.lbl_status.configure(text=message, text_color=self.c_accent_green)
             self.progress_bar.set(1)
        else:
             self.lbl_status.configure(text=message, text_color=self.c_error)
             self.progress_bar.set(0)
\n"""

code = code.replace(app_body, new_app_body)

with open('extractor.py', 'w', encoding='utf-8') as f:
    f.write(code)
    print("extractor.py updated successfully!")
