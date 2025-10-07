# converter.py
import os
import subprocess
from docx2pdf import convert as docx_to_pdf_convert
from pdf2docx import Converter
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
import multiprocessing

# --- Funciones de Conversión Individual ---
# (Estas funciones no cambian, pero las incluimos para que el archivo esté completo)

def convert_word_to_pdf(input_path, output_path):
    """Convierte un archivo .docx a .pdf."""
    try:
        docx_to_pdf_convert(input_path, output_path)
        return True, None # (Éxito, Sin error)
    except Exception as e:
        return False, str(e) # (Fallo, Mensaje de error)

def convert_pdf_to_word(input_path, output_path):
    """Convierte un archivo .pdf a .docx."""
    try:
        cv = Converter(input_path)
        cv.convert(output_path, start=0, end=None)
        cv.close()
        return True, None
    except Exception as e:
        return False, str(e)

def convert_with_calibre(input_path, output_path):
    """Usa la herramienta de línea de comandos de Calibre para convertir archivos."""
    try:
        subprocess.run(
            ['ebook-convert', input_path, output_path],
            check=True,
            capture_output=True,
            text=True
        )
        return True, None
    except FileNotFoundError:
        # Este es un error del sistema, no de un archivo individual, lo relanzamos
        raise
    except subprocess.CalledProcessError as e:
        # Extraemos el error específico de la salida de Calibre
        return False, e.stderr.strip()

# --- Orquestador Principal ---

CONVERSION_MAP = {
    "Word (.docx) a PDF (.pdf)": {"func": convert_word_to_pdf, "ext_in": ".docx", "ext_out": ".pdf"},
    "PDF (.pdf) a Word (.docx)": {"func": convert_pdf_to_word, "ext_in": ".pdf", "ext_out": ".docx"},
    "EPUB (.epub) a PDF (.pdf)": {"func": convert_with_calibre, "ext_in": ".epub", "ext_out": ".pdf"},
    "PDF (.pdf) a EPUB (.epub)": {"func": convert_with_calibre, "ext_in": ".pdf", "ext_out": ".epub"},
}

def process_path(input_path, output_folder, conversion_type, progress_callback=None, error_callback=None, max_workers=None):
    """
    Procesa un archivo o una carpeta completa con procesamiento paralelo,
    notificando el progreso y los errores.
    """
    conversion_details = CONVERSION_MAP.get(conversion_type)
    if not conversion_details:
        print("Tipo de conversión no válido.")
        return 0

    ext_in = conversion_details["ext_in"]
    ext_out = conversion_details["ext_out"]
    conversion_function = conversion_details["func"]
    
    # Determinar número óptimo de workers
    if max_workers is None:
        cpu_count = multiprocessing.cpu_count()
        max_workers = min(cpu_count, 4)  # Máximo 4 hilos para evitar sobrecargar
    
    # 1. Recopilar archivos a convertir
    files_to_convert = []
    if os.path.isfile(input_path):
        if input_path.lower().endswith(ext_in):
            files_to_convert.append(input_path)
    elif os.path.isdir(input_path):
        for dirpath, _, filenames in os.walk(input_path):
            for filename in filenames:
                if filename.lower().endswith(ext_in):
                    files_to_convert.append(os.path.join(dirpath, filename))

    total_files = len(files_to_convert)
    if total_files == 0:
        return 0

    # 2. Preparar trabajos de conversión
    conversion_jobs = []
    for full_input_path in files_to_convert:
        # Construir rutas de salida
        if os.path.isfile(input_path):
            base_name = os.path.basename(full_input_path)
            file_name_without_ext = os.path.splitext(base_name)[0]
            output_path = os.path.join(output_folder, f"{file_name_without_ext}{ext_out}")
            os.makedirs(output_folder, exist_ok=True)
        else:
            relative_path = os.path.relpath(os.path.dirname(full_input_path), input_path)
            output_subfolder = os.path.join(output_folder, relative_path)
            os.makedirs(output_subfolder, exist_ok=True)
            
            base_name = os.path.basename(full_input_path)
            file_name_without_ext = os.path.splitext(base_name)[0]
            output_path = os.path.join(output_subfolder, f"{file_name_without_ext}{ext_out}")
        
        conversion_jobs.append((full_input_path, output_path, conversion_function))

    # 3. Procesamiento paralelo
    processed_count = 0
    progress_lock = threading.Lock()
    
    def convert_single_file(job):
        input_path, output_path, func = job
        try:
            success, error_message = func(input_path, output_path)
            return input_path, success, error_message
        except Exception as e:
            return input_path, False, str(e)

    # Usar ThreadPoolExecutor para procesamiento paralelo
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Enviar todos los trabajos
        future_to_job = {executor.submit(convert_single_file, job): job for job in conversion_jobs}
        
        # Procesar resultados conforme se completan
        for future in as_completed(future_to_job):
            input_path, success, error_message = future.result()
            
            with progress_lock:
                processed_count += 1
                
                if not success and error_callback:
                    error_callback(input_path, error_message)
                
                if progress_callback:
                    progress_callback(processed_count, total_files)
    
    return processed_count