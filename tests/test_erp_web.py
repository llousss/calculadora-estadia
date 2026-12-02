import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from openpyxl import load_workbook
from erp_web_app import create_app
from erp_web_app import database_error_message
import pyodbc
from db import get_connection, configured_driver

class DriverConfigTests(unittest.TestCase):
    def test_process_env_then_local_env_then_empresa_env(self):
        import configuracao
        with tempfile.TemporaryDirectory() as temp:
            pasta_comum = Path(temp)
            versao = pasta_comum / 'estadia-erp-web-v2'
            versao.mkdir()
            (pasta_comum / 'empresa.env').write_text('DB_DRIVER={SQL Server}\nDB_SERVER=comum\nDB_DATABASE=comum\n', encoding='utf-8')
            (versao / '.env').write_text('DB_SERVER=local\n', encoding='utf-8-sig')
            with patch.dict(os.environ, DB_DATABASE='processo'):
                for key in ('DB_DRIVER', 'DB_SERVER', 'EMPRESA_ENV'):
                    os.environ.pop(key, None)
                usados = configuracao.carregar(str(versao))
                self.assertEqual(usados, [str(versao / '.env'), str(pasta_comum / 'empresa.env')])
                self.assertEqual((os.environ['DB_DATABASE'], os.environ['DB_SERVER']), ('processo', 'local'))
                self.assertEqual(configured_driver(), 'SQL Server')

    def test_driver_braces_and_quotes_are_removed(self):
        for raw in ('{SQL Server}', ' SQL Server ', '{ ODBC Driver 18 for SQL Server }'):
            with patch.dict(os.environ, DB_DRIVER=raw):
                self.assertEqual(configured_driver(), raw.strip(' {}'))

    def test_braces_and_case_use_installed_name(self):
        with patch.dict(os.environ, DB_DRIVER='{sql server}', DB_SERVER='test', DB_DATABASE='test', DB_TRUSTED_CONNECTION='yes'), patch('db.pyodbc.drivers', return_value=['SQL Server']), patch('db.pyodbc.connect') as connect:
            get_connection()
            self.assertIn('DRIVER={SQL Server};', connect.call_args.args[0])

    def test_configured_driver_used_with_both_authentication_modes(self):
        for trusted in ('yes', 'no'):
            with patch.dict(os.environ, DB_DRIVER='SQL Server', DB_SERVER='test', DB_DATABASE='test', DB_USERNAME='test', DB_PASSWORD='test', DB_TRUSTED_CONNECTION=trusted), patch('db.pyodbc.drivers', return_value=['SQL Server']), patch('db.pyodbc.connect') as connect:
                get_connection()
                self.assertIn('DRIVER={SQL Server};', connect.call_args.args[0])
                self.assertEqual('Trusted_Connection=yes;' in connect.call_args.args[0], trusted == 'yes')

    def test_empty_driver_defaults_to_17(self):
        with patch.dict(os.environ, DB_DRIVER='', DB_SERVER='test', DB_DATABASE='test', DB_TRUSTED_CONNECTION='yes'), patch('db.pyodbc.drivers', return_value=['ODBC Driver 17 for SQL Server']), patch('db.pyodbc.connect') as connect:
            get_connection()
            self.assertIn('DRIVER={ODBC Driver 17 for SQL Server};', connect.call_args.args[0])

    def test_missing_driver_lists_available_drivers_without_connecting(self):
        with patch.dict(os.environ, DB_DRIVER='Missing', DB_SERVER='test', DB_DATABASE='test', DB_TRUSTED_CONNECTION='yes'), patch('db.pyodbc.drivers', return_value=['SQL Server']), patch('db.pyodbc.connect') as connect:
            with self.assertRaisesRegex(ValueError, 'DB_DRIVER.*SQL Server'):
                get_connection()
            connect.assert_not_called()

class ErpWebTests(unittest.TestCase):
    def test_database_messages_distinguish_cause_without_credentials(self):
        for code in ('08001','28000','IM002','HYT00','42000'):
            message = database_error_message(pyodbc.Error(code, 'PWD=senha-secreta;UID=usuario-secreto'))
            self.assertIn(code,message)
            self.assertNotIn('senha-secreta',message)
            self.assertNotIn('usuario-secreto',message)

    def setUp(self):
        self.app = create_app()
        self.client = self.app.test_client()
        self.headers = {'X-Session-Token': self.app.config['SESSION_TOKEN']}
        self.data = dict(doc_type='CTE', codigo='123', descarga_ini='2026-09-14T08:00', descarga_fim='2026-09-14T12:00', carga_manual=False, taxa_hora='80,61')

    def test_authentication(self):
        self.assertEqual(self.client.post('/gerar', json=self.data).status_code, 403)
        self.assertEqual(self.client.post('/heartbeat', headers=self.headers).status_code, 200)

    def test_missing_webfile_never_queries_or_falls_back(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, ESTADIA_ERP_WEB='1', WEBFILE_PATH=str(Path(temp)/'absent')), patch('erp_web_app.processar_estadia') as process:
            response = self.client.post('/gerar', json=self.data, headers=self.headers)
            self.assertEqual(response.status_code, 400)
            self.assertIn('WebFile', response.json['error'])
            process.assert_not_called()
            self.assertEqual(list(Path(temp).iterdir()), [])

    def test_cte_and_ost_write_workbook_to_redirected_destination(self):
        base = dict(DATA_CADASTRO=datetime(2026,9,14,8), FRETE_PESO=100, NUMERO_CTE=123, CODIGO=123, DES_NOME='TESTE', PLACA='TEST123', REM_NOME='ORIGEM')
        items = [dict(NOTA_FISCAL='456', REFERENCIA='789', PRODUTO_DESCRICAO='TESTE')]
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, ESTADIA_ERP_WEB='1', WEBFILE_PATH=temp), patch('db.fetch_data_cte', return_value=(base,items)), patch('db.fetch_data_ost', return_value=(base,items)):
            for kind in ('CTE','OST'):
                response = self.client.post('/gerar', json={**self.data,'doc_type':kind,'aliquota':'2'}, headers=self.headers)
                self.assertEqual(response.status_code, 200, response.json)
                path = Path(temp)/response.json['filename']
                workbook = load_workbook(path)
                self.assertEqual(workbook.active['B3'].value, '456')
                self.assertEqual(workbook.active['Y3'].value, 80.61)
                workbook.close()

    def test_write_failure_is_not_success(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, ESTADIA_ERP_WEB='1', WEBFILE_PATH=temp), patch('erp_web_app.processar_estadia', side_effect=PermissionError):
            self.assertEqual(self.client.post('/gerar', json=self.data, headers=self.headers).status_code,400)

    def test_bad_dates_rejected_before_database(self):
        with patch('erp_web_app.processar_estadia') as process:
            data={**self.data,'descarga_fim':'2026-09-13T12:00'}
            self.assertEqual(self.client.post('/gerar',json=data,headers=self.headers).status_code,400)
            process.assert_not_called()

if __name__ == '__main__':
    unittest.main()
