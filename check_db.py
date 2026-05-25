import sqlite3
conn = sqlite3.connect('instance/edukai.db')
c = conn.cursor()
c.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [r[0] for r in c.fetchall()]
print("Tabelas:", tables)
if 'exercicio' in tables:
    c.execute("PRAGMA table_info(exercicio)")
    cols = [r[1] for r in c.fetchall()]
    print("Colunas exercicio:", cols)
if 'usuario' in tables:
    c.execute("SELECT nome, email, papel FROM usuario LIMIT 10")
    print("Usuarios:", c.fetchall())
conn.close()
