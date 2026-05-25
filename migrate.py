import sqlite3
import os

db_path = r'C:\Users\Micro\Desktop\edu_venv\var\__main__-instance\edukai.db'
print("DB path:", db_path)
print("Size:", os.path.getsize(db_path))

conn = sqlite3.connect(db_path)
c = conn.cursor()
c.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [r[0] for r in c.fetchall()]
print("Tables:", tables)

if 'exercicio' in tables:
    c.execute("PRAGMA table_info(exercicio)")
    cols = [r[1] for r in c.fetchall()]
    print("exercicio cols:", cols)
    
    if 'data_entrega' not in cols:
        c.execute("ALTER TABLE exercicio ADD COLUMN data_entrega DATETIME")
        print("Added: data_entrega")
    if 'vale_pontos' not in cols:
        c.execute("ALTER TABLE exercicio ADD COLUMN vale_pontos BOOLEAN DEFAULT 1")
        print("Added: vale_pontos")
    conn.commit()
    print("Migration done!")
else:
    print("exercicio table not found!")

if 'usuario' in tables:
    c.execute("SELECT nome, email, papel FROM usuario LIMIT 5")
    print("Users:", c.fetchall())

conn.close()
print("All done.")
