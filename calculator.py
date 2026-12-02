from datetime import datetime, timedelta
import math

def parse_date(date_str):
    try:
        return datetime.strptime(date_str, "%d/%m/%Y %H:%M")
    except ValueError:
        raise ValueError(f"Formato de data inválido: {date_str}. Use DD/MM/YYYY HH:MM")

def format_duration_str(hours_float):
    if hours_float == "PERNOITE":
        return "PERNOITE"
    total_seconds = int(round(hours_float * 3600))
    h = total_seconds // 3600
    m = (total_seconds % 3600) // 60
    s = total_seconds % 60
    return f"{h:02d}:{m:02d}:{s:02d}"

def split_stay_into_chunks(start, end, pernoite_taxa, taxa_hora=80.61, ignorar_pernoite_inicio=False):
    # Ajuste: Se a saída for EXATAMENTE 22:00, contabiliza o pernoite forçando a ultrapassagem em 1 segundo
    if end.hour == 22 and end.minute == 0 and end.second == 0:
        end += timedelta(seconds=1)

    chunks = []
    current = start
    tolerance = 3.0
    
    while current < end:
        b_06 = current.replace(hour=6, minute=0, second=0, microsecond=0)
        b_22 = current.replace(hour=22, minute=0, second=0, microsecond=0)
        
        if current < b_06:
            if ignorar_pernoite_inicio and current == start:
                next_boundary = b_22
                chunk_type = 'DAYTIME'
            else:
                next_boundary = b_06
                chunk_type = 'PERNOITE'
        elif current < b_22:
            next_boundary = b_22
            chunk_type = 'DAYTIME'
        else:
            next_boundary = b_06 + timedelta(days=1)
            chunk_type = 'PERNOITE'
            
        chunk_end = min(end, next_boundary)
        duration_h = (chunk_end - current).total_seconds() / 3600.0
        
        chunk = {
            'type': chunk_type,
            'start': current,
            'end': chunk_end,
            'duration_h': duration_h,
            't_excedente': 0.0,
            'valor': 0.0
        }
        
        if chunk_type == 'DAYTIME':
            t_exced = duration_h - tolerance
            tolerance = 0.0 # Carência é totalmente consumida no primeiro bloco diurno
            chunk['t_excedente'] = t_exced
            chunk['valor'] = max(0.0, t_exced) * taxa_hora
        else:
            # 1 pernoite por bloco noturno gerado
            chunk['t_excedente'] = "PERNOITE"
            chunk['valor'] = 1 * pernoite_taxa
            
        chunks.append(chunk)
        current = chunk_end
        
    if not chunks:
        # Caso start e end sejam exatamente o mesmo (duração 0)
        chunks.append({
            'type': 'DAYTIME',
            'start': start,
            'end': end,
            'duration_h': 0.0,
            't_excedente': -3.0,
            'valor': 0.0
        })
        
    return chunks

def calcular_linha(base_data, item, doc_type, params):
    # ---------------- Setup ----------------
    frepes = float(base_data.get("FRETE_PESO", 0) or 0.0)
    pernoite_taxa = (frepes * 0.40) * 0.88 if frepes else 0.0
    taxa_hora = float(params.get("taxa_hora", 80.61))
    ignorar_pernoite_carga = params.get("ignorar_pernoite_carga", False)
    ignorar_pernoite_descarga = params.get("ignorar_pernoite_descarga", False)

    # ---------------- Carga (Origem) ----------------
    # Sem carga manual, o padrão usa DATA_CADASTRO - 1h até DATA_CADASTRO; com carga_automatica=False
    # (layout Cliente A) a carga fica sem período e sem cobrança.
    if params.get("carga_manual"):
        dt_reg_carga = parse_date(params["carga_ini"])
        dt_sai_carga = parse_date(params["carga_fim"])
        carga_chunks = split_stay_into_chunks(dt_reg_carga, dt_sai_carga, pernoite_taxa, taxa_hora, ignorar_pernoite_carga)
    elif params.get("carga_automatica", True):
        datcad = base_data.get("DATA_CADASTRO")
        if type(datcad) is str:
            datcad = datetime.strptime(datcad[:19], "%Y-%m-%d %H:%M:%S")
        dt_sai_carga = datcad
        dt_reg_carga = datcad - timedelta(hours=1)
        carga_chunks = split_stay_into_chunks(dt_reg_carga, dt_sai_carga, pernoite_taxa, taxa_hora, ignorar_pernoite_carga)
    else:
        carga_chunks = []

    # ---------------- Descarga (Destino) ----------------
    dt_reg_descarga = parse_date(params["descarga_ini"])
    dt_sai_descarga = parse_date(params["descarga_fim"])

    descarga_chunks = split_stay_into_chunks(dt_reg_descarga, dt_sai_descarga, pernoite_taxa, taxa_hora, ignorar_pernoite_descarga)

    # ---------------- Formatar Dados Básicos ----------------
    tercol_nome = base_data.get("TERCEIRO_COLETA_NOME")
    rem_nome = base_data.get("REM_NOME")
    
    if tercol_nome and str(tercol_nome).strip() and str(tercol_nome).strip() != "None":
        local_carregamento = tercol_nome
    elif rem_nome and str(rem_nome).strip() and str(rem_nome).strip() != "None":
        local_carregamento = rem_nome
    else:
        local_carregamento = base_data.get("TERCEIRO_COLETA_ID") or base_data.get("REMETENTE_ID")

    if doc_type == "CTE":
        nf = item.get("NOTA_FISCAL")
        ot = item.get("REFERENCIA")
        placa = base_data.get("PLACA")
        nf_dacte = f"{item.get('NOTA_FISCAL')} / {base_data.get('NUMERO_CTE')}"
    else:
        nf = item.get("NOTA_FISCAL")
        ot = item.get("REFERENCIA")
        placa = base_data.get("PLACA")
        nf_dacte = f"{item.get('NOTA_FISCAL')} / {base_data.get('CODIGO')}"

    # ---------------- Mapear Linhas ----------------
    linhas = []
    num_rows = max(len(carga_chunks), len(descarga_chunks))

    for i in range(num_rows):
        is_c_dup = (i >= len(carga_chunks))
        c_chunk = (carga_chunks[-1] if is_c_dup else carga_chunks[i]) if carga_chunks else None
        
        is_d_dup = (i >= len(descarga_chunks))
        d_chunk = descarga_chunks[-1] if is_d_dup else descarga_chunks[i]
        
        linha = {
            "OC": "",
            "NF": nf,
            "OT": ot,
            "Doc": "",
            "Placa": placa,
            "Placa2": "",
            "Produto": item.get("PRODUTO_DESCRICAO"),
            "Local de Carregamento": local_carregamento,
            "Cidade_Carga": base_data.get("COLETA_CIDADE"),
            "UF_Carga": base_data.get("COLETA_UF"),
            
            "Nome_Destino": base_data.get("DES_NOME"),
            "Cidade_Destino": base_data.get("DES_CIDADE"),
            "UF_Destino": base_data.get("DES_UF"),
            
            "NF_DACTE": nf_dacte
        }
        
        # Blocos originais (None na linha repetida), usados pelo layout Cliente A
        linha["_carga"] = None if is_c_dup else c_chunk
        linha["_descarga"] = None if is_d_dup else d_chunk

        # Carga format
        if c_chunk is None:
            for chave in ("Registro_Carga", "Saida_Carga", "Duracao_Carga", "T_excedente_Carga"):
                linha[chave] = ""
        else:
            linha["Registro_Carga"] = c_chunk['start'].strftime("%d/%m/%Y %H:%M")
            linha["Saida_Carga"] = c_chunk['end'].strftime("%d/%m/%Y %H:%M")
            if c_chunk['type'] == 'DAYTIME':
                linha["Duracao_Carga"] = format_duration_str(c_chunk['duration_h'])
                linha["T_excedente_Carga"] = round(c_chunk['t_excedente'], 3)
            else:
                linha["Duracao_Carga"] = "PERNOITE"
                linha["T_excedente_Carga"] = "PERNOITE"

        linha["Estadia_Embarcador_Carga"] = 0.0 if is_c_dup or c_chunk is None else round(c_chunk['valor'], 2)
        
        # Descarga format
        linha["Dt_Registro_Descarga"] = d_chunk['start'].strftime("%d/%m/%Y")
        linha["H_Registro_Descarga"] = d_chunk['start'].strftime("%H:%M")
        linha["Dt_Saida_Descarga"] = d_chunk['end'].strftime("%d/%m/%Y")
        linha["H_Saida_Descarga"] = d_chunk['end'].strftime("%H:%M")
        
        if d_chunk['type'] == 'DAYTIME':
            linha["Duracao_Descarga"] = format_duration_str(d_chunk['duration_h'])
            linha["T_excedente_Descarga"] = round(d_chunk['t_excedente'], 3)
        else:
            linha["Duracao_Descarga"] = "PERNOITE"
            linha["T_excedente_Descarga"] = "PERNOITE"
            
        linha["Estadia_Cliente_Descarga"] = 0.0 if is_d_dup else round(d_chunk['valor'], 2)
        
        # Totais
        linha["Total_Embarcador_Cliente"] = round(linha["Estadia_Embarcador_Carga"] + linha["Estadia_Cliente_Descarga"], 2)
        
        if doc_type == "OST":
            if "aliquota" not in params or params["aliquota"] is None or params["aliquota"] == "":
                raise ValueError("ERRO: O campo 'aliquota' é obrigatório para o cálculo de OST. Informe a alíquota em % (ex: 2 para 2%).")
            
            try:
                aliquota_pct = float(str(params["aliquota"]).replace(",", "."))
            except ValueError:
                raise ValueError(f"ERRO: A alíquota informada ('{params['aliquota']}') não é um número válido.")
                
            fator_divisao = 1.0 - (aliquota_pct / 100.0)
            if fator_divisao == 0.0:
                raise ValueError("ERRO: Alíquota inválida (100%). O divisor não pode ser zero.")
                
            linha["Total_C_ICMS"] = round(linha["Total_Embarcador_Cliente"] / fator_divisao if linha["Total_Embarcador_Cliente"] > 0 else 0.0, 2)
        else:
            linha["Total_C_ICMS"] = round(linha["Total_Embarcador_Cliente"] / 0.88 if linha["Total_Embarcador_Cliente"] > 0 else 0.0, 2)
        
        linhas.append(linha)
        
    return linhas
