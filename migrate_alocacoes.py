from app import app, db
from models import ProfessorAlocacao

def migrate():
    with app.app_context():
        # Using db.create_all() will create tables that don't exist yet, 
        # but it's safe to call on existing DBs
        print("Criando tabela professor_alocacao...")
        ProfessorAlocacao.__table__.create(db.engine, checkfirst=True)
        print("Tabela criada com sucesso!")

if __name__ == "__main__":
    migrate()
