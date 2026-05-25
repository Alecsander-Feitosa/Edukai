import os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.chdir(os.path.dirname(__file__))

from app import app, db
from seed import seed_database

with app.app_context():
    print("A apagar a base de dados antiga (se existir)...")
    db.drop_all() # <-- Adicione esta linha para destruir tudo o que é antigo!
    
    print("A criar tabelas novas...")
    db.create_all()
    
    print("A aplicar os dados de teste...")
    seed_database()
    
    from models import Escola
    print("Escolas criadas:", Escola.query.count())
    print("Tudo pronto! Pode iniciar o app.py.")