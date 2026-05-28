"""Lista drivers ODBC instalados. Use para preencher DB_ODBC_DRIVER no .env se precisar."""

import pyodbc

for d in pyodbc.drivers():
    print(d)
