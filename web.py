import streamlit as st
import os
import re
import base64
import streamlit.components.v1 as components
from db import processar_estadia
from calculator import parse_date
st.set_page_config(
    page_title="Sistema de Estadias",
    layout="centered"
)

st.title("Gerador de Estadias")
st.markdown("Preencha os dados abaixo para gerar a planilha de estadias no layout padrão.")

st.markdown("---")

# ================= 1. Informações do Documento =================
st.subheader("1. Informações do Documento")
col1, col2 = st.columns(2)
with col1:
    doc_type = st.radio("Tipo de Documento:", options=["CTE", "OST"], horizontal=True)
with col2:
    codigo = st.text_input("Código do Documento:", placeholder="Ex: 900001")

aliquota = ""
if doc_type == "OST":
    aliquota = st.text_input("Alíquota ICMS (%) (Somente OST):", placeholder="Ex: 2")

tipo_taxa = st.radio(
    "Tabela de Taxa Base de Estadia:", 
    options=[
        "Padrão (R$ 80,61)", 
        "Químicos (R$ 87,70)", 
        "Cliente B (R$ 150,00)", 
        "Cliente A (R$ 157,50)", 
        "Outro (Personalizado)"
    ], 
    horizontal=True
)

if tipo_taxa == "Padrão (R$ 80,61)":
    taxa_hora_input = "80,61"
elif tipo_taxa == "Químicos (R$ 87,70)":
    taxa_hora_input = "87,70"
elif tipo_taxa == "Cliente B (R$ 150,00)":
    taxa_hora_input = "150,00"
elif tipo_taxa == "Cliente A (R$ 157,50)":
    taxa_hora_input = "157,50"
else:
    taxa_hora_input = st.text_input("Nova Taxa de Estadia (R$):", value="80,61")

layout = "CLIENTE_A" if tipo_taxa == "Cliente A (R$ 157,50)" else "PADRAO"
if layout == "CLIENTE_A":
    st.info("A planilha sai no layout do Cliente A. O carregamento só é preenchido com a carga manual ativa.")

st.markdown("---")

# ================= Funções de Formatação Visual (Ao sair do campo) =================
def format_input_date(key):
    """Callback que roda assim que o usuário digita e sai do campo (ou aperta Enter).
    Ele lê o valor digitado, formata e joga de volta na caixinha visualmente."""
    val = st.session_state[key]
    if not val:
        return
        
    digits = re.sub(r'\D', '', val)
    # Se ele digitou 12 números, formata como DD/MM/YYYY HH:MM
    if len(digits) == 12:
        st.session_state[key] = f"{digits[0:2]}/{digits[2:4]}/{digits[4:8]} {digits[8:10]}:{digits[10:12]}"
    # Se digitou 8 números, formata como DD/MM/YYYY (ajuda visual)
    elif len(digits) == 8:
        st.session_state[key] = f"{digits[0:2]}/{digits[2:4]}/{digits[4:8]}"
    # Outros tamanhos deixa como está para o validador final pegar o erro

st.markdown("---")

# ================= 2. Descarga (Cliente) =================
st.subheader("2. Descarga (Cliente)")
col3, col4 = st.columns(2)
with col3:
    descarga_ini = st.text_input("Data/Hora Inicial:", placeholder="Ex: 110820261800", key="desc_ini", on_change=format_input_date, args=("desc_ini",))
with col4:
    descarga_fim = st.text_input("Data/Hora Final:", placeholder="Ex: 110820261800", key="desc_fim", on_change=format_input_date, args=("desc_fim",))

ignorar_pernoite_descarga = st.checkbox("Ignorar pernoite inicial (Tratar como Estadia Diurna se iniciar antes das 06:00)", key="chk_descarga")

st.markdown("---")

# ================= 3. Carga (Origem) =================
st.subheader("3. Carga (Origem)")
carga_manual = st.toggle("Habilitar Carga Manual (Por padrão 1h de duração)")

carga_ini = ""
carga_fim = ""

if carga_manual:
    col5, col6 = st.columns(2)
    with col5:
        carga_ini = st.text_input("Data/Hora Registro:", placeholder="Ex: 110820261800", key="carg_ini", on_change=format_input_date, args=("carg_ini",))
    with col6:
        carga_fim = st.text_input("Data/Hora Saída:", placeholder="Ex: 110820261800", key="carg_fim", on_change=format_input_date, args=("carg_fim",))

ignorar_pernoite_carga = st.checkbox("Ignorar pernoite inicial (Tratar como Estadia Diurna se iniciar antes das 06:00)", key="chk_carga")

st.markdown("---")

def format_datetime_string(s):
    if not s:
        return s
    
    # Remove qualquer caractere que não seja número
    digits = re.sub(r'\D', '', s)
    
    if len(digits) != 12:
        raise ValueError(f"A data/hora '{s}' está incompleta ou incorreta. Digite 12 números (Ex: 110820261800 para 11/08/2026 18:00).")
    
    # Monta a string formatada final que o sistema (db.py) exige: DD/MM/YYYY HH:MM
    return f"{digits[0:2]}/{digits[2:4]}/{digits[4:8]} {digits[8:10]}:{digits[10:12]}"

# Configuração do Session State para não perder o arquivo ao clicar em "Baixar"
if "generated_file_path" not in st.session_state:
    st.session_state.generated_file_path = None
if "generated_filename" not in st.session_state:
    st.session_state.generated_filename = None

# ================= Gerar Planilha =================
if st.button("Gerar Planilha de Estadia", type="primary", use_container_width=True):
    # Reset state on new generation
    st.session_state.generated_file_path = None
    st.session_state.generated_filename = None
    
    # Validações básicas
    if not codigo:
        st.error("Por favor, insira o Código do Conhecimento ou OST.")
    elif not descarga_ini or not descarga_fim:
        st.error("Por favor, preencha as datas e horas da Descarga.")
    elif carga_manual and (not carga_ini or not carga_fim):
        st.error("Você ativou a carga manual. Preencha as datas de Registro e Saída.")
    elif doc_type == "OST" and not aliquota:
        st.error("O campo 'Alíquota' é obrigatório para o cálculo de OST.")
    else:
        try:
            # Formata e valida as datas (aceita tanto "110820261800" quanto "11/08/2026 18:00")
            d_ini_fmt = format_datetime_string(descarga_ini.strip())
            d_fim_fmt = format_datetime_string(descarga_fim.strip())
            c_ini_fmt = format_datetime_string(carga_ini.strip()) if carga_manual else None
            c_fim_fmt = format_datetime_string(carga_fim.strip()) if carga_manual else None
            for nome, ini, fim in (("Descarga", d_ini_fmt, d_fim_fmt), ("Carga", c_ini_fmt, c_fim_fmt)):
                if ini and fim and parse_date(fim) <= parse_date(ini):
                    raise ValueError(f"A data/hora final da {nome} deve ser posterior à inicial.")
            
            try:
                taxa_hora_float = float(taxa_hora_input.replace(",", "."))
            except ValueError:
                raise ValueError("A Nova Taxa de Estadia informada é inválida.")

            # Prepara os parâmetros para a regra de negócio
            params = {
                "doc_type": doc_type,
                "codigo": codigo.strip(),
                "descarga_ini": d_ini_fmt,
                "descarga_fim": d_fim_fmt,
                "carga_manual": carga_manual,
                "carga_ini": c_ini_fmt,
                "carga_fim": c_fim_fmt,
                "aliquota": aliquota.strip() if doc_type == "OST" else None,
                "taxa_hora": taxa_hora_float,
                "ignorar_pernoite_carga": ignorar_pernoite_carga,
                "ignorar_pernoite_descarga": ignorar_pernoite_descarga,
                "layout": layout
            }

            with st.spinner("Processando dados e gerando planilha..."):
                # Chama a função de negócio (db.py -> calculator.py -> export.py)
                raw_filename = processar_estadia(params)
                clean_filename = os.path.basename(raw_filename)
                
                # Salva no session state
                st.session_state.generated_filename = clean_filename
                st.session_state.generated_file_path = os.path.join(os.getcwd(), "PLANILHAS_GERADAS", clean_filename)
                
                # Auto-download imediato
                with open(st.session_state.generated_file_path, "rb") as f:
                    data = f.read()
                b64 = base64.b64encode(data).decode()
                href = f'<a id="auto_download" href="data:application/vnd.openxmlformats-officedocument.spreadsheetml.sheet;base64,{b64}" download="{clean_filename}"></a>'
                js = f"<script>document.getElementById('auto_download').click();</script>"
                components.html(href + js, height=0)
                
        except ValueError as ve:
            # Erros de validação (alíquota, datas incompletas)
            st.error(str(ve))
        except Exception as e:
            # Erros de banco ou processamento
            st.error(f"Ocorreu um erro interno ao gerar a planilha: {str(e)}")

# Sempre exibe o botão de download se houver um arquivo gerado no state
if st.session_state.generated_file_path and os.path.exists(st.session_state.generated_file_path):
    st.success(f"Planilha gerada com sucesso: {st.session_state.generated_filename}")
    
    with open(st.session_state.generated_file_path, "rb") as file:
        st.download_button(
            label="Baixar Planilha",
            data=file,
            file_name=st.session_state.generated_filename,
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True
        )
