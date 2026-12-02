import os
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

def registrar_inicio():
    """inicializacao.log ao lado do exe: quais arquivos de configuração valeram (só caminhos)."""
    from db import ARQUIVOS_CONFIG
    from runtime_paths import APP_DIR
    texto = (f"{datetime.now():%Y-%m-%d %H:%M:%S} {sys.executable}\n"
             f"Configuração: {', '.join(ARQUIVOS_CONFIG) or 'nenhum arquivo'}\n")
    try:
        (APP_DIR / 'inicializacao.log').write_text(texto, encoding='utf-8')
    except OSError:
        pass  # sem permissão de escrita na pasta da versão: o log não pode impedir a abertura

def main():
    os.environ['ESTADIA_ERP_WEB'] = '1'
    from erp_web_app import create_app
    from runtime_paths import resource_path
    from waitress import create_server
    app = create_app()
    if '--smoke-test' in sys.argv:
        from openpyxl import load_workbook
        with app.test_client() as client:
            assert client.get('/').status_code == 403
            assert client.get('/?token=' + app.config['SESSION_TOKEN']).status_code == 200
        for modelo in ('ESTADIA-MODELO-SEM-CONTEUDO.xlsx', 'ESTADIA-MODELO-CLIENTE-A.xlsx'):
            load_workbook(resource_path('MODELOS/' + modelo)).close()
        return
    registrar_inicio()
    edge = next((p for p in [Path(os.getenv(key, '')) / 'Microsoft/Edge/Application/msedge.exe' for key in ('PROGRAMFILES(X86)', 'PROGRAMFILES', 'LOCALAPPDATA')] if p.is_file()), None)
    if edge is None:
        raise RuntimeError('Microsoft Edge não encontrado. Solicite a instalação ao TI.')
    server = create_server(app, host='127.0.0.1', port=0, threads=4)
    url = f"http://127.0.0.1:{server.effective_port}/?token={app.config['SESSION_TOKEN']}"
    threading.Thread(target=server.run, daemon=True).start()
    subprocess.Popen([str(edge), '--app=' + url])
    state = app.extensions['desktop_state']
    try:
        while state['busy'] or time.monotonic() - state['last_seen'] < 120:
            time.sleep(1)
    finally:
        server.close()

if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        if '--smoke-test' not in sys.argv:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, str(exc), 'ESTADIA — Falha ao iniciar', 16)
        sys.exit(1)
