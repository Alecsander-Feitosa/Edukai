import json
from models import db, Escola, Usuario, Turma, Disciplina, Exercicio, Trilha, EtapaTrilha, ProgressoTrilha

def seed_database():
    if Escola.query.first():
        return

    # Escolas
    e1 = Escola(nome="Colégio Santa Maria", dominio="santamaria.eduk.ai", plano="Premium", status="Ativo", cor_tema="blue")
    e2 = Escola(nome="Instituto Montessori", dominio="montessori.eduk.ai", plano="Básico", status="Setup", cor_tema="slate")
    e3 = Escola(nome="Escola Caminho do Saber", dominio="caminhodosaber.eduk.ai", plano="Pro", status="Ativo", cor_tema="purple")
    e4 = Escola(nome="Liceu Tecnológico", dominio="liceutec.eduk.ai", plano="Enterprise", status="Ativo", cor_tema="emerald")
    db.session.add_all([e1, e2, e3, e4])
    db.session.flush()

    # Admin global
    admin = Usuario(nome="Administrador", email="admin@eduk.ai", papel="admin")
    admin.set_senha("123456")
    db.session.add(admin)

    # Diretora Escola 1
    dir1 = Usuario(nome="Maria Santos", email="diretora@santamaria.eduk.ai", papel="diretoria", escola_id=e1.id)
    dir1.set_senha("123456")
    db.session.add(dir1)

    # Professores Escola 1
    prof1 = Usuario(nome="Roberto Silva", email="roberto@santamaria.eduk.ai", papel="professor", escola_id=e1.id)
    prof1.set_senha("123456")
    prof2 = Usuario(nome="Ana Costa", email="ana@santamaria.eduk.ai", papel="professor", escola_id=e1.id)
    prof2.set_senha("123456")
    db.session.add_all([prof1, prof2])
    db.session.flush()

    # Turmas Escola 1
    t1 = Turma(nome="8º Ano A", serie="8º Ano", escola_id=e1.id, professor_id=prof1.id)
    t2 = Turma(nome="9º Ano B", serie="9º Ano", escola_id=e1.id, professor_id=prof2.id)
    db.session.add_all([t1, t2])
    db.session.flush()

    # Disciplinas Escola 1
    d1 = Disciplina(nome="Matemática", cor="blue", escola_id=e1.id)
    d2 = Disciplina(nome="Português", cor="emerald", escola_id=e1.id)
    d3 = Disciplina(nome="Ciências", cor="purple", escola_id=e1.id)
    db.session.add_all([d1, d2, d3])
    db.session.flush()

    # Alunos Escola 1 - Turma 8º Ano A
    alunos_data = [
        ("Alecsander Feitosa", "alecsander@aluno.eduk.ai", t1.id, 5, 450),
        ("Lucas Mendes", "lucas@aluno.eduk.ai", t1.id, 3, 280),
        ("Mariana Souza", "mariana@aluno.eduk.ai", t1.id, 7, 610),
        ("João Pedro", "joaopedro@aluno.eduk.ai", t1.id, 1, 120),
        ("Ana Oliveira", "ana.oliveira@aluno.eduk.ai", t2.id, 4, 340),
        ("Marcos Silva", "marcos@aluno.eduk.ai", t2.id, 2, 190),
    ]
    for nome, email, turma_id, ofensiva, moedas in alunos_data:
        a = Usuario(nome=nome, email=email, papel="aluno", escola_id=e1.id, turma_id=turma_id, ofensiva=ofensiva, moedas=moedas)
        a.set_senha("123456")
        db.session.add(a)

    # Exercício de demonstração
    questoes = json.dumps([
        {"pergunta": "Qual é o resultado de 3/4 + 1/2?", "opcoes": ["1/6", "5/4", "3/8", "1/4"], "correta": 1},
        {"pergunta": "Simplifique a fração 8/12:", "opcoes": ["4/6", "2/3", "3/4", "1/2"], "correta": 1},
        {"pergunta": "Quanto é 2/5 × 3/4?", "opcoes": ["6/20", "5/9", "3/10", "6/9"], "correta": 2},
        {"pergunta": "Qual fração é equivalente a 0,75?", "opcoes": ["1/2", "2/3", "3/4", "4/5"], "correta": 2},
        {"pergunta": "Quanto é 1 - 2/3?", "opcoes": ["1/2", "1/3", "2/3", "1/4"], "correta": 1},
    ])
    ex1 = Exercicio(titulo="Revisão de Frações", disciplina_id=d1.id, turma_id=t1.id, criado_por=prof1.id, questoes=questoes)

    questoes2 = json.dumps([
        {"pergunta": "Qual é a classe gramatical de 'rapidamente'?", "opcoes": ["Adjetivo", "Advérbio", "Substantivo", "Verbo"], "correta": 1},
        {"pergunta": "Identifique o sujeito: 'Os alunos estudaram.'", "opcoes": ["estudaram", "Os alunos", "alunos", "Os"], "correta": 1},
        {"pergunta": "Qual a forma correta?", "opcoes": ["Fazem 3 anos", "Faz 3 anos", "Faziam 3 anos", "Fez 3 anos"], "correta": 1},
    ])
    ex2 = Exercicio(titulo="Atividade Semanal - Gramática", disciplina_id=d2.id, turma_id=t1.id, criado_por=prof1.id, questoes=questoes2)
    db.session.add_all([ex1, ex2])
    db.session.flush()

    # Trilha de demonstração
    trilha_mat = Trilha(nome="Jornada das Frações", disciplina_id=d1.id, escola_id=e1.id)
    db.session.add(trilha_mat)
    db.session.flush()

    etapa1 = EtapaTrilha(trilha_id=trilha_mat.id, ordem=1, titulo="Introdução a Frações", conteudo_teorico="Uma fração representa partes de um todo.", exercicio_id=ex1.id, nota_minima=6.0)
    etapa2 = EtapaTrilha(trilha_id=trilha_mat.id, ordem=2, titulo="Soma de Frações", conteudo_teorico="Para somar frações com mesmo denominador...", exercicio_id=None, nota_minima=6.0)
    etapa3 = EtapaTrilha(trilha_id=trilha_mat.id, ordem=3, titulo="Multiplicação de Frações", conteudo_teorico="Multiplicamos numerador com numerador...", exercicio_id=None, nota_minima=6.0)
    db.session.add_all([etapa1, etapa2, etapa3])
    db.session.flush()

    # Progresso para o Alecsander
    alecsander = Usuario.query.filter_by(email="alecsander@aluno.eduk.ai").first()
    if alecsander:
        prog1 = ProgressoTrilha(aluno_id=alecsander.id, etapa_id=etapa1.id, status='cursando')
        db.session.add(prog1)

    db.session.commit()
