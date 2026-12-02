import os
from openpyxl import load_workbook
from copy import copy
from datetime import time
from runtime_paths import resource_path, output_dir as get_output_dir

def exportar_excel(linhas, doc_type, codigo, razsoc=""):
    template_path = resource_path("MODELOS/ESTADIA-MODELO-SEM-CONTEUDO.xlsx")
    
    if not os.path.exists(template_path):
        raise FileNotFoundError(f"Template não encontrado em: {template_path}")
        
    wb = load_workbook(template_path)
    ws = wb.active # Supõe que a primeira aba é a correta
    
    # Encontrar a primeira linha vazia a partir da linha 3 (onde os dados começam)
    # Considerando que o template original está vazio, sempre começaremos da linha 3.
    start_row = 3
    
    if len(linhas) > 1:
        # Inserir linhas APÓS a primeira linha de dados para empurrar os totais para baixo
        ws.insert_rows(start_row + 1, amount=len(linhas) - 1)
        
        # Copiar estilos da linha original para as novas linhas inseridas
        for i in range(1, len(linhas)):
            for col in range(1, 29):
                source_cell = ws.cell(row=start_row, column=col)
                target_cell = ws.cell(row=start_row + i, column=col)
                
                if source_cell.has_style:
                    target_cell.font = copy(source_cell.font)
                    target_cell.border = copy(source_cell.border)
                    target_cell.fill = copy(source_cell.fill)
                    target_cell.number_format = copy(source_cell.number_format)
                    target_cell.alignment = copy(source_cell.alignment)
        
    for i, linha in enumerate(linhas):
        current_row = start_row + i
        
        # Inserindo os valores célula por célula para manter a formatação da planilha
        ws.cell(row=current_row, column=1, value=linha["OC"])
        ws.cell(row=current_row, column=2, value=linha["NF"])
        ws.cell(row=current_row, column=3, value=linha["OT"])
        ws.cell(row=current_row, column=4, value=linha["Doc"])
        ws.cell(row=current_row, column=5, value=linha["Placa"])
        ws.cell(row=current_row, column=6, value=linha["Placa2"])
        ws.cell(row=current_row, column=7, value=linha["Produto"])
        ws.cell(row=current_row, column=8, value=linha["Local de Carregamento"])
        ws.cell(row=current_row, column=9, value=linha["Cidade_Carga"])
        ws.cell(row=current_row, column=10, value=linha["UF_Carga"])
        ws.cell(row=current_row, column=11, value=linha["Registro_Carga"])
        ws.cell(row=current_row, column=12, value=linha["Saida_Carga"])
        ws.cell(row=current_row, column=13, value=linha["Duracao_Carga"])
        ws.cell(row=current_row, column=14, value=linha["T_excedente_Carga"])
        ws.cell(row=current_row, column=15, value=linha["Nome_Destino"])
        ws.cell(row=current_row, column=16, value=linha["Cidade_Destino"])
        ws.cell(row=current_row, column=17, value=linha["UF_Destino"])
        ws.cell(row=current_row, column=18, value=linha["Dt_Registro_Descarga"])
        ws.cell(row=current_row, column=19, value=linha["H_Registro_Descarga"])
        ws.cell(row=current_row, column=20, value=linha["Dt_Saida_Descarga"])
        ws.cell(row=current_row, column=21, value=linha["H_Saida_Descarga"])
        ws.cell(row=current_row, column=22, value=linha["Duracao_Descarga"])
        ws.cell(row=current_row, column=23, value=linha["T_excedente_Descarga"])
        ws.cell(row=current_row, column=24, value=linha["Estadia_Embarcador_Carga"])
        ws.cell(row=current_row, column=25, value=linha["Estadia_Cliente_Descarga"])
        ws.cell(row=current_row, column=26, value=linha["Total_Embarcador_Cliente"])
        ws.cell(row=current_row, column=27, value=linha["Total_C_ICMS"])
        ws.cell(row=current_row, column=28, value=linha["NF_DACTE"])
        
    # Corrigir as fórmulas na linha de totais
    import re
    end_row = start_row + len(linhas) - 1
    total_row = 4 + len(linhas)
    
    if len(linhas) > 1:
        for col in range(1, 40):
            cell = ws.cell(row=total_row, column=col)
            val = cell.value
            if isinstance(val, str) and val.startswith('='):
                new_val = re.sub(r'([A-Z]+)3:([A-Z]+)3', rf'\g<1>3:\g<2>{end_row}', val)
                cell.value = new_val
                
    # Limpando caracteres inválidos do nome (caso a Razão Social contenha algo estranho)
    razsoc_clean = "".join(c for c in (razsoc or "") if c not in r'<>:"/\|?*')
    codigo_clean = "".join(c for c in (str(codigo) or "") if c not in r'<>:"/\|?*')
    
    if razsoc_clean:
        output_filename = f"Estadias {razsoc_clean} - {doc_type} - {codigo_clean}.xlsx"
    else:
        output_filename = f"Estadias - {doc_type} - {codigo_clean}.xlsx"
        
    return _salvar(wb, output_filename)


def _limpar_nome(texto):
    return "".join(c for c in (texto or "") if c not in r'<>:"/\|?*').strip()


def _salvar(wb, output_filename):
    output_dir = str(get_output_dir())
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, output_filename)

    # Remove o arquivo anterior para garantir a sobrescrita (falha se estiver aberto no Excel)
    if os.path.exists(output_path):
        try:
            os.remove(output_path)
        except PermissionError:
            raise PermissionError(f"A planilha '{output_filename}' já existe e está aberta em algum programa (como o Excel). Por favor, feche-a antes de gerar novamente.")

    wb.save(output_path)
    return output_filename


# ======================= Layout Cliente A =======================
# Modelo: MODELOS/ESTADIA-MODELO-CLIENTE-A.xlsx (cabeçalho nas linhas 2-3, dados a partir da 4).
TRANSPORTADORA_CLIENTE_A = "TRANSPORTADORA EXEMPLO LTDA"
JUSTIFICATIVA_CARGA = "VEÍCULO AGUARDANDO O CARREGAMENTO"
JUSTIFICATIVA_DESCARGA = "VEÍCULO AGUARDANDO A DESCARGA"
CLIENTE_A_LINHA_INICIAL = 4
CLIENTE_A_ULTIMA_COLUNA = 32  # AF


def _cidade_uf(cidade, uf):
    partes = [str(v).strip() for v in (cidade, uf) if v is not None and str(v).strip() and str(v).strip() != "None"]
    return "/".join(partes)


def _numero_ou_texto(valor):
    texto = "" if valor is None else str(valor).strip()
    return int(texto) if texto.isdigit() else texto


def _periodo_cliente_a(ws, row, chunk, colunas, justificativa, usar_formulas):
    """Preenche início, fim, horas, excedente, valor e justificativa de um período (carga ou descarga)."""
    ini, fim, horas, exced, valor, just = colunas
    if chunk is None:
        return
    ws[f"{ini}{row}"] = chunk["start"]
    ws[f"{fim}{row}"] = chunk["end"]
    if usar_formulas:
        ws[f"{horas}{row}"] = f"={fim}{row}-{ini}{row}"
        ws[f"{exced}{row}"] = f"={horas}{row}*24-3"
        ws[f"{valor}{row}"] = f"=IF({exced}{row}>0,{exced}{row}*L{row},0)"
    elif chunk["type"] == "DAYTIME":
        ws[f"{horas}{row}"] = chunk["duration_h"] / 24
        ws[f"{exced}{row}"] = round(chunk["t_excedente"], 3)
        ws[f"{valor}{row}"] = round(chunk["valor"], 2)
    else:
        ws[f"{horas}{row}"] = "PERNOITE"
        ws[f"{exced}{row}"] = "PERNOITE"
        ws[f"{valor}{row}"] = round(chunk["valor"], 2)
    if chunk["valor"] > 0:
        ws[f"{just}{row}"] = justificativa


def exportar_excel_cliente_a(linhas, base_data, item, doc_type, params):
    template_path = resource_path("MODELOS/ESTADIA-MODELO-CLIENTE-A.xlsx")
    if not os.path.exists(template_path):
        raise FileNotFoundError(f"Template não encontrado em: {template_path}")

    wb = load_workbook(template_path)
    ws = wb.active
    start = CLIENTE_A_LINHA_INICIAL

    # Sem pernoite (uma linha só, períodos diurnos) a planilha leva as fórmulas, para o Cliente A
    # conferir o cálculo; com pernoite vão os valores já calculados em cada bloco.
    usar_formulas = len(linhas) == 1 and all(
        linhas[0][k] is None or linhas[0][k]["type"] == "DAYTIME" for k in ("_carga", "_descarga"))

    if doc_type == "OST":
        aliquota = float(str(params["aliquota"]).replace(",", ".")) / 100
        documento = base_data.get("CODIGO")
    else:
        aliquota = 0.12
        documento = base_data.get("NUMERO_CTE")

    # Linhas extras (pernoite) e a de total copiam o estilo da linha modelo
    extras = len(linhas) if len(linhas) > 1 else 0
    for i in range(1, extras + 1):
        ws.row_dimensions[start + i].height = ws.row_dimensions[start].height
        for col in range(1, CLIENTE_A_ULTIMA_COLUNA + 1):
            origem = ws.cell(row=start, column=col)
            if origem.has_style:
                ws.cell(row=start + i, column=col)._style = copy(origem._style)

    for i, linha in enumerate(linhas):
        r = start + i
        ws[f"A{r}"] = TRANSPORTADORA_CLIENTE_A
        ws[f"B{r}"] = linha["Produto"]
        ws[f"C{r}"] = _cidade_uf(linha["Cidade_Carga"], linha["UF_Carga"])
        ws[f"D{r}"] = linha["Nome_Destino"]
        ws[f"E{r}"] = _cidade_uf(linha["Cidade_Destino"], linha["UF_Destino"])
        ws[f"F{r}"] = None
        ws[f"G{r}"] = _numero_ou_texto(documento)
        ws[f"H{r}"] = float(base_data.get("FRETE_TOTAL") or 0)
        ws[f"I{r}"] = item.get("REFERENCIA") or ""
        ws[f"J{r}"] = _numero_ou_texto(item.get("NOTA_FISCAL"))
        ws[f"K{r}"] = time(3, 0)
        ws[f"L{r}"] = float(params.get("taxa_hora", 0))
        _periodo_cliente_a(ws, r, linha["_carga"], "MNOPQR", JUSTIFICATIVA_CARGA, usar_formulas)
        _periodo_cliente_a(ws, r, linha["_descarga"], "STUVWX", JUSTIFICATIVA_DESCARGA, usar_formulas)
        ws[f"Y{r}"] = f"=Q{r}+W{r}"
        ws[f"AA{r}"] = aliquota
        ws[f"AB{r}"] = f"=Y{r}/(1-AA{r})"

    if extras:
        fim = start + len(linhas) - 1
        total = fim + 1
        for col in range(1, CLIENTE_A_ULTIMA_COLUNA + 1):
            ws.cell(row=total, column=col).value = None
        ws[f"X{total}"] = "TOTAL"
        ws[f"Y{total}"] = f"=SUM(Y{start}:Y{fim})"
        ws[f"AB{total}"] = f"=SUM(AB{start}:AB{fim})"
        for col in ("X", "Y", "AB"):
            fonte = copy(ws[f"{col}{total}"].font)
            fonte.bold = True
            ws[f"{col}{total}"].font = fonte
        ws.print_area = f"A1:AB{total}"

    destino = _limpar_nome(base_data.get("DES_NOME"))
    nfs = [n for n in _limpar_nome(str(item.get("NOTA_FISCAL") or "")).split(", ") if n]
    # Muitas NFs estourariam o limite de 255 caracteres do nome do arquivo
    nf = ", ".join(nfs) if len(nfs) <= 3 else f"{nfs[0]} e mais {len(nfs) - 1}"
    referencia = f"NF {nf}" if nf else f"{doc_type} {_limpar_nome(str(documento))}"
    nome = f"Estadias CLIENTE_A - {destino} {referencia}" if destino else f"Estadias CLIENTE_A - {referencia}"
    return _salvar(wb, f"{nome}.xlsx")
