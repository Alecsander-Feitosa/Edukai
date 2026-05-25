import sqlite3

def migrate():
    conn = sqlite3.connect('edukai.db')
    cursor = conn.cursor()
    
    # Adiciona nome_pontos a Escola
    try:
        cursor.execute("ALTER TABLE escola ADD COLUMN nome_pontos VARCHAR(50) DEFAULT 'Pontos'")
        print("Coluna nome_pontos adicionada.")
    except sqlite3.OperationalError as e:
        print("Aviso escola:", e)

    # Renomeia moedas para pontos em Usuario
    try:
        cursor.execute("ALTER TABLE usuario RENAME COLUMN moedas TO pontos")
        print("Coluna moedas renomeada para pontos.")
    except sqlite3.OperationalError as e:
        print("Aviso usuario:", e)
        
    conn.commit()
    conn.close()

if __name__ == "__main__":
    migrate()
