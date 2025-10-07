# app.py
import customtkinter as ctk
from tkinterdnd2 import DND_FILES, TkinterDnD
from tkinter import filedialog, messagebox
import threading
import os
from converter import process_path, CONVERSION_MAP
from datetime import datetime

class App(TkinterDnD.Tk):
    def __init__(self):
        super().__init__()

        self.title("Conversor de Archivos Universal")
        self.geometry("600x450") # Un poco más alto para la barra de progreso
        ctk.set_appearance_mode("System")
        ctk.set_default_color_theme("blue")

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self.main_frame = ctk.CTkFrame(self)
        self.main_frame.grid(row=0, column=0, rowspan=2, padx=20, pady=20, sticky="nsew")
        self.main_frame.grid_columnconfigure(0, weight=1)
        self.main_frame.grid_rowconfigure(2, weight=1)
        
        self.title_label = ctk.CTkLabel(self.main_frame, text="Conversor de Archivos", font=ctk.CTkFont(size=20, weight="bold"))
        self.title_label.grid(row=0, column=0, columnspan=2, padx=20, pady=(20, 10))

        self.conversion_options = list(CONVERSION_MAP.keys())
        self.conversion_type_var = ctk.StringVar(value=self.conversion_options[0])
        self.conversion_menu = ctk.CTkOptionMenu(self.main_frame, values=self.conversion_options, variable=self.conversion_type_var)
        self.conversion_menu.grid(row=1, column=0, columnspan=2, padx=20, pady=10)

        self.drop_zone = ctk.CTkLabel(self.main_frame, text="Arrastra y suelta un archivo o carpeta aquí\no usa los botones para seleccionar", font=ctk.CTkFont(size=14), fg_color="gray20", corner_radius=10)
        self.drop_zone.grid(row=2, column=0, columnspan=2, padx=20, pady=10, sticky="nsew")

        self.drop_target_register(DND_FILES)
        self.dnd_bind('<<Drop>>', self.on_drop)
        self.drop_zone.drop_target_register(DND_FILES)
        self.drop_zone.dnd_bind('<<Drop>>', self.on_drop)

        # --- MEJORA 1: BARRA DE PROGRESO ---
        self.progress_bar = ctk.CTkProgressBar(self.main_frame, orientation="horizontal")
        self.progress_bar.set(0) # Inicia vacía
        self.progress_bar.grid(row=3, column=0, columnspan=2, padx=20, pady=(5,10), sticky="ew")

        self.button_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.button_frame.grid(row=4, column=0, columnspan=2, pady=(10, 20))
        self.button_frame.grid_columnconfigure((0, 1), weight=1)

        self.select_file_button = ctk.CTkButton(self.button_frame, text="Seleccionar Archivo", command=self.select_file)
        self.select_file_button.grid(row=0, column=0, padx=10)

        self.select_folder_button = ctk.CTkButton(self.button_frame, text="Seleccionar Carpeta", command=self.select_folder)
        self.select_folder_button.grid(row=0, column=1, padx=10)
        
        self.input_path = None
        self.conversion_errors = [] # MEJORA 2: Lista para guardar errores

    def on_drop(self, event):
        path = event.data.strip('{}')
        if os.path.exists(path):
            self.prepare_for_conversion(path)

    def select_file(self):
        ext_in = CONVERSION_MAP[self.conversion_type_var.get()]["ext_in"]
        filetypes = [(f"Archivos {ext_in}", f"*{ext_in}"), ("Todos los archivos", "*.*")]
        path = filedialog.askopenfilename(filetypes=filetypes)
        if path:
            self.prepare_for_conversion(path)

    def select_folder(self):
        path = filedialog.askdirectory()
        if path:
            self.prepare_for_conversion(path)
            
    def prepare_for_conversion(self, path):
        self.input_path = path
        self.drop_zone.configure(text=f"Seleccionado:\n{os.path.basename(path)}")
        self.start_conversion()

    def start_conversion(self):
        if not self.input_path:
            messagebox.showwarning("Advertencia", "Por favor, selecciona un archivo o carpeta primero.")
            return

        output_folder = filedialog.askdirectory(title="Selecciona la carpeta de destino")
        if not output_folder:
            return
        
        self.conversion_errors.clear() # Limpiar errores de la ejecución anterior
        self.progress_bar.set(0)
        self.lock_ui(True) # Bloquear UI durante la conversión

        # Usar threading para evitar bloquear la interfaz
        conversion_thread = threading.Thread(
            target=self.run_conversion,
            args=(self.input_path, output_folder, self.conversion_type_var.get()),
            daemon=True  # Hilo en modo daemon para que termine con la aplicación
        )
        conversion_thread.start()

    def run_conversion(self, input_path, output_folder, conversion_type):
        try:
            processed_count = process_path(
                input_path, 
                output_folder, 
                conversion_type,
                progress_callback=self.update_progress,
                error_callback=self.log_error
            )
            self.after(0, self.finish_conversion, processed_count) # Pass processed_count to finish_conversion
        except FileNotFoundError:
             messagebox.showerror("Error", "No se encontró 'ebook-convert'.\n\nAsegúrate de que Calibre esté instalado y que 'Añadir a PATH' estuviera marcado.")
             self.after(0, self.reset_ui)
        except Exception as e:
            messagebox.showerror("Error", f"Ocurrió un error inesperado:\n{e}")
            self.after(0, self.reset_ui)

    def update_progress(self, current, total):
        # Esta función se llama desde el hilo secundario
        progress_value = current / total
        # Usamos 'after' para asegurar que la actualización de la UI se ejecute en el hilo principal
        self.after(0, self.progress_bar.set, progress_value)

    def log_error(self, file_path, error_message):
        # Esta función se llama desde el hilo secundario
        self.conversion_errors.append((file_path, error_message))

    def finish_conversion(self, processed_count):
        """Se ejecuta al final, en el hilo principal, para mostrar resultados."""
        if processed_count == 0:
            messagebox.showinfo("Sin Archivos", "No se encontraron archivos para convertir.")
        elif not self.conversion_errors:
            messagebox.showinfo("Éxito", f"¡Conversión completada! Archivos procesados: {processed_count}")
        else:
            msg = (f"Conversión completada con {len(self.conversion_errors)} errores de un total de {processed_count} archivos.\n\n"
                   "¿Quieres guardar un registro de los errores?")
            if messagebox.askyesno("Conversión con Errores", msg):
                self.save_error_log()
        self.reset_ui()

    def save_error_log(self):
        """Guarda los errores en un archivo de texto."""
        log_path = filedialog.asksaveasfilename(
            defaultextension=".log",
            initialfile="conversion_errors.log",
            filetypes=[("Log Files", "*.log"), ("Text Files", "*.txt")]
        )
        if not log_path:
            return
        
        with open(log_path, 'w', encoding='utf-8') as f:
            f.write(f"Registro de errores de conversión - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("="*50 + "\n\n")
            for file, error in self.conversion_errors:
                f.write(f"Archivo: {file}\n")
                f.write(f"Error: {error}\n")
                f.write("-"*50 + "\n")
        messagebox.showinfo("Registro Guardado", f"El registro de errores ha sido guardado en:\n{log_path}")
        
    def lock_ui(self, locked):
        """Bloquea o desbloquea los controles para evitar acciones durante la conversión."""
        state = "disabled" if locked else "normal"
        self.conversion_menu.configure(state=state)
        self.select_file_button.configure(state=state)
        self.select_folder_button.configure(state=state)
        self.drop_zone.configure(text="Convirtiendo... por favor espera." if locked else "Arrastra y suelta un archivo o carpeta aquí\no usa los botones para seleccionar")

    def reset_ui(self):
        """Restaura la interfaz a su estado inicial."""
        self.lock_ui(False)
        self.input_path = None
        self.progress_bar.set(0)
        self.drop_zone.configure(text="Arrastra y suelta un archivo o carpeta aquí\no usa los botones para seleccionar")

if __name__ == "__main__":
    app = App()
    app.mainloop()