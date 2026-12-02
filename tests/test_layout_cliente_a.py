import os
import tempfile
import unittest
from datetime import datetime, time
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from openpyxl import load_workbook
from db import processar_estadia
from erp_web_app import create_app, validate

# Dados fictícios de um CT-e no layout do Cliente A.
BASE = dict(NUMERO_CTE=900372, CODIGO=10001, DATA_CADASTRO=datetime(2026, 9, 1, 14, 38), FRETE_PESO=Decimal('3000.00'),
            FRETE_TOTAL=Decimal('3000.00'), PLACA='ABC1D23', REM_NOME='INDUSTRIA QUIMICA EXEMPLO LTDA',
            COLETA_CIDADE='CIDADE A', COLETA_UF='SP',
            DES_NOME='DISTRIBUIDORA EXEMPLO LTDA', DES_CIDADE='CIDADE B', DES_UF='SP')
ITEMS = [dict(NOTA_FISCAL='70001', REFERENCIA='5100000001/4500000001', PRODUTO_DESCRICAO='RESINA EXEMPLO 100')]
PARAMS = dict(doc_type='CTE', codigo='900372', descarga_ini='02/09/2026 08:06', descarga_fim='02/09/2026 15:50',
              carga_manual=False, carga_ini=None, carga_fim=None, aliquota=None, taxa_hora=157.5,
              ignorar_pernoite_carga=False, ignorar_pernoite_descarga=False, layout='CLIENTE_A')


class LayoutClienteATests(unittest.TestCase):
    def gerar(self, itens=ITEMS, **extra):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        with patch.dict(os.environ, ESTADIA_ERP_WEB='1', WEBFILE_PATH=temp.name), \
                patch('db.fetch_data_cte', return_value=(BASE, itens)), patch('db.fetch_data_ost', return_value=(BASE, itens)):
            nome = processar_estadia({**PARAMS, **extra})
        book = load_workbook(Path(temp.name) / nome)
        self.addCleanup(book.close)
        return nome, book.active

    def test_exemplo_com_formulas_com_formulas(self):
        nome, ws = self.gerar()
        self.assertEqual(nome, 'Estadias CLIENTE_A - DISTRIBUIDORA EXEMPLO LTDA NF 70001.xlsx')
        esperado = {'A4': 'TRANSPORTADORA EXEMPLO LTDA', 'B4': 'RESINA EXEMPLO 100', 'C4': 'CIDADE A/SP',
                    'D4': BASE['DES_NOME'], 'E4': 'CIDADE B/SP', 'G4': 900372, 'H4': 3000.0,
                    'I4': '5100000001/4500000001', 'J4': 70001, 'K4': time(3, 0), 'L4': 157.5,
                    'S4': datetime(2026, 9, 2, 8, 6), 'T4': datetime(2026, 9, 2, 15, 50),
                    'U4': '=T4-S4', 'V4': '=U4*24-3', 'W4': '=IF(V4>0,V4*L4,0)',
                    'X4': 'VEÍCULO AGUARDANDO A DESCARGA', 'Y4': '=Q4+W4', 'AA4': 0.12, 'AB4': '=Y4/(1-AA4)'}
        for celula, valor in esperado.items():
            self.assertEqual(ws[celula].value, valor, celula)
        # Sem carga manual o carregamento fica em branco
        for col in 'MNOPQR':
            self.assertIsNone(ws[f'{col}4'].value, col)
        self.assertIsNone(ws['A5'].value)

    def test_carga_manual_preenche_carregamento(self):
        _, ws = self.gerar(carga_manual=True, carga_ini='01/09/2026 09:30', carga_fim='01/09/2026 15:04')
        self.assertEqual(ws['M4'].value, datetime(2026, 9, 1, 9, 30))
        self.assertEqual(ws['Q4'].value, '=IF(P4>0,P4*L4,0)')
        self.assertEqual(ws['R4'].value, 'VEÍCULO AGUARDANDO O CARREGAMENTO')

    def test_sem_excedente_nao_justifica(self):
        _, ws = self.gerar(descarga_fim='02/09/2026 10:00')
        self.assertIsNone(ws['X4'].value)

    def test_pernoite_grava_valores_e_total(self):
        _, ws = self.gerar(descarga_ini='02/09/2026 20:00', descarga_fim='03/09/2026 08:00')
        # 20h-22h (dentro da franquia), pernoite, 06h-08h (sem franquia)
        pernoite = round(3000.00 * 0.40 * 0.88, 2)
        self.assertEqual([ws[f'V{r}'].value for r in (4, 5, 6)], [-1.0, 'PERNOITE', 2.0])
        self.assertEqual([ws[f'W{r}'].value for r in (4, 5, 6)], [0.0, pernoite, 315.0])
        self.assertEqual(ws['X7'].value, 'TOTAL')
        self.assertEqual(ws['Y7'].value, '=SUM(Y4:Y6)')
        self.assertEqual(ws['AB7'].value, '=SUM(AB4:AB6)')
        self.assertEqual(ws['A6'].value, 'TRANSPORTADORA EXEMPLO LTDA')

    def test_ost_usa_aliquota_informada_e_codigo_da_ost(self):
        _, ws = self.gerar(doc_type='OST', aliquota='7')
        self.assertEqual(ws['G4'].value, 10001)
        self.assertAlmostEqual(ws['AA4'].value, 0.07)

    def test_muitas_nfs_encurtam_nome_do_arquivo(self):
        itens = [dict(NOTA_FISCAL=str(70000 + i), REFERENCIA='X', PRODUTO_DESCRICAO='P') for i in range(40)]
        nome, ws = self.gerar(itens)
        self.assertTrue(nome.endswith('NF 70000 e mais 39.xlsx'), nome)
        self.assertTrue(ws['J4'].value.startswith('70000, 70001'))

    def test_layout_padrao_continua_igual(self):
        nome, ws = self.gerar(layout='PADRAO')
        self.assertTrue(nome.startswith('Estadias DISTRIBUIDORA'))
        self.assertEqual(ws['B3'].value, '70001')

    def test_erp_web_valida_layout(self):
        base = dict(doc_type='CTE', codigo='1', descarga_ini='2026-09-02T08:00', descarga_fim='2026-09-02T12:00', taxa_hora='157.50')
        self.assertEqual(validate(base)['layout'], 'PADRAO')
        self.assertEqual(validate({**base, 'layout': 'CLIENTE_A'})['layout'], 'CLIENTE_A')
        with self.assertRaises(ValueError):
            validate({**base, 'layout': 'OUTRO'})
        app = create_app()
        html = app.test_client().get('/?token=' + app.config['SESSION_TOKEN']).text
        self.assertIn('data-layout="CLIENTE_A"', html)


if __name__ == '__main__':
    unittest.main()
