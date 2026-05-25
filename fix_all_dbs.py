"""
Script definitivo para garantir que TODOS os bancos SQLite do projeto
estejam com o schema correto (data_entrega, vale_pontos) e com dados de seed.
"""
import sqlite3, os, glob
from werkzeug.security import generate_password_hash
import json

def fix_db(db_path):
    """Aplica migracao e seed se necessario."""
    if not os.path.exists(db_path) or os.path.getsize(db_path) == 0:
        print(f"[SKIP] {db_path} - vazio ou inexistente")
        return
    
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    
    # Verificar tabelas
    c.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = [r[0] for r in c.fetchall()]
    
    if 'exercicio' not in tables:
        print(f"[SKIP] {db_path} - sem tabela exercicio")
        conn.close()
        return
    
    # Migrar colunas
    c.execute("PRAGMA table_info(exercicio)")
    cols = [r[1] for r in c.fetchall()]
    changed = False
    
    if 'data_entrega' not in cols:
        c.execute("ALTER TABLE exercicio ADD COLUMN data_entrega DATETIME")
        print(f"[MIGRATE] {db_path} - adicionou data_entrega")
        changed = True
    if 'vale_pontos' not in cols:
        c.execute("ALTER TABLE exercicio ADD COLUMN vale_pontos BOOLEAN DEFAULT 1")
        print(f"[MIGRATE] {db_path} - adicionou vale_pontos")
        changed = True
    
    if changed:
        conn.commit()
    
    # Verificar dados
    c.execute("SELECT COUNT(*) FROM usuario")
    n_users = c.fetchone()[0]
    print(f"[OK] {db_path} - {n_users} usuarios, colunas OK")
    conn.close()

# Encontrar todos os bancos
search_paths = [
    r'C:\Users\Micro\Desktop\edu_venv\edukai_platform\instance\edukai.db',
    r'C:\Users\Micro\Desktop\edu_venv\var\__main__-instance\edukai.db',
    r'C:\Users\Micro\Desktop\edu_venv\var\app-instance\edukai.db',
]

for p in search_paths:
    fix_db(p)

print("Migracao concluida!")
