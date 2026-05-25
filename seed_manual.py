import sqlite3
import os
import json
from werkzeug.security import generate_password_hash

db_path = r'C:\Users\Micro\Desktop\edu_venv\var\__main__-instance\edukai.db'
conn = sqlite3.connect(db_path)
c = conn.cursor()

# Verificar se já tem dados
c.execute("SELECT COUNT(*) FROM escola")
count = c.fetchone()[0]
print("Escolas:", count)

if count > 0:
    print("Banco ja populado!")
    c.execute("SELECT nome, email, papel FROM usuario LIMIT 10")
    print("Users:", c.fetchall())
    conn.close()
    exit()

# Inserir dados de seed
print("Populando banco...")

# Escolas
c.execute("INSERT INTO escola (nome, dominio, plano, status, cor_tema) VALUES (?, ?, ?, ?, ?)",
    ("Colégio Santa Maria", "santamaria.eduk.ai", "Premium", "Ativo", "blue"))
e1_id = c.lastrowid

c.execute("INSERT INTO escola (nome, dominio, plano, status, cor_tema) VALUES (?, ?, ?, ?, ?)",
    ("Instituto Montessori", "montessori.eduk.ai", "Básico", "Setup", "slate"))
e2_id = c.lastrowid

# Admin
admin_hash = generate_password_hash("123456")
c.execute("INSERT INTO usuario (nome, email, senha_hash, papel, escola_id, ofensiva, moedas) VALUES (?, ?, ?, ?, ?, ?, ?)",
    ("Administrador", "admin@eduk.ai", admin_hash, "admin", None, 0, 0))

# Diretora
c.execute("INSERT INTO usuario (nome, email, senha_hash, papel, escola_id, ofensiva, moedas) VALUES (?, ?, ?, ?, ?, ?, ?)",
    ("Maria Santos", "diretora@santamaria.eduk.ai", admin_hash, "diretoria", e1_id, 0, 0))

# Professores
c.execute("INSERT INTO usuario (nome, email, senha_hash, papel, escola_id, ofensiva, moedas) VALUES (?, ?, ?, ?, ?, ?, ?)",
    ("Roberto Silva", "roberto@santamaria.eduk.ai", admin_hash, "professor", e1_id, 0, 0))
prof1_id = c.lastrowid

c.execute("INSERT INTO usuario (nome, email, senha_hash, papel, escola_id, ofensiva, moedas) VALUES (?, ?, ?, ?, ?, ?, ?)",
    ("Ana Costa", "ana@santamaria.eduk.ai", admin_hash, "professor", e1_id, 0, 0))
prof2_id = c.lastrowid

# Turmas
c.execute("INSERT INTO turma (nome, serie, escola_id, professor_id) VALUES (?, ?, ?, ?)",
    ("8º Ano A", "8º Ano", e1_id, prof1_id))
t1_id = c.lastrowid

c.execute("INSERT INTO turma (nome, serie, escola_id, professor_id) VALUES (?, ?, ?, ?)",
    ("9º Ano B", "9º Ano", e1_id, prof2_id))
t2_id = c.lastrowid

# Disciplinas
c.execute("INSERT INTO disciplina (nome, cor, escola_id) VALUES (?, ?, ?)", ("Matemática", "blue", e1_id))
d1_id = c.lastrowid
c.execute("INSERT INTO disciplina (nome, cor, escola_id) VALUES (?, ?, ?)", ("Português", "emerald", e1_id))
d2_id = c.lastrowid
c.execute("INSERT INTO disciplina (nome, cor, escola_id) VALUES (?, ?, ?)", ("Ciências", "purple", e1_id))
d3_id = c.lastrowid

# Alunos
alunos = [
    ("Alecsander Feitosa", "alecsander@aluno.eduk.ai", t1_id, 5, 450),
    ("Lucas Mendes", "lucas@aluno.eduk.ai", t1_id, 3, 280),
    ("Mariana Souza", "mariana@aluno.eduk.ai", t1_id, 7, 610),
    ("João Pedro", "joaopedro@aluno.eduk.ai", t1_id, 1, 120),
    ("Ana Oliveira", "ana.oliveira@aluno.eduk.ai", t2_id, 4, 340),
    ("Marcos Silva", "marcos@aluno.eduk.ai", t2_id, 2, 190),
]
for nome, email, turma_id, ofensiva, moedas in alunos:
    c.execute("INSERT INTO usuario (nome, email, senha_hash, papel, escola_id, turma_id, ofensiva, moedas) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (nome, email, admin_hash, "aluno", e1_id, turma_id, ofensiva, moedas))

# Exercícios demo
import datetime
now = datetime.datetime.utcnow().isoformat()
questoes1 = json.dumps([
    {"pergunta": "Qual é o resultado de 3/4 + 1/2?", "opcoes": ["1/6", "5/4", "3/8", "1/4"], "correta": 1},
    {"pergunta": "Simplifique a fração 8/12:", "opcoes": ["4/6", "2/3", "3/4", "1/2"], "correta": 1},
    {"pergunta": "Quanto é 2/5 × 3/4?", "opcoes": ["6/20", "5/9", "3/10", "6/9"], "correta": 2},
    {"pergunta": "Qual fração é equivalente a 0,75?", "opcoes": ["1/2", "2/3", "3/4", "4/5"], "correta": 2},
    {"pergunta": "Quanto é 1 - 2/3?", "opcoes": ["1/2", "1/3", "2/3", "1/4"], "correta": 1},
])
c.execute("INSERT INTO exercicio (titulo, disciplina_id, turma_id, criado_por, questoes, data_criacao, vale_pontos) VALUES (?, ?, ?, ?, ?, ?, ?)",
    ("Revisão de Frações", d1_id, t1_id, prof1_id, questoes1, now, 1))

questoes2 = json.dumps([
    {"pergunta": "Qual é a classe gramatical de 'rapidamente'?", "opcoes": ["Adjetivo", "Advérbio", "Substantivo", "Verbo"], "correta": 1},
    {"pergunta": "Identifique o sujeito: 'Os alunos estudaram.'", "opcoes": ["estudaram", "Os alunos", "alunos", "Os"], "correta": 1},
    {"pergunta": "Qual a forma correta?", "opcoes": ["Fazem 3 anos", "Faz 3 anos", "Faziam 3 anos", "Fez 3 anos"], "correta": 1},
])
c.execute("INSERT INTO exercicio (titulo, disciplina_id, turma_id, criado_por, questoes, data_criacao, vale_pontos) VALUES (?, ?, ?, ?, ?, ?, ?)",
    ("Atividade Semanal - Gramática", d2_id, t1_id, prof1_id, questoes2, now, 1))

conn.commit()
print("Seed aplicado com sucesso!")
c.execute("SELECT nome, email, papel FROM usuario LIMIT 10")
print("Users:", c.fetchall())
conn.close()
