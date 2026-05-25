import sqlite3

def migrate():
    conn = sqlite3.connect('edukai.db')
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS premio (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                escola_id INTEGER NOT NULL,
                titulo VARCHAR(150) NOT NULL,
                descricao TEXT,
                tipo VARCHAR(20) NOT NULL,
                periodo VARCHAR(50) NOT NULL,
                imagem_url VARCHAR(500),
                FOREIGN KEY(escola_id) REFERENCES escola(id)
            )
        """)
        print("Tabela premio criada.")
    except sqlite3.OperationalError as e:
        print("Erro ao criar premio:", e)

    conn.commit()
    conn.close()

if __name__ == "__main__":
    migrate()
