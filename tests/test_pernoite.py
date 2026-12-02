import unittest
from datetime import datetime
from unittest.mock import patch
from calculator import split_stay_into_chunks, calcular_linha
from erp_web_app import create_app, validate

class PernoiteTests(unittest.TestCase):
    def test_initial_night_becomes_daytime_with_single_tolerance(self):
        start, end = datetime(2026,9,15,4), datetime(2026,9,15,10)
        normal = split_stay_into_chunks(start,end,352,150)
        ignored = split_stay_into_chunks(start,end,352,150,True)
        self.assertEqual(sum(x['valor'] for x in normal), 502)
        self.assertEqual(len(ignored),1)
        self.assertEqual(ignored[0]['valor'],450)
        self.assertEqual(ignored[0]['type'],'DAYTIME')

    def test_later_nights_and_22_boundary_still_charged(self):
        for end in (datetime(2026,9,15,22), datetime(2026,9,16,8)):
            chunks=split_stay_into_chunks(datetime(2026,9,15,4),end,352,150,True)
            nights=[x for x in chunks if x['type']=='PERNOITE']
            self.assertEqual(len(nights),1)
            self.assertEqual(nights[0]['valor'],352)

    def test_flags_independent_for_cte_and_ost_with_new_rates(self):
        base={'DATA_CADASTRO':datetime(2026,9,15,5),'FRETE_PESO':1000}
        for kind in ('CTE','OST'):
            for rate in (150,157.5):
                for carga,descarga in ((False,False),(True,False),(False,True),(True,True)):
                    params={'descarga_ini':'15/09/2026 04:00','descarga_fim':'15/09/2026 10:00','taxa_hora':rate,'aliquota':'2','ignorar_pernoite_carga':carga,'ignorar_pernoite_descarga':descarga}
                    rows=calcular_linha(base,{},kind,params)
                    self.assertEqual(sum(r['Estadia_Embarcador_Carga'] for r in rows),0 if carga else 352)
                    self.assertEqual(sum(r['Estadia_Cliente_Descarga'] for r in rows),3*rate if descarga else 352+rate)

    def test_page_and_request_include_both_options(self):
        app=create_app()
        token=app.config['SESSION_TOKEN']
        client=app.test_client()
        html=client.get('/?token='+token).text
        for value in ('Cliente B','CLIENTE_A','ignorar_pernoite_carga','ignorar_pernoite_descarga'):
            self.assertIn(value,html)
        data={'doc_type':'CTE','codigo':'123','descarga_ini':'2026-09-15T04:00','descarga_fim':'2026-09-15T10:00','taxa_hora':'157.50','ignorar_pernoite_carga':True,'ignorar_pernoite_descarga':False}
        with patch('erp_web_app.output_dir'),patch('erp_web_app.processar_estadia',return_value='test.xlsx') as process:
            response=client.post('/gerar',json=data,headers={'X-Session-Token':token})
            self.assertEqual(response.status_code,200)
            params=process.call_args.args[0]
            self.assertTrue(params['ignorar_pernoite_carga'])
            self.assertFalse(params['ignorar_pernoite_descarga'])
        self.assertFalse(validate({**data,'ignorar_pernoite_carga':'false'})['ignorar_pernoite_carga'])

if __name__=='__main__':
    unittest.main()
