"""Teste somente leitura da configuração externa, sem imprimir credenciais."""
import sys
from dotenv import load_dotenv

if __name__ == '__main__':
    load_dotenv(sys.argv[1] if len(sys.argv) > 1 else '.env', override=True)
    import pyodbc
    from db import get_connection
    try:
        connection = get_connection()
        try:
            assert connection.execute('SELECT 1').fetchone()[0] == 1
            print('Conexão e consulta de leitura: OK')
        finally:
            connection.close()
    except pyodbc.Error as exc:
        from erp_web_app import database_error_message
        print(database_error_message(exc))
        sys.exit(1)
