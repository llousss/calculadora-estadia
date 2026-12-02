import math
import os
import re
import secrets
import threading
import time
from datetime import datetime
from flask import Flask, abort, jsonify, render_template, request
from runtime_paths import resource_path, output_dir
from db import processar_estadia
import pyodbc

def database_error_message(exc):
    raw = str(exc)
    code = str(exc.args[0]) if exc.args else ''
    code = code if re.fullmatch(r'[A-Z0-9]{5}', code) else 'desconhecido'
    if code == '28000':
        hint = 'O SQL Server recusou a autenticação. Confira usuário, senha e tipo de autenticação no .env.'
    elif code in ('IM002', 'IM003'):
        hint = 'O driver ODBC não está disponível. Confira DB_DRIVER no .env e a instalação desse driver de 64 bits.'
    elif code in ('HYT00', 'HYT01'):
        hint = 'O tempo para conectar ou consultar o SQL Server esgotou. Verifique servidor, instância, rede e firewall.'
    elif code.startswith('08'):
        hint = 'Não foi possível conectar ao SQL Server. Verifique DB_SERVER, instância, rede e firewall.'
        if any(word in raw.lower() for word in ('ssl', 'tls', 'certificate', 'certificado', 'criptografia')):
            hint += ' O driver também relatou um problema de SSL/criptografia; confira a configuração TLS e o certificado do servidor com o TI.'
    elif code.startswith('42'):
        hint = 'Falha ao executar a consulta. Confira DB_DATABASE, a existência das tabelas do ERP e a permissão de leitura do usuário.'
    else:
        hint = 'O banco retornou um erro durante a consulta. Informe o código abaixo ao TI.'
    return f'{hint} (SQLSTATE: {code})'

def validate(data):
    result = dict(data)
    if result.get('doc_type') not in ('CTE', 'OST'):
        raise ValueError('Selecione CTE ou OST.')
    if not re.fullmatch(r'\d{1,10}', str(result.get('codigo', ''))):
        raise ValueError('Informe um código numérico válido.')
    result['carga_manual'] = result.get('carga_manual') is True
    result['layout'] = result.get('layout') or 'PADRAO'
    if result['layout'] not in ('PADRAO', 'CLIENTE_A'):
        raise ValueError('Layout de planilha inválido.')
    for section in ('carga', 'descarga'):
        key = 'ignorar_pernoite_' + section
        result[key] = result.get(key) is True
    for prefix in ('descarga', 'carga'):
        if prefix == 'carga' and not result['carga_manual']:
            continue
        dates = []
        for suffix in ('ini', 'fim'):
            key = prefix + '_' + suffix
            raw = str(result.get(key, ''))
            try:
                value = datetime.fromisoformat(raw)
            except ValueError:
                raise ValueError('Preencha as datas e horas corretamente.')
            dates.append(value)
            result[key] = value.strftime('%d/%m/%Y %H:%M')
        if dates[1] <= dates[0]:
            raise ValueError('A data final deve ser posterior à inicial.')
    try:
        rate = float(str(result.get('taxa_hora', '')).replace(',', '.'))
        if not math.isfinite(rate) or rate <= 0:
            raise ValueError()
        result['taxa_hora'] = rate
        if result['doc_type'] == 'OST':
            aliquota = float(str(result.get('aliquota', '')).replace(',', '.'))
            if not math.isfinite(aliquota) or not 0 <= aliquota < 100:
                raise ValueError()
            result['aliquota'] = str(aliquota)
    except (ValueError, TypeError):
        raise ValueError('Verifique a taxa e a alíquota (de 0 a menos de 100%).')
    return result

def create_app():
    app = Flask(__name__, template_folder=str(resource_path('templates_erp_web')), static_folder=str(resource_path('static')))
    token = secrets.token_urlsafe(32)
    app.config.update(SESSION_TOKEN=token, MAX_CONTENT_LENGTH=16384)
    state = {'last_seen': time.monotonic(), 'busy': False}
    lock = threading.Lock()
    app.extensions['desktop_state'] = state

    @app.before_request
    def authorize():
        if request.endpoint == 'static':
            return
        supplied = request.args.get('token', '') if request.method == 'GET' else request.headers.get('X-Session-Token', '')
        if not secrets.compare_digest(supplied, token):
            abort(403)

    @app.get('/')
    def index():
        return render_template('index.html', token=token)

    @app.post('/heartbeat')
    def heartbeat():
        state['last_seen'] = time.monotonic()
        return jsonify(ok=True)

    @app.post('/gerar')
    def gerar():
        if not lock.acquire(blocking=False):
            return jsonify(error='Aguarde a geração em andamento.'), 409
        state['busy'] = True
        try:
            params = validate(request.get_json() or {})
            output_dir()
            name = processar_estadia(params)
            return jsonify(filename=name, message='Planilha entregue na pasta WebFile do seu computador.')
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        except PermissionError:
            return jsonify(error='Não foi possível salvar no WebFile. Feche a planilha no Excel e verifique a permissão de escrita.'), 400
        except pyodbc.Error as exc:
            return jsonify(error=database_error_message(exc)), 500
        except FileNotFoundError:
            return jsonify(error='O modelo Excel ou a pasta WebFile não foi encontrado. Mantenha a pasta _internal junto do executável e confira o redirecionamento WebFile.'), 500
        except OSError as exc:
            return jsonify(error=f'Falha de acesso ao arquivo no WebFile. Verifique a disponibilidade da pasta, o nome do arquivo e espaço livre. Código do sistema: {getattr(exc, "winerror", None) or exc.errno}.'), 500
        except Exception as exc:
            return jsonify(error=f'Falha no processamento da planilha ({type(exc).__name__}). Informe ao TI o tipo de documento, código e datas utilizados.'), 500
        finally:
            state['busy'] = False
            state['last_seen'] = time.monotonic()
            lock.release()
    return app
