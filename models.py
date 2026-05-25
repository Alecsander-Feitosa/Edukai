from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

db = SQLAlchemy()

class Escola(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    dominio = db.Column(db.String(100), unique=True, nullable=False)
    plano = db.Column(db.String(50), nullable=False)
    status = db.Column(db.String(50), default='Setup')
    cor_tema = db.Column(db.String(50), nullable=False)
    logo = db.Column(db.String(255), nullable=True)
    mensagem_boas_vindas = db.Column(db.Text, nullable=True)
    municipio = db.Column(db.String(100), nullable=True, default="Não informado")
    nome_pontos = db.Column(db.String(50), default="Pontos")

class Premio(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    escola_id = db.Column(db.Integer, db.ForeignKey('escola.id'), nullable=False)
    titulo = db.Column(db.String(150), nullable=False)
    descricao = db.Column(db.Text, nullable=True)
    tipo = db.Column(db.String(20), nullable=False) # 'aluno' ou 'turma'
    periodo = db.Column(db.String(50), nullable=False) # 'mensal', 'anual', etc
    imagem_url = db.Column(db.String(500), nullable=True)
    
    escola = db.relationship('Escola', backref='premios')

class Usuario(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    senha_hash = db.Column(db.String(255), nullable=False)
    papel = db.Column(db.String(20), nullable=False)
    escola_id = db.Column(db.Integer, db.ForeignKey('escola.id'), nullable=True)
    turma_id = db.Column(db.Integer, nullable=True)
    ofensiva = db.Column(db.Integer, default=0)
    pontos = db.Column(db.Integer, default=0)
    escola = db.relationship('Escola', backref='usuarios')

    def set_senha(self, senha):
        self.senha_hash = generate_password_hash(senha)

    def check_senha(self, senha):
        return check_password_hash(self.senha_hash, senha)

class Turma(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    serie = db.Column(db.String(50), nullable=False)
    escola_id = db.Column(db.Integer, db.ForeignKey('escola.id'), nullable=False)
    professor_id = db.Column(db.Integer, db.ForeignKey('usuario.id'), nullable=True)
    escola = db.relationship('Escola', backref='turmas')
    professor = db.relationship('Usuario', foreign_keys=[professor_id])

    @property
    def alunos(self):
        return Usuario.query.filter_by(turma_id=self.id, papel='aluno').all()

    @property
    def total_alunos(self):
        return Usuario.query.filter_by(turma_id=self.id, papel='aluno').count()

class Disciplina(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    cor = db.Column(db.String(20), nullable=False)
    escola_id = db.Column(db.Integer, db.ForeignKey('escola.id'), nullable=False)
    escola = db.relationship('Escola', backref='disciplinas')

class Exercicio(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    titulo = db.Column(db.String(200), nullable=False)
    disciplina_id = db.Column(db.Integer, db.ForeignKey('disciplina.id'), nullable=False)
    turma_id = db.Column(db.Integer, db.ForeignKey('turma.id'), nullable=True)
    aluno_id = db.Column(db.Integer, db.ForeignKey('usuario.id'), nullable=True)
    criado_por = db.Column(db.Integer, db.ForeignKey('usuario.id'), nullable=True)
    questoes = db.Column(db.Text, nullable=False)
    data_criacao = db.Column(db.DateTime, default=datetime.utcnow)
    data_entrega = db.Column(db.DateTime, nullable=True)
    vale_pontos = db.Column(db.Boolean, default=True)
    bncc = db.Column(db.String(50), nullable=True)
    disciplina = db.relationship('Disciplina', backref='exercicios')
    turma = db.relationship('Turma', backref='exercicios')
    professor = db.relationship('Usuario', foreign_keys=[criado_por])
    aluno = db.relationship('Usuario', foreign_keys=[aluno_id], backref='exercicios_personalizados')

class Resposta(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    aluno_id = db.Column(db.Integer, db.ForeignKey('usuario.id'), nullable=False)
    exercicio_id = db.Column(db.Integer, db.ForeignKey('exercicio.id'), nullable=False)
    respostas_json = db.Column(db.Text, nullable=False)
    nota = db.Column(db.Float, nullable=False)
    acertos = db.Column(db.Integer, default=0)
    total = db.Column(db.Integer, default=0)
    data = db.Column(db.DateTime, default=datetime.utcnow)
    aluno = db.relationship('Usuario', backref='respostas')
    exercicio = db.relationship('Exercicio', backref='respostas')

class PlanoAula(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    professor_id = db.Column(db.Integer, db.ForeignKey('usuario.id'), nullable=False)
    tema = db.Column(db.String(200), nullable=False)
    conteudo_gerado = db.Column(db.Text, nullable=False)
    data = db.Column(db.DateTime, default=datetime.utcnow)
    professor = db.relationship('Usuario', backref='planos_aula')

class MensagemTutor(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    aluno_id = db.Column(db.Integer, db.ForeignKey('usuario.id'), nullable=False)
    mensagem = db.Column(db.Text, nullable=False)
    is_bot = db.Column(db.Boolean, default=False)
    data = db.Column(db.DateTime, default=datetime.utcnow)
    aluno = db.relationship('Usuario', backref='mensagens_tutor')

class Trilha(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False) # Ex: "Jornada da Matemática Básica"
    disciplina_id = db.Column(db.Integer, db.ForeignKey('disciplina.id'), nullable=False)
    escola_id = db.Column(db.Integer, db.ForeignKey('escola.id'), nullable=False)
    ativa = db.Column(db.Boolean, default=True)
    tipo_periodo = db.Column(db.String(50), nullable=True) # Ex: "1º Bimestre", "Trimestre 2"
    data_inicio = db.Column(db.DateTime, nullable=True)
    data_fim = db.Column(db.DateTime, nullable=True)
    disciplina = db.relationship('Disciplina', backref='trilhas')

class EtapaTrilha(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    trilha_id = db.Column(db.Integer, db.ForeignKey('trilha.id'), nullable=False)
    ordem = db.Column(db.Integer, nullable=False) # 1, 2, 3...
    titulo = db.Column(db.String(200), nullable=False) # Ex: "O que são frações?"
    conteudo_teorico = db.Column(db.Text, nullable=True) # Pode ser gerado pela IA
    exercicio_id = db.Column(db.Integer, db.ForeignKey('exercicio.id'), nullable=True)
    nota_minima = db.Column(db.Float, default=6.0) # Nota para desbloquear a próxima etapa
    trilha = db.relationship('Trilha', backref='etapas')
    is_reforco = db.Column(db.Boolean, default=False)
    bncc = db.Column(db.String(50), nullable=True)
    video_url = db.Column(db.String(500), nullable=True)
    pdf_url = db.Column(db.String(500), nullable=True)
    imagem_url = db.Column(db.String(500), nullable=True)
    exercicio = db.relationship('Exercicio')

class LiberacaoEtapa(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    etapa_id = db.Column(db.Integer, db.ForeignKey('etapa_trilha.id'), nullable=False)
    turma_id = db.Column(db.Integer, db.ForeignKey('turma.id'), nullable=False)
    data_liberacao = db.Column(db.DateTime, default=datetime.utcnow)
    etapa = db.relationship('EtapaTrilha', backref='liberacoes')
    turma = db.relationship('Turma', backref='liberacoes_etapa')

class ProgressoTrilha(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    aluno_id = db.Column(db.Integer, db.ForeignKey('usuario.id'), nullable=False)
    etapa_id = db.Column(db.Integer, db.ForeignKey('etapa_trilha.id'), nullable=False) # <--- CORRIGIDO
    status = db.Column(db.String(20), default='cursando')
    nota_obtida = db.Column(db.Float, nullable=True)
    data_conclusao = db.Column(db.DateTime, nullable=True)
    
    aluno = db.relationship('Usuario', backref='progressos_trilha')
    etapa = db.relationship('EtapaTrilha', backref='progressos')

class ProfessorAlocacao(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    professor_id = db.Column(db.Integer, db.ForeignKey('usuario.id'), nullable=False)
    turma_id = db.Column(db.Integer, db.ForeignKey('turma.id'), nullable=False)
    disciplina_id = db.Column(db.Integer, db.ForeignKey('disciplina.id'), nullable=False)
    
    professor = db.relationship('Usuario', foreign_keys=[professor_id], backref='alocacoes_prof')
    turma = db.relationship('Turma', backref='professores_alocados')
    disciplina = db.relationship('Disciplina', backref='professores_alocados')
    