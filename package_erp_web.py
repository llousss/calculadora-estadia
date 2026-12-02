"""Empacota apenas os artefatos de distribuição; nunca inclui .env, *.env (empresa.env) nem credenciais*.json."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parent / 'dist'
package = root / 'ESTADIA-ERP-WEB'
with ZipFile(root / 'ESTADIA-ERP-WEB.zip', 'w', ZIP_DEFLATED) as archive:
    for name in ('ESTADIA-ERP-WEB.exe', '.env.example', 'LEIA-ME.md'):
        path = package / name
        archive.write(path, path.relative_to(root))
    for path in (package / '_internal').rglob('*'):
        name = path.name.lower()
        secret = (name.startswith('.env') or name.endswith('.env') or '.env.' in name
                  or (name.startswith('credenciais') and name.endswith('.json')))
        if path.is_file() and (name.endswith('.env.example') or not secret):
            archive.write(path, path.relative_to(root))
