import os
import pyodbc
import configuracao
from calculator import calcular_linha
from export import exportar_excel, exportar_excel_cliente_a
from datetime import datetime, timedelta

from runtime_paths import APP_DIR
# Variáveis do processo > .env da pasta do sistema > empresa.env comum (ver configuracao.py).
ARQUIVOS_CONFIG = configuracao.carregar(str(APP_DIR))
print(f"Configuração: {', '.join(ARQUIVOS_CONFIG) or 'nenhum arquivo (só variáveis do processo)'}", flush=True)

def descricao_config():
    return ', '.join(ARQUIVOS_CONFIG) or f'nenhum arquivo (.env ao lado do sistema em {APP_DIR} ou empresa.env acima)'

def configured_driver():
    value = (os.getenv('DB_DRIVER') or '').strip()
    if value.startswith('{') and value.endswith('}'):
        value = value[1:-1].strip()
    return value or 'ODBC Driver 17 for SQL Server'

def get_connection():
    server = os.getenv("DB_SERVER")
    database = os.getenv("DB_DATABASE")
    username = os.getenv("DB_USERNAME")
    password = os.getenv("DB_PASSWORD")
    trusted = os.getenv("DB_TRUSTED_CONNECTION", "no").lower()
    driver = configured_driver()

    required = {"DB_SERVER": server, "DB_DATABASE": database}
    if trusted not in ("yes", "true", "1"):
        required.update(DB_USERNAME=username, DB_PASSWORD=password)
    missing = [key for key, value in required.items() if not value or not value.strip()]
    if missing:
        raise ValueError(f"Configuração do banco incompleta ({descricao_config()}). Preencha: " + ", ".join(missing))
    installed_drivers = pyodbc.drivers()
    driver = next((name for name in installed_drivers if name.casefold() == driver.casefold()), driver)
    if driver not in installed_drivers:
        available = ", ".join(installed_drivers) or "nenhum"
        raise ValueError(f"Driver '{driver}' não encontrado. Configuração consultada: {descricao_config()}. Ajuste DB_DRIVER. Drivers disponíveis para este executável de 64 bits: {available}.")
    driver_value = driver.replace("}", "}}")

    if trusted in ("yes", "true", "1"):
        conn_str = f"DRIVER={{{driver_value}}};SERVER={server};DATABASE={database};Trusted_Connection=yes;"
    else:
        conn_str = f"DRIVER={{{driver_value}}};SERVER={server};DATABASE={database};UID={username};PWD={password};"
    return pyodbc.connect(conn_str, timeout=15)

def fetch_data_cte(codigo):
    conn = get_connection()
    try:
        cursor = conn.cursor()
    
        # Buscando os dados base do CT-e
        query_con = """
            SELECT c.NUMERO_CTE, c.PLACA, c.REMETENTE_ID, c.TERCEIRO_COLETA_ID, c.MUNICIPIO_COLETA_ID, c.DATA_CADASTRO, c.DESTINATARIO_ID, c.FRETE_PESO, c.FRETE_TOTAL,
                   rem_cli.RAZAO_SOCIAL AS REM_NOME, rem_mun.DESCRICAO AS COLETA_CIDADE, rem_mun.ESTADO AS COLETA_UF,
                   ter_cli.RAZAO_SOCIAL AS TERCEIRO_COLETA_NOME,
                   des_cli.RAZAO_SOCIAL AS DES_NOME, des_mun.DESCRICAO AS DES_CIDADE, des_mun.ESTADO AS DES_UF
            FROM CONHECIMENTO c (NOLOCK)
            LEFT JOIN PARCEIRO rem_cli (NOLOCK) ON c.REMETENTE_ID = rem_cli.PARCEIRO_ID
            LEFT JOIN MUNICIPIO rem_mun (NOLOCK) ON c.MUNICIPIO_COLETA_ID = rem_mun.MUNICIPIO_ID
            LEFT JOIN PARCEIRO ter_cli (NOLOCK) ON c.TERCEIRO_COLETA_ID = ter_cli.PARCEIRO_ID
            LEFT JOIN PARCEIRO des_cli (NOLOCK) ON c.DESTINATARIO_ID = des_cli.PARCEIRO_ID
            LEFT JOIN MUNICIPIO des_mun (NOLOCK) ON des_cli.MUNICIPIO_ID = des_mun.MUNICIPIO_ID
            WHERE c.NUMERO_CTE = ?
        """
        cursor.execute(query_con, (codigo,))
        row_con = cursor.fetchone()
    
        if not row_con:
            raise ValueError(f"Conhecimento {codigo} não encontrado na tabela CONHECIMENTO.")
    
        # Convertendo row_con em dicionário
        columns = [column[0] for column in cursor.description]
        con_data = dict(zip(columns, row_con))

        # Buscando as notas fiscais
        query_nfc = """
            SELECT n.NOTA_FISCAL, n.REFERENCIA, p.DESCRICAO AS PRODUTO_DESCRICAO, p.PALLET
            FROM NOTA_CONHECIMENTO n (NOLOCK)
            JOIN PRODUTO p (NOLOCK) ON n.PRODUTO_ID = p.PRODUTO_ID
            WHERE n.NUMERO_CTE = ? AND n.SERIE = '3' AND n.FILIAL = 1
        """
        cursor.execute(query_nfc, (codigo,))
        nfc_rows = cursor.fetchall()
    
        nfc_list = []
        columns_nfc = [column[0] for column in cursor.description]
        for r in nfc_rows:
            nfc_list.append(dict(zip(columns_nfc, r)))

        return con_data, nfc_list
    finally:
        conn.close()

def fetch_data_ost(codigo):
    conn = get_connection()
    try:
        cursor = conn.cursor()
    
        # Buscando os dados base da OST
        query_ord = """
            SELECT o.CODIGO, o.PLACA, o.REMETENTE_ID, o.TERCEIRO_COLETA_ID, o.DATA_CADASTRO, o.DESTINATARIO_ID, o.FRETE_PESO, o.FRETE_TOTAL,
                   rem_cli.RAZAO_SOCIAL AS REM_NOME, rem_cli.MUNICIPIO_ID AS REM_MUNICIPIO_ID, rem_mun.DESCRICAO AS COLETA_CIDADE, rem_mun.ESTADO AS COLETA_UF,
                   ter_cli.RAZAO_SOCIAL AS TERCEIRO_COLETA_NOME,
                   des_cli.RAZAO_SOCIAL AS DES_NOME, des_mun.DESCRICAO AS DES_CIDADE, des_mun.ESTADO AS DES_UF
            FROM ORDEM_SERVICO o (NOLOCK)
            LEFT JOIN PARCEIRO rem_cli (NOLOCK) ON o.REMETENTE_ID = rem_cli.PARCEIRO_ID
            LEFT JOIN MUNICIPIO rem_mun (NOLOCK) ON rem_cli.MUNICIPIO_ID = rem_mun.MUNICIPIO_ID
            LEFT JOIN PARCEIRO ter_cli (NOLOCK) ON o.TERCEIRO_COLETA_ID = ter_cli.PARCEIRO_ID
            LEFT JOIN PARCEIRO des_cli (NOLOCK) ON o.DESTINATARIO_ID = des_cli.PARCEIRO_ID
            LEFT JOIN MUNICIPIO des_mun (NOLOCK) ON des_cli.MUNICIPIO_ID = des_mun.MUNICIPIO_ID
            WHERE o.CODIGO = ?
        """
        cursor.execute(query_ord, (codigo,))
        row_ord = cursor.fetchone()
    
        if not row_ord:
            raise ValueError(f"OST {codigo} não encontrada na tabela ORDEM_SERVICO.")
    
        columns = [column[0] for column in cursor.description]
        ord_data = dict(zip(columns, row_ord))

        # Buscando as notas fiscais
        query_ios = """
            SELECT i.NOTA_FISCAL, i.REFERENCIA, p.DESCRICAO AS PRODUTO_DESCRICAO, p.PALLET
            FROM ITEM_ORDEM_SERVICO i (NOLOCK)
            JOIN PRODUTO p (NOLOCK) ON i.PRODUTO_ID = p.PRODUTO_ID
            WHERE i.ORDEM_ID = ? AND i.FILIAL_ORDEM = 1 AND i.SERIE_ORDEM = 'A1'
        """
        cursor.execute(query_ios, (codigo,))
        ios_rows = cursor.fetchall()
    
        ios_list = []
        columns_ios = [column[0] for column in cursor.description]
        for r in ios_rows:
            ios_list.append(dict(zip(columns_ios, r)))

        return ord_data, ios_list
    finally:
        conn.close()


def processar_estadia(params):
    doc_type = params["doc_type"]
    codigo = params["codigo"]
    
    # 1. Obter dados do banco
    if doc_type == "CTE":
        base_data, items = fetch_data_cte(codigo)
    else:
        base_data, items = fetch_data_ost(codigo)

    # 2. Processar itens (agregar notas fiscais para não gerar linhas extras)
    linhas_exportacao = []
    
    if items:
        nfs = []
        ots = []
        prods = []
        
        for it in items:
            nf_str = str(it.get("NOTA_FISCAL", "")).strip()
            if nf_str and nf_str != "None" and nf_str not in nfs:
                nfs.append(nf_str)
                
            ot_str = str(it.get("REFERENCIA", "")).strip()
            if ot_str and ot_str != "None" and ot_str not in ots:
                ots.append(ot_str)
                
            prod_str = str(it.get("PRODUTO_DESCRICAO", "")).strip()
            if prod_str and prod_str != "None" and prod_str not in prods:
                prods.append(prod_str)
                
        aggregated_item = {
            "NOTA_FISCAL": ", ".join(nfs),
            "REFERENCIA": ", ".join(ots),
            "PRODUTO_DESCRICAO": ", ".join(prods)
        }
    else:
        aggregated_item = {}

    cliente_a = params.get("layout") == "CLIENTE_A"
    if cliente_a:
        # Layout Cliente A: carregamento só é preenchido/cobrado com carga manual
        params = {**params, "carga_automatica": False}

    linhas_calculadas = calcular_linha(base_data, aggregated_item, doc_type, params)
    linhas_exportacao.extend(linhas_calculadas)

    if cliente_a:
        return exportar_excel_cliente_a(linhas_exportacao, base_data, aggregated_item, doc_type, params)

    # Extrair RAZAO_SOCIAL (DES_NOME) para usar no nome do arquivo
    razsoc = base_data.get("DES_NOME", "")
    
    # Extrair OT/OC (REFERENCIA) para usar no nome do arquivo no lugar do número do CTE/OST
    ordcom = aggregated_item.get("REFERENCIA", "")
    if not ordcom:
        ordcom = codigo # Fallback para o código caso não haja OT

    # 3. Exportar para Excel
    filename = exportar_excel(linhas_exportacao, doc_type, ordcom, razsoc)
    
    return filename
