import cv2
import sys
import os
import traceback
import threading
import argparse
from pathlib import Path
from datetime import datetime

# Configuração de Log
SCRIPT_DIR = Path(__file__).parent
LOG_FILE = SCRIPT_DIR / "debug_log.txt"

def log(message):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    formatted_msg = f"[{timestamp}] {message}"
    print(formatted_msg)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(formatted_msg + "\n")
    except Exception as e:
        print(f"Erro ao escrever log: {e}")

try:
    log("Importing libraries...")
    import customtkinter as ctk  # Biblioteca moderna
    from tkinter import filedialog, messagebox
    import windnd
    log("Libraries imported successfully.")
except Exception as e:
    log(f"CRITICAL: Failed to import libraries: {traceback.format_exc()}")
    sys.exit(1)

# Configuração do Tema Moderno
try:
    ctk.set_appearance_mode("Dark")
    ctk.set_default_color_theme("blue")
except Exception as e:
    log(f"WARNING: Failed to set theme: {e}")

# --- dHash Logic for Deduplication ---
def calculate_dhash(frame, crop_rect=None):
    """
    Calculates the 64-bit dHash of a frame.
    crop_rect: (x, y, w, h)
    """
    if crop_rect:
        x, y, w, h = crop_rect
        frame = frame[y:y+h, x:x+w]
    
    # Pre-processing: Grayscale, Blur, Resize to 9x8
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (3, 3), 0)
    resized = cv2.resize(blurred, (9, 8), interpolation=cv2.INTER_AREA)
    
    # Difference Calculation
    # Compare each pixel with its right neighbor
    diff = resized[:, 1:] > resized[:, :-1]
    
    # Convert boolean array to 64-bit integer
    hash_val = 0
    for bit in diff.flatten():
        hash_val = (hash_val << 1) | int(bit)
    return hash_val

def hamming_distance(hash1, hash2):
    """Calculates the number of differing bits between two 64-bit hashes."""
    return bin(hash1 ^ hash2).count('1')

def extract_frames_engine(video_path, output_ext=".png", frame_skip=1, selected_frames=None, progress_callback=None, finished_callback=None, stop_event=None, output_dir=None, use_dedup=False, threshold=10, crop_rect=None):
    """
    Extrai frames de um vídeo.
    
    Args:
        selected_frames: Lista de índices (1-based) dos frames a extrair. Se None, extrai todos (respeitando frame_skip).
    """
    video_path = Path(video_path)
    mode_desc = f"Seletivo ({len(selected_frames)} frames)" if selected_frames else f"Skip: cada {frame_skip} frame(s)"
    log(f"Iniciando engine para: {video_path} (Formato: {output_ext}, {mode_desc})")
    
    if not video_path.exists():
        log(f"ERRO: Arquivo não encontrado: {video_path}")
        if finished_callback: finished_callback(False, "Arquivo não encontrado")
        return

    # Criar pasta
    if not output_dir:
        output_dir = video_path.parent / f"{video_path.stem}_frames"
    else:
        output_dir = Path(output_dir)
        
    try:
        output_dir.mkdir(exist_ok=True, parents=True)
    except Exception as e:
        log(f"ERRO ao criar pasta: {e}")
        if finished_callback: finished_callback(False, f"Erro ao criar pasta: {e}")
        return

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        log("ERRO CRÍTICO: Não foi possível abrir o vídeo.")
        if finished_callback: finished_callback(False, "Falha ao abrir vídeo")
        return

    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    frame_count = 0  # Contador de frames lidos
    saved_count = 0  # Contador de frames salvos
    cancelled = False
    
    # Converter lista para set para busca O(1)
    selected_set = set(selected_frames) if selected_frames else None
    total_to_save = len(selected_frames) if selected_frames else total_frames // frame_skip
    last_saved_hash = None
    
    while True:
        if stop_event and stop_event.is_set():
            log("Processo cancelado pelo usuário.")
            cancelled = True
            break

        try:
            ret, frame = cap.read()
            if not ret:
                break

            frame_count += 1
            
            # Modo seletivo: verifica se frame está na lista
            if selected_set:
                if frame_count not in selected_set:
                    continue
            else:
                # Modo skip: pula frames não selecionados
                if frame_count % frame_skip != 0:
                    continue
                
            # Deduplication logic
            if use_dedup:
                current_hash = calculate_dhash(frame, crop_rect)
                if last_saved_hash is not None:
                    dist = hamming_distance(current_hash, last_saved_hash)
                    if dist < threshold:
                        continue
                last_saved_hash = current_hash

            saved_count += 1
            frame_name = f"Frame {saved_count}{output_ext}"
            output_path = output_dir / frame_name
            
            # Salvar com suporte a unicode
            try:
                success, buffer = cv2.imencode(output_ext, frame)
                if success:
                    with open(output_path, "wb") as f:
                        f.write(buffer)
                else:
                    log(f"Falha no imencode para {frame_name}")
            except Exception as e:
                log(f"Erro ao salvar frame {saved_count}: {e}")

            if progress_callback and total_to_save > 0:
                progress = saved_count / total_to_save
                progress_callback(progress, saved_count)
            elif saved_count % 50 == 0:
                print(f"Processado: {saved_count} frames", end='\r')

        except Exception as e:
            log(f"Erro no loop: {e}")
            break

    cap.release()
    log(f"Finalizado. {saved_count} frames extraídos em {output_dir}")
    status_msg = f"Concluído! {saved_count} frames salvos."
    if cancelled:
        status_msg = f"Cancelado! {saved_count} frames salvos."
        
    if finished_callback: finished_callback(True, status_msg)

# --- Utilitários para Thumbnails ---
from PIL import Image, ImageTk

def load_video_thumbnails(video_path, max_frames=500, thumb_size=(120, 80), sample_rate=1):
    """Carrega thumbnails do vídeo para exibição na galeria."""
    thumbnails = []
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return thumbnails, 0
    
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    frame_idx = 0
    
    while len(thumbnails) < max_frames:
        ret, frame = cap.read()
        if not ret:
            break
        frame_idx += 1
        
        if frame_idx % sample_rate != 0:
            continue
            
        # Converter BGR -> RGB e redimensionar
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(rgb)
        pil_img.thumbnail(thumb_size)
        thumbnails.append((frame_idx, pil_img))
    
    cap.release()
    return thumbnails, total

# --- Janela de Galeria ---
class GalleryWindow(ctk.CTkToplevel):
    def __init__(self, parent, video_path, output_ext=".png"):
        super().__init__(parent)
        self.title("Galeria de Frames")
        self.geometry("900x650")
        self.configure(fg_color="#050912")
        
        self.video_path = Path(video_path)
        self.output_ext = output_ext
        self.parent_app = parent
        
        # Estado de seleção
        self.selected_frames = set()
        self.all_frame_indices = []
        self.undo_stack = []
        self.thumbnails_data = []  # (frame_idx, pil_image, ctk_image, label_widget)
        
        # Cores
        self.c_bg = "#050912"
        self.c_card = "#111827"
        self.c_primary = "#2563eb"
        self.c_selected = "#22c55e"
        self.c_deselected = "#374151"
        self.c_text = "#ffffff"
        
        self.setup_ui()
        self.load_frames()
        
    def setup_ui(self):
        # Header
        header = ctk.CTkFrame(self, fg_color="transparent", height=50)
        header.pack(fill="x", padx=20, pady=10)
        
        ctk.CTkLabel(header, text="GALERIA DE FRAMES", font=("Roboto Medium", 14), text_color="#9ca3af").pack(side="left")
        
        self.lbl_count = ctk.CTkLabel(header, text="Carregando...", font=("Roboto", 12), text_color=self.c_primary)
        self.lbl_count.pack(side="right")
        
        # Preview Frame (grande)
        self.preview_frame = ctk.CTkFrame(self, fg_color=self.c_card, height=200, corner_radius=10)
        self.preview_frame.pack(fill="x", padx=20, pady=(0, 10))
        
        self.preview_label = ctk.CTkLabel(self.preview_frame, text="Preview", font=("Roboto", 11), text_color="#666")
        self.preview_label.pack(pady=50)
        
        # Slider de navegação
        slider_frame = ctk.CTkFrame(self, fg_color="transparent")
        slider_frame.pack(fill="x", padx=20, pady=(0, 10))
        
        self.preview_slider = ctk.CTkSlider(slider_frame, from_=1, to=100, command=self.on_slider_change, progress_color=self.c_primary)
        self.preview_slider.pack(fill="x", side="left", expand=True, padx=(0, 10))
        
        self.lbl_frame_num = ctk.CTkLabel(slider_frame, text="Frame 1", font=("Roboto", 11), text_color=self.c_text, width=80)
        self.lbl_frame_num.pack(side="right")
        
        # Grid de Thumbnails (scrollable)
        self.scroll_frame = ctk.CTkScrollableFrame(self, fg_color=self.c_bg, height=250)
        self.scroll_frame.pack(fill="both", expand=True, padx=20, pady=(0, 10))
        
        # Configurar grid columns
        for i in range(6):
            self.scroll_frame.grid_columnconfigure(i, weight=1)
        
        # Botões de ação
        actions = ctk.CTkFrame(self, fg_color="#0b101b", height=60)
        actions.pack(fill="x", side="bottom")
        
        btn_invert = ctk.CTkButton(actions, text="Inverter Seleção", fg_color="transparent", border_width=1, 
                                   border_color="#374151", command=self.invert_selection, width=120)
        btn_invert.pack(side="left", padx=20, pady=15)
        
        btn_undo = ctk.CTkButton(actions, text="↶ Desfazer", fg_color="transparent", border_width=1, 
                                 border_color="#374151", command=self.undo_action, width=100)
        btn_undo.pack(side="left", padx=5, pady=15)
        
        btn_select_all = ctk.CTkButton(actions, text="Selecionar Todos", fg_color="transparent", border_width=1, 
                                       border_color="#374151", command=self.select_all, width=120)
        btn_select_all.pack(side="left", padx=5, pady=15)
        
        self.btn_extract = ctk.CTkButton(actions, text="▶ Extrair Selecionados", fg_color=self.c_primary, 
                                         command=self.extract_selected, width=180, height=35)
        self.btn_extract.pack(side="right", padx=20, pady=15)
        
        # Bind Ctrl+Z
        self.bind("<Control-z>", lambda e: self.undo_action())
        
    def load_frames(self):
        """Carrega thumbnails em thread separada."""
        def _load():
            thumbs, total = load_video_thumbnails(self.video_path, max_frames=300, sample_rate=1)
            self.after(0, lambda: self._populate_grid(thumbs, total))
        
        threading.Thread(target=_load, daemon=True).start()
        
    def _populate_grid(self, thumbs, total):
        self.thumbnails_data = []
        self.all_frame_indices = [t[0] for t in thumbs]
        self.selected_frames = set(self.all_frame_indices)  # Todos selecionados por padrão
        
        self.preview_slider.configure(to=max(1, len(thumbs)))
        
        for i, (frame_idx, pil_img) in enumerate(thumbs):
            ctk_img = ctk.CTkImage(pil_img, size=pil_img.size)
            
            # Container para cada thumb
            container = ctk.CTkFrame(self.scroll_frame, fg_color=self.c_card, corner_radius=6, 
                                     border_width=2, border_color=self.c_selected)
            container.grid(row=i // 6, column=i % 6, padx=4, pady=4, sticky="nsew")
            
            lbl = ctk.CTkLabel(container, image=ctk_img, text="")
            lbl.pack(padx=2, pady=2)
            
            # Label do número
            num_lbl = ctk.CTkLabel(container, text=str(frame_idx), font=("Roboto", 9), text_color="#888")
            num_lbl.pack()
            
            # Bind click
            container.bind("<Button-1>", lambda e, idx=frame_idx, c=container: self.toggle_frame(idx, c))
            lbl.bind("<Button-1>", lambda e, idx=frame_idx, c=container: self.toggle_frame(idx, c))
            
            self.thumbnails_data.append((frame_idx, pil_img, ctk_img, container))
        
        self.update_count_label()
        if thumbs:
            self.show_preview(0)
            
    def toggle_frame(self, frame_idx, container):
        """Alterna seleção de um frame."""
        self.save_undo_state()
        
        if frame_idx in self.selected_frames:
            self.selected_frames.discard(frame_idx)
            container.configure(border_color=self.c_deselected)
        else:
            self.selected_frames.add(frame_idx)
            container.configure(border_color=self.c_selected)
        
        self.update_count_label()
        
    def save_undo_state(self):
        self.undo_stack.append(self.selected_frames.copy())
        if len(self.undo_stack) > 50:
            self.undo_stack.pop(0)
            
    def undo_action(self):
        if self.undo_stack:
            self.selected_frames = self.undo_stack.pop()
            self._refresh_selection_visuals()
            self.update_count_label()
            
    def _refresh_selection_visuals(self):
        for frame_idx, _, _, container in self.thumbnails_data:
            if frame_idx in self.selected_frames:
                container.configure(border_color=self.c_selected)
            else:
                container.configure(border_color=self.c_deselected)
                
    def invert_selection(self):
        self.save_undo_state()
        new_selection = set(self.all_frame_indices) - self.selected_frames
        self.selected_frames = new_selection
        self._refresh_selection_visuals()
        self.update_count_label()
        
    def select_all(self):
        self.save_undo_state()
        self.selected_frames = set(self.all_frame_indices)
        self._refresh_selection_visuals()
        self.update_count_label()
        
    def update_count_label(self):
        total = len(self.all_frame_indices)
        selected = len(self.selected_frames)
        self.lbl_count.configure(text=f"{selected}/{total} selecionados")
        
    def on_slider_change(self, value):
        idx = int(value) - 1
        if 0 <= idx < len(self.thumbnails_data):
            self.show_preview(idx)
            
    def show_preview(self, idx):
        if idx < len(self.thumbnails_data):
            frame_idx, pil_img, _, _ = self.thumbnails_data[idx]
            # Criar versão maior para preview mantendo proporção
            preview_img = pil_img.copy()
            # Usar thumbnail para manter aspect ratio (cabe em 320x180 sem distorcer)
            max_size = (320, 200)
            orig_w, orig_h = preview_img.size
            ratio = min(max_size[0] / orig_w, max_size[1] / orig_h)
            new_size = (int(orig_w * ratio), int(orig_h * ratio))
            preview_img = preview_img.resize(new_size, Image.Resampling.LANCZOS)
            ctk_preview = ctk.CTkImage(preview_img, size=new_size)
            self.preview_label.configure(image=ctk_preview, text="")
            self.preview_label._image = ctk_preview  # Manter referência
            self.lbl_frame_num.configure(text=f"Frame {frame_idx}")
            
    def extract_selected(self):
        if not self.selected_frames:
            return
            
        selected_list = sorted(list(self.selected_frames))
        self.destroy()
        
        # Iniciar extração seletiva
        def run_extraction():
            extract_frames_engine(
                self.video_path,
                output_ext=self.output_ext,
                selected_frames=selected_list,
                progress_callback=self.parent_app.update_progress,
                finished_callback=self.parent_app.extraction_finished,
                stop_event=self.parent_app.stop_event,
                output_dir=getattr(self.parent_app, 'output_dir', None),
                use_dedup=self.parent_app.dedup_var.get(),
                threshold=self.parent_app.thresh_var.get(),
                crop_rect=getattr(self.parent_app, 'crop_rect', None)
            )
        
        self.parent_app.btn_extract.configure(state="disabled", text="Extraindo...")
        self.parent_app.btn_cancel.configure(state="normal")
        self.parent_app.progress_bar.pack(pady=(5,0), fill="x")
        self.parent_app.lbl_status.configure(text=f"Extraindo {len(selected_list)} frames selecionados...")
        self.parent_app.stop_event.clear()
        
        threading.Thread(target=run_extraction, daemon=True).start()

# --- Nova Interface Moderna (v2.0 - Dark Navy Design) ---
class ExtractAppV2(ctk.CTk):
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

    def select_crop_area(self):
        """Placeholder for crop selection UI - could be improved with a secondary window."""
        messagebox.showinfo("Recorte", "Funcionalidade de recorte: o dHash será calculado em uma área central do vídeo (Central 50%) para ignorar bordas estáticas.")
        cap = cv2.VideoCapture(str(self.video_path))
        if cap.isOpened():
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            # Default crop: central 50%
            self.crop_rect = (w//4, h//4, w//2, h//2)
            cap.release()
            self.btn_crop.configure(text="✂ Recorte Ativo", fg_color=self.c_accent_green)
        else:
            self.crop_rect = None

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
        # We will configure the weight in the footer's section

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

        # 4.5. Deduplicação Inteligente (NOVO)
        ctk.CTkLabel(self, text="DEDUPLICAÇÃO INTELIGENTE (dHash)", font=("Roboto", 11, "bold"), text_color=self.c_text_sub).grid(row=8, column=0, sticky="w", padx=25, pady=(20, 10))
        
        self.dedup_frame = ctk.CTkFrame(self, fg_color=self.c_card, corner_radius=12, border_width=1, border_color=self.c_border)
        self.dedup_frame.grid(row=9, column=0, sticky="ew", padx=20, pady=(0, 10))
        
        dedup_inner = ctk.CTkFrame(self.dedup_frame, fg_color="transparent")
        dedup_inner.pack(fill="x", padx=15, pady=10)
        
        self.dedup_var = ctk.BooleanVar(value=False)
        self.sw_dedup = ctk.CTkSwitch(dedup_inner, text="Habilitar Filtro", variable=self.dedup_var, progress_color=self.c_primary, font=("Roboto", 12))
        self.sw_dedup.pack(side="left")
        
        self.btn_crop = ctk.CTkButton(dedup_inner, text="✂ Focar Centro", width=100, height=24, font=("Roboto", 11), fg_color="transparent", border_width=1, border_color=self.c_border, command=self.select_crop_area)
        self.btn_crop.pack(side="right")
        self.crop_rect = None

        thresh_inner = ctk.CTkFrame(self.dedup_frame, fg_color="transparent")
        thresh_inner.pack(fill="x", padx=15, pady=(0, 10))
        
        ctk.CTkLabel(thresh_inner, text="Sensibilidade:", font=("Roboto", 11), text_color=self.c_text_sub).pack(side="left")
        
        self.thresh_var = ctk.IntVar(value=10)
        self.thresh_slider = ctk.CTkSlider(thresh_inner, from_=1, to=64, variable=self.thresh_var, progress_color=self.c_primary, button_color=self.c_primary)
        self.thresh_slider.pack(side="left", padx=10, fill="x", expand=True)
        
        self.lbl_thresh = ctk.CTkLabel(thresh_inner, text="10", font=("Roboto Medium", 11), text_color=self.c_primary, width=30)
        self.lbl_thresh.pack(side="right")
        self.thresh_slider.configure(command=lambda v: self.lbl_thresh.configure(text=str(int(v))))

        # 5. Status
        self.status_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.status_frame.grid(row=10, column=0, sticky="ew", padx=30, pady=(5, 0))
        
        self.lbl_status = ctk.CTkLabel(self.status_frame, text="Pronto para iniciar.", font=("RobotoItalic", 11), text_color=self.c_text_sub)
        self.lbl_status.pack()
        
        self.progress_bar = ctk.CTkProgressBar(self.status_frame, height=3, progress_color=self.c_primary)
        self.progress_bar.set(0)
        
        # 6. Footer
        self.footer = ctk.CTkFrame(self, fg_color="#0b101b", height=80, corner_radius=0)
        self.footer.grid(row=11, column=0, sticky="ew", pady=(15,0))
        self.footer.grid_columnconfigure(0, weight=1)
        self.footer.grid_columnconfigure(1, weight=1)
        self.footer.grid_columnconfigure(2, weight=1)
        
        self.btn_cancel = ctk.CTkButton(self.footer, text="Cancelar", fg_color="transparent", hover_color=self.c_card_hover, text_color=self.c_text_sub, font=("Roboto Medium", 13), command=self.cancel_extraction, state="disabled", width=100)
        self.btn_cancel.grid(row=0, column=0, pady=20)
        
        self.btn_gallery = ctk.CTkButton(self.footer, text="🖼 Visualizar", fg_color="transparent", border_width=1, border_color="#374151", text_color=self.c_text_main, font=("Roboto Medium", 12), command=self.open_gallery, width=110, height=35)
        self.btn_gallery.grid(row=0, column=1, pady=20)
        
        self.btn_extract = ctk.CTkButton(self.footer, text="▶ Iniciar Extração", fg_color=self.c_primary, hover_color=self.c_primary_hover, text_color="white", font=("Roboto Medium", 13), height=40, width=180, corner_radius=8, command=self.start_extraction)
        self.btn_extract.grid(row=0, column=2, pady=20)
        
        # Ajustar grid rows para o novo layout
        for i in range(12):
            self.grid_rowconfigure(i, weight=0)
        self.grid_rowconfigure(10, weight=1) # Status expands
        self.geometry("450x880") # Aumentar altura um pouco mais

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
        use_dedup = self.dedup_var.get()
        threshold = self.thresh_var.get()
        crop = self.crop_rect
        
        t = threading.Thread(target=extract_frames_engine, args=(
            self.video_path, 
            ext, 
            skip,
            None,
            self.update_progress, 
            self.extraction_finished,
            self.stop_event,
            outdir,
            use_dedup,
            threshold,
            crop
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

class AutoProgressAppV2(ctk.CTk):
    def __init__(self, video_path, output_ext=".png"):
        super().__init__()
        self.title("Extraction in Progress")
        self.geometry("350x120")
        self.configure(fg_color="#050912")
        
        # Centralizar
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = (sw - 350) // 2
        y = (sh - 120) // 2
        self.geometry(f"+{x}+{y}")
        
        self.lbl_status = ctk.CTkLabel(self, text=f"Extraindo: {Path(video_path).name}", text_color="white")
        self.lbl_status.pack(pady=20)
        
        self.progress_bar = ctk.CTkProgressBar(self, progress_color="#2563eb")
        self.progress_bar.pack(fill="x", padx=30)
        self.progress_bar.set(0)

        # Iniciar automaticamente
        t = threading.Thread(target=extract_frames_engine, args=(
            video_path, 
            output_ext,
            1,  # frame_skip
            None,  # selected_frames
            self.update_progress, 
            self.extraction_finished,
            None  # stop_event
        ))
        t.start()

    def update_progress(self, pct, count):
        self.after(0, lambda: self._update_ui_progress(pct, count))

    def _update_ui_progress(self, pct, count):
        self.progress_bar.set(pct)

    def extraction_finished(self, success, message):
        self.after(0, lambda: self.destroy())


# --- Main ---
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Extrator de Frames v2.0")
    parser.add_argument("video_path", help="Caminho do arquivo de vídeo")
    parser.add_argument("--quick", action="store_true", help="Extração rápida com barra de progresso")
    parser.add_argument("--format", type=str, default=".png", help="Formato de saída (ex: .png ou .jpg)")
    parser.add_argument("--ui", action="store_true", help="Abrir Interface Gráfica Completa")
    
    # Tratamento para execução manual (drag & drop ou duplo clique sem argumentos)
    if len(sys.argv) < 2:
        # Se não tem argumentos, abre diálogo de arquivo para teste ou uso manual
        try:
            app = ctk.CTk()
            app.withdraw()
            filename = filedialog.askopenfilename(title="Select Video", filetypes=[("Video", "*.mp4 *.avi *.mov *.mkv")])
            if filename:
                app.destroy()
                gui = ExtractAppV2(filename)
                gui.mainloop()
            else:
                sys.exit(0)
        except Exception as e:
            log(f"Erro no startup manual: {e}")
            sys.exit(1)
        sys.exit(0)

    args = parser.parse_args()
    
    try:
        if args.quick:
            app = AutoProgressAppV2(args.video_path, output_ext=args.format)
            app.mainloop()
        else:
            # Modo UI: Interface Completa v2
            app = ExtractAppV2(args.video_path)
            app.mainloop()

    except Exception as e:
        log(f"Erro fatal: {traceback.format_exc()}")
