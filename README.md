# Calculadora de estadia

[![testes](https://github.com/llousss/calculadora-estadia/actions/workflows/testes.yml/badge.svg)](https://github.com/llousss/calculadora-estadia/actions/workflows/testes.yml)

Calcula a cobrança de estadia (tempo que o caminhão espera para carregar ou descarregar) a partir de um CT-e ou OST do ERP e gera a planilha de cobrança.

> Cópia anonimizada de um sistema em produção numa transportadora: nomes, dados e endereços foram trocados; a lógica é a original.

## O problema

O cálculo era manual e cheio de regra: 3 horas de carência, pernoite cobrado de outro jeito, imposto diferente para CT-e e OST e um layout de planilha diferente conforme o cliente. Cada cobrança exigia copiar dados da viagem do ERP, somar horas no Excel e montar a planilha à mão.

## Como funciona

```mermaid
flowchart LR
    A[Usuário: documento e horários] --> B[(ERP: CT-e ou OST e notas)]
    B --> C[Divisão em blocos diurno / pernoite]
    C --> D[Carência, taxa e imposto]
    D --> E{Layout}
    E --> F[Planilha padrão]
    E --> G[Planilha do Cliente A]
```

- O usuário informa tipo (CT-e ou OST), número, início e fim da descarga e, opcionalmente, da carga. Sem carga manual, o carregamento é a última hora antes da data de cadastro do documento.
- `db.py` busca placa, remetente, local de coleta, destinatário, cidades e frete peso, e agrega as notas fiscais numa linha.
- `calculator.py` quebra cada espera em blocos: diurno (06h–22h) e pernoite (22h–06h). A carência de 3 h é consumida no primeiro bloco diurno; o excedente vezes a taxa/hora dá o valor do bloco; cada pernoite vale 40% do frete peso × 0,88.
- O total sem imposto é dividido por 0,88 (CT-e) ou por (1 − alíquota informada) (OST). `export.py` grava no modelo padrão ou no layout do Cliente A.

## Decisões técnicas

- **Espera dividida em blocos antes do cálculo** — cada bloco tem tipo, início, fim e valor próprios, o que permite regra diferente para diurno e pernoite sem remendo; uma saída exatamente às 22:00 já conta o pernoite, e há a opção de tratar como diurno um início antes das 06h.
- **Fórmula quando o cliente pode conferir, valor quando não dá** — no layout do Cliente A, sem pernoite a planilha leva as fórmulas (`=T4-S4`, `=U4*24-3`...) para o cliente auditar; com pernoite, vão os valores já calculados por bloco e uma linha de total.
- **Um núcleo, duas entradas** — `calculator.py`, `db.py` e `export.py` são usados pela tela Streamlit da rede local e pelo executável Flask que roda dentro do ERP web. O executável exige token de sessão, encerra após 2 minutos sem atividade e grava na pasta redirecionada da sessão remota; se a pasta não existir, devolve erro antes de consultar o banco, em vez de trocar o destino em silêncio.

## Stack

Python 3, Streamlit (rede local), Flask + Waitress (executável), openpyxl, pyodbc (SQL Server), PyInstaller (`--onedir`).

## Como rodar

Precisa de Python 3.10+. Para gerar planilhas de verdade, o driver ODBC do SQL Server e um banco com o esquema do ERP (consultas em `docs/consultas.sql`, nomes anonimizados).

```bash
python -m venv .venv
.venv\Scripts\activate                 # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                 # preencha o banco
streamlit run web.py --server.port 8501
```

Sem o banco do ERP dá para rodar os testes (que simulam as consultas) e o teste de fumaça do executável, que valida o token de sessão e abre os dois modelos sem conectar em nada:

```bash
pip install -r requirements-erp-web.txt
python erp_web_launcher.py --smoke-test
```

A tela Streamlit abre sem banco, mas o botão de gerar depende da consulta ao ERP. `diagnostico_conexao.py` testa só a conexão (`SELECT 1`), sem imprimir credenciais.

## Testes

```bash
pip install -r requirements-erp-web.txt
python -m unittest discover -s tests -t . -v
```

Cobrem: divisão em blocos e carência única, pernoite na fronteira das 22h e no início antes das 06h, combinação das opções de pernoite em CT-e e OST, o layout do Cliente A (fórmulas, valores com pernoite, alíquota da OST, nome do arquivo com muitas NFs), ordem de leitura da configuração, escolha do driver ODBC, mensagens de erro do banco sem credenciais, token de sessão e entrega na pasta da sessão remota.

O GitHub Actions (`.github/workflows/testes.yml`) roda a suíte em `windows-latest` a cada push na `main` e em todo pull request, sem banco (as consultas são simuladas).

## Estrutura

```text
calculator.py        blocos diurno/pernoite, carência, taxa e imposto
db.py                consultas ao ERP e orquestração
export.py            preenchimento dos dois layouts de planilha
web.py               tela Streamlit (rede local)
erp_web_app.py       app Flask do executável (token, heartbeat)
erp_web_launcher.py  entrada do executável: porta livre, Edge, encerramento
configuracao.py      ordem de leitura do .env e do arquivo comum
MODELOS/             modelos de planilha sem dados
tests/               unittest
```

---

Código publicado para avaliação técnica. Sem licença de uso. Portfólio: https://matheusggl.pages.dev
