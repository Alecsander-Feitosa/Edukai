import sqlite3
import os

db_path = os.path.join(os.path.dirname(__file__), 'edukai.db')

def migrate():
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    try:
        cursor.execute("ALTER TABLE exercicio ADD COLUMN bncc VARCHAR(50)")
        print("Coluna 'bncc' adicionada à tabela 'exercicio'.")
    except sqlite3.OperationalError as e:
        print(f"Aviso (exercicio): {e}")

    try:
        cursor.execute("ALTER TABLE etapa_trilha ADD COLUMN bncc VARCHAR(50)")
        print("Coluna 'bncc' adicionada à tabela 'etapa_trilha'.")
    except sqlite3.OperationalError as e:
        print(f"Aviso (etapa_trilha): {e}")

    conn.commit()
    conn.close()

if __name__ == '__main__':
    migrate()
