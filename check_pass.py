import sqlite3, os
from werkzeug.security import check_password_hash, generate_password_hash

db_path = r'C:\Users\Micro\Desktop\edu_venv\var\__main__-instance\edukai.db'
conn = sqlite3.connect(db_path)
c = conn.cursor()
c.execute("SELECT nome, email, senha_hash FROM usuario WHERE email='alecsander@aluno.eduk.ai'")
row = c.fetchone()
if row:
    print("Found:", row[0], row[1])
    print("Hash:", row[2][:50], "...")
    ok = check_password_hash(row[2], "123456")
    print("Password 123456 correct:", ok)
else:
    print("User not found")
conn.close()
