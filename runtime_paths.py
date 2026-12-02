import os
import sys
from pathlib import Path

APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent
BUNDLE_DIR = Path(getattr(sys, '_MEIPASS', APP_DIR))

def resource_path(name):
    external = APP_DIR / name
    return external if external.exists() else BUNDLE_DIR / name

def output_dir():
    if os.environ.get('ESTADIA_ERP_WEB') == '1':
        path = Path(os.getenv('WEBFILE_PATH', r'\\tsclient\WebFile'))
        if not path.is_dir():
            raise ValueError('A pasta WebFile não está disponível nesta sessão. Verifique o redirecionamento no ERP web.')
        return path
    path = APP_DIR / 'PLANILHAS_GERADAS'
    path.mkdir(exist_ok=True)
    return path
