from pathlib import Path
root = Path(SPECPATH)
a = Analysis([str(root / 'erp_web_launcher.py')], pathex=[str(root)],
    datas=[(str(root / 'templates_erp_web'), 'templates_erp_web'),
           (str(root / 'MODELOS/ESTADIA-MODELO-SEM-CONTEUDO.xlsx'), 'MODELOS'),
           (str(root / 'MODELOS/ESTADIA-MODELO-CLIENTE-A.xlsx'), 'MODELOS')],
    hiddenimports=[], binaries=[], excludes=['streamlit', 'pandas', 'customtkinter'])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='ESTADIA-ERP-WEB', console=False, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name='ESTADIA-ERP-WEB', upx=False)
