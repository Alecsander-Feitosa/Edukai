from flask import Flask, render_template, request, redirect, url_for, flash, session, g
from sqlalchemy.exc import IntegrityError
from werkzeug.local import LocalProxy
from functools import wraps
from datetime import datetime
import json
import os
import time
import re
from dotenv import load_dotenv
import google.generativeai as genai
from datetime import datetime, timezone

load_dotenv()
if os.getenv("GEMINI_API_KEY"):
    genai.configure(api_key=os.environ["GEMINI_API_KEY"])

from models import db, Escola, Usuario, Turma, Disciplina, Exercicio, Resposta, PlanoAula, MensagemTutor, Trilha, EtapaTrilha, ProgressoTrilha, LiberacaoEtapa, Premio, ProfessorAlocacao
from seed import seed_database

import os
basedir = os.path.abspath(os.path.dirname(__file__))

app = Flask(__name__)
app.secret_key = 'super_secret_key_edukai'
database_url = os.getenv('DATABASE_URL', 'sqlite:///' + os.path.join(basedir, 'edukai.db'))
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)
app.config['SQLALCHEMY_DATABASE_URI'] = database_url
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db.init_app(app)

color_map = {'blue': '#2563eb', 'emerald': '#10b981', 'purple': '#8b5cf6', 'rose': '#f43f5e', 'slate': '#1e293b'}

# --- HELPERS ---
# ==========================================================
# INSERIR DENTRO DA SECÇÃO # --- HELPERS --- NO app.py
# ==========================================================
from datetime import datetime, timezone

def gerar_reforco_ia_trilha(aluno_id, etapa_atual):
    """
    Invocado quando o aluno falha numa etapa. O Gemini gera uma mini-explicação
    e 3 questões cirúrgicas sobre a sua dificuldade.
    """
    user = db.session.get(Usuario, aluno_id)
    try:
        if os.getenv("GEMINI_API_KEY"):
            prompt = f"""
            O aluno {user.nome} falhou na etapa '{etapa_atual.titulo}'.
            Gere uma explicação curta, simples e ultra-didática (máx 2 parágrafos) focada na raiz dessa dificuldade.
            Em seguida, crie exatamente 3 questões de múltipla escolha muito simples para validação imediata.
            
            Retorne APENAS um objeto JSON válido seguindo estritamente este formato:
            {{
              "explicacao": "Texto da explicação aqui...",
              "questoes": [
                 {{"tipo": "multipla_escolha", "pergunta": "...", "opcoes": ["A", "B", "C", "D"], "correta": 0}}
              ]
            }}
            """
            model = genai.GenerativeModel('gemini-2.0-flash')
            response = model.generate_content(prompt)
            raw = response.text.strip()
            
            # Limpeza rápida com Regex para isolar o JSON
            match = re.search(r'\{.*\}', raw, re.DOTALL)
            if match:
                data = json.loads(match.group(0))
                
                # 1. Criar o exercício de reforço na BD
                novo_ex = Exercicio(
                    titulo=f"Recuperação IA: {etapa_atual.titulo}",
                    disciplina_id=etapa_atual.trilha.disciplina_id,
                    aluno_id=aluno_id,
                    questoes=json.dumps(data["questoes"]),
                    vale_pontos=False
                )
                db.session.add(novo_ex)
                db.session.flush() # Obtém o ID do exercício imediatamente
                
                # 2. Injetar uma Etapa de Reforço Dinâmica na trilha do aluno
                etapa_reforco = EtapaTrilha(
                    trilha_id=etapa_atual.trilha_id,
                    ordem=etapa_atual.ordem + 0.1, # Injeta logo a seguir à etapa atual
                    titulo=f"✨ Reforço Adaptativo: {etapa_atual.titulo}",
                    conteudo_teorico=data["explicacao"],
                    exercicio_id=novo_ex.id,
                    nota_minima=6.0,
                    is_reforco=True
                )
                db.session.add(etapa_reforco)
                db.session.flush()
                
                # 3. Define esta etapa de recuperação como ativa para o aluno
                progresso_ref = ProgressoTrilha(aluno_id=aluno_id, etapa_id=etapa_reforco.id, status='cursando')
                db.session.add(progresso_ref)
                db.session.commit()
    except Exception as e:
        print("Erro ao gerar trilha inteligente adaptativa:", e)
        db.session.rollback()

def avaliar_progresso_trilha(aluno_id, exercicio_id, nota_obtida):
    """
    Verifica se o exercício resolvido fazia parte de uma trilha e decide o próximo passo.
    """
    # Encontra se existe alguma etapa associada a este exercício
    etapa = EtapaTrilha.query.filter_by(exercicio_id=exercicio_id).first()
    if not etapa:
        return # Não faz parte de nenhuma trilha, ignora
        
    progresso = ProgressoTrilha.query.filter_by(aluno_id=aluno_id, etapa_id=etapa.id).first()
    if not progresso:
        progresso = ProgressoTrilha(aluno_id=aluno_id, etapa_id=etapa.id)
        db.session.add(progresso)
        
    progresso.nota_obtida = nota_obtida
    
    if nota_obtida >= etapa.nota_minima:
        progresso.status = 'concluida'
        progresso.data_conclusao = datetime.now(timezone.utc)
        
        # Encontra a próxima etapa da sequência lógica
        proxima = EtapaTrilha.query.filter(
            EtapaTrilha.trilha_id == etapa.trilha_id,
            EtapaTrilha.ordem > etapa.ordem
        ).order_by(EtapaTrilha.ordem.asc()).first()
        
        if proxima:
            # Desbloqueia a próxima etapa padrão
            ja_existe = ProgressoTrilha.query.filter_by(aluno_id=aluno_id, etapa_id=proxima.id).first()
            if not ja_existe:
                novo_progresso = ProgressoTrilha(aluno_id=aluno_id, etapa_id=proxima.id, status='cursando')
                db.session.add(novo_progresso)
    else:
        # Reprovado: Se já não for uma etapa de reforço, invoca a IA para criar uma
        if not etapa.is_reforco:
            progresso.status = 'retido'
            gerar_reforco_ia_trilha(aluno_id, etapa)
            
    db.session.commit()

def get_current_user():
    user_id = session.get('user_id')
    if user_id:
        return db.session.get(Usuario, user_id)
    return None

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('user_id'):
            flash('Faça login para acessar.', 'error')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            user = get_current_user()
            if not user or user.papel not in roles:
                flash('Acesso não autorizado.', 'error')
                return redirect(url_for('login'))
            return f(*args, **kwargs)
        return decorated
    return decorator


def get_config():
    default = {"nome": "EduK.AI", "cor_primaria": "#2563eb", "logo": None, "mensagem_boas_vindas": "Bem-vindo(a) à Plataforma.", "nome_pontos": "Pontos"}
    try:
        imp_id = session.get('impersonate_id')
        if imp_id:
            escola = db.session.get(Escola, imp_id)
            if escola:
                return {"id": escola.id, "nome": escola.nome, "cor_tema": escola.cor_tema,
                        "cor_primaria": color_map.get(escola.cor_tema, '#2563eb'),
                        "logo": escola.logo, "mensagem_boas_vindas": escola.mensagem_boas_vindas or f"Bem-vindo(a) ao {escola.nome}",
                        "nome_pontos": escola.nome_pontos or "Pontos",
                        "is_impersonating": True}
        user = get_current_user()
        if user and user.escola_id:
            escola = db.session.get(Escola, user.escola_id)
            if escola:
                return {"id": escola.id, "nome": escola.nome, "cor_tema": escola.cor_tema,
                        "cor_primaria": color_map.get(escola.cor_tema, '#2563eb'),
                        "logo": escola.logo, "mensagem_boas_vindas": escola.mensagem_boas_vindas or f"Bem-vindo(a) ao {escola.nome}",
                        "nome_pontos": escola.nome_pontos or "Pontos"}
    except:
        pass
    return default

def calcular_liga(pontos):
    p = pontos or 0
    if p < 1000:
        return {"nome": "Prata", "cor": "slate", "icone": "🥈", "proxima": 1000, "progresso": int((p / 1000) * 100), "atual": p, "meta_liga": 1000}
    elif p < 3000:
        return {"nome": "Ouro", "cor": "amber", "icone": "🥇", "proxima": 3000, "progresso": int(((p - 1000) / 2000) * 100), "atual": p, "meta_liga": 3000}
    elif p < 6000:
        return {"nome": "Platina", "cor": "teal", "icone": "💠", "proxima": 6000, "progresso": int(((p - 3000) / 3000) * 100), "atual": p, "meta_liga": 6000}
    else:
        return {"nome": "Diamante", "cor": "indigo", "icone": "💎", "proxima": None, "progresso": 100, "atual": p, "meta_liga": p}

config = LocalProxy(get_config)

@app.context_processor
def inject_globals():
    return dict(current_user=get_current_user())

# --- AUTH ---
@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        senha = request.form.get('senha', '')
        user = Usuario.query.filter_by(email=email).first()
        if user and user.check_senha(senha):
            session['user_id'] = user.id
            session['papel'] = user.papel
            flash(f'Bem-vindo(a), {user.nome}!', 'success')
            if user.papel == 'admin': return redirect(url_for('admin'))
            if user.papel == 'diretoria': return redirect(url_for('diretoria'))
            if user.papel == 'professor': return redirect(url_for('professor'))
            if user.papel == 'aluno': return redirect(url_for('aluno_home'))
        else:
            flash('E-mail ou senha incorretos.', 'error')
    return render_template('login.html', config=config)

@app.route('/logout')
def logout():
    session.clear()
    flash('Sessão encerrada.', 'success')
    return redirect(url_for('login'))

@app.route('/cadastro', methods=['GET', 'POST'])
def cadastro():
    if request.method == 'POST':
        escola_nome = request.form.get('escola_nome')
        municipio = request.form.get('escola_municipio')
        admin_nome = request.form.get('admin_nome')
        admin_email = request.form.get('admin_email')
        admin_senha = request.form.get('admin_senha')
        
        if Escola.query.filter_by(nome=escola_nome).first() or Usuario.query.filter_by(email=admin_email).first():
            flash('Escola ou e-mail já cadastrados!', 'error')
            return redirect(url_for('cadastro'))
            
        nova_escola = Escola(nome=escola_nome, dominio=f"{escola_nome.lower().replace(' ', '')}.eduk.ai", plano='Pro', cor_tema='blue', municipio=municipio)
        db.session.add(nova_escola)
        db.session.commit()
        
        novo_admin = Usuario(nome=admin_nome, email=admin_email, papel='diretoria', escola_id=nova_escola.id)
        novo_admin.set_senha(admin_senha)
        db.session.add(novo_admin)
        db.session.commit()
        
        flash('Cadastro realizado com sucesso! Faça login para começar.', 'success')
        return redirect(url_for('login'))
        
    return render_template('cadastro.html')

# --- ADMIN ---
@app.route('/dashboard/admin')
@login_required
@role_required('admin')
def admin():
    escolas = Escola.query.all()
    for e in escolas:
        e.total_alunos = Usuario.query.filter_by(escola_id=e.id, papel='aluno').count()
        e.total_profs = Usuario.query.filter_by(escola_id=e.id, papel='professor').count()
    total_alunos = sum(e.total_alunos for e in escolas)
    stats = {"escolas": len(escolas), "alunos_total": total_alunos, "mrr": "R$ 38.500"}
    return render_template('admin.html', config=config, stats=stats, escolas=escolas, active_page='admin')

@app.route('/dashboard/admin/escola', methods=['POST'])
@login_required
def criar_escola():
    nome = request.form.get('nome')
    dominio = request.form.get('dominio')
    plano = request.form.get('plano')
    cor_tema = request.form.get('cor_tema')
    if nome and dominio and plano and cor_tema:
        nova = Escola(nome=nome, dominio=f"{dominio}.eduk.ai", plano=plano, cor_tema=cor_tema, status='Setup')
        db.session.add(nova)
        try:
            db.session.commit()
            flash('Instituição criada com sucesso!', 'success')
        except IntegrityError:
            db.session.rollback()
            flash('Erro: Subdomínio já em uso.', 'error')
    else:
        flash('Erro: Preencha todos os campos.', 'error')
    return redirect(url_for('admin'))

@app.route('/dashboard/admin/escola/<int:id>/toggle', methods=['POST'])
@login_required
def toggle_escola(id):
    escola = Escola.query.get_or_404(id)
    escola.status = 'Ativo' if escola.status == 'Setup' else 'Setup'
    db.session.commit()
    flash(f'Status alterado para {escola.status}.', 'success')
    return redirect(url_for('admin'))

@app.route('/dashboard/admin/escola/<int:id>/delete', methods=['POST'])
@login_required
def delete_escola(id):
    escola = Escola.query.get_or_404(id)
    db.session.delete(escola)
    db.session.commit()
    flash(f'Escola "{escola.nome}" excluída.', 'success')
    return redirect(url_for('admin'))

@app.route('/dashboard/admin/impersonate/<int:id>')
@login_required
def impersonate(id):
    escola = Escola.query.get_or_404(id)
    session['impersonate_id'] = escola.id
    flash(f'Simulando: {escola.nome}', 'success')
    return redirect(url_for('diretoria'))

@app.route('/dashboard/admin/impersonate/clear')
@login_required
def clear_impersonate():
    session.pop('impersonate_id', None)
    flash('Simulação encerrada.', 'success')
    return redirect(url_for('admin'))

# --- DIRETORIA ---
@app.route('/diretoria')
@login_required
def diretoria():
    user = get_current_user()
    escola_id = session.get('impersonate_id') or (user.escola_id if user else None)
    turmas = Turma.query.filter_by(escola_id=escola_id).all() if escola_id else []
    alunos_escola = Usuario.query.filter_by(escola_id=escola_id, papel='aluno').all() if escola_id else []
    professores = Usuario.query.filter_by(escola_id=escola_id, papel='professor').all() if escola_id else []
    equipe = Usuario.query.filter(Usuario.escola_id == escola_id, Usuario.papel != 'admin').all() if escola_id else []
    trilhas = Trilha.query.filter_by(escola_id=escola_id).all() if escola_id else []
    respostas = Resposta.query.join(Usuario).filter(Usuario.escola_id == escola_id).all() if escola_id else []
    media = round(sum(r.nota for r in respostas) / len(respostas), 1) if respostas else 0
    risco = len([a for a in alunos_escola if any(r.nota < 6 for r in Resposta.query.filter_by(aluno_id=a.id).all())])
    alocacoes = ProfessorAlocacao.query.join(Usuario, ProfessorAlocacao.professor_id == Usuario.id).filter(Usuario.escola_id == escola_id).all() if escola_id else []
    
    # Dados Reais para Diretoria
    desempenho_disciplinas = []
    disciplinas_escola = Disciplina.query.filter_by(escola_id=escola_id).all() if escola_id else []
    for d in disciplinas_escola:
        resps_d = Resposta.query.join(Exercicio).filter(Exercicio.disciplina_id == d.id).all()
        if resps_d:
            media_d = round(sum(r.nota for r in resps_d) / len(resps_d), 1)
            risco_d = len([r for r in resps_d if r.nota < 6])
            desempenho_disciplinas.append({"nome": d.nome, "media": media_d, "tendencia": "up" if media_d >= 7 else "down", "risco": risco_d})

    alertas = []
    # Usando os resps reais para radar de risco
    for a in alunos_escola:
        resps = Resposta.query.filter_by(aluno_id=a.id).order_by(Resposta.data.desc()).limit(5).all()
        if resps:
            media_aluno = sum(r.nota for r in resps) / len(resps)
            if media_aluno < 6:
                turma = db.session.get(Turma, a.turma_id)
                severidade = "Alta" if media_aluno < 4 else "Média"
                alertas.append({"aluno": a.nome, "turma": turma.nome if turma else "—", "motivo": f"Média baixa recente ({round(media_aluno, 1)})", "severidade": severidade})
        elif a.ofensiva == 0:
            turma = db.session.get(Turma, a.turma_id)
            alertas.append({"aluno": a.nome, "turma": turma.nome if turma else "—", "motivo": "Ausência Crítica (0 dias de ofensiva)", "severidade": "Alta"})

    stats = {
        "media_geral": media or 0.0, 
        "alunos_risco": len(alertas), 
        "taxa_engajamento": f"{round(len([a for a in alunos_escola if a.ofensiva > 0]) / max(len(alunos_escola), 1) * 100)}%", 
        "turmas_ativas": len(turmas),
        "professores_ativos": len(professores)
    }

    return render_template('diretoria.html', config=config, stats=stats, alertas=alertas, turmas=turmas,
                           professores=professores, equipe=equipe, desempenho_disciplinas=desempenho_disciplinas,
                           trilhas=trilhas, disciplinas=disciplinas_escola, alocacoes=alocacoes, active_page='diretoria')

@app.route('/diretoria/alocacao', methods=['POST'])
@login_required
def criar_alocacao():
    user = get_current_user()
    escola_id = session.get('impersonate_id') or (user.escola_id if user else None)
    professor_id = request.form.get('professor_id')
    turma_id = request.form.get('turma_id')
    disciplina_id = request.form.get('disciplina_id')
    
    if professor_id and turma_id and disciplina_id and escola_id:
        # Check if already exists
        exists = ProfessorAlocacao.query.filter_by(professor_id=professor_id, turma_id=turma_id, disciplina_id=disciplina_id).first()
        if not exists:
            aloc = ProfessorAlocacao(professor_id=professor_id, turma_id=turma_id, disciplina_id=disciplina_id)
            db.session.add(aloc)
            db.session.commit()
            flash('Professor alocado com sucesso!', 'success')
        else:
            flash('Esta alocação já existe.', 'error')
    else:
        flash('Preencha todos os campos obrigatórios.', 'error')
    return redirect(url_for('diretoria'))

@app.route('/diretoria/alocacao/<int:id>/delete', methods=['POST'])
@login_required
def deletar_alocacao(id):
    user = get_current_user()
    escola_id = session.get('impersonate_id') or (user.escola_id if user else None)
    aloc = ProfessorAlocacao.query.get_or_404(id)
    # Check if this allocation belongs to this school
    if aloc.professor.escola_id == escola_id:
        db.session.delete(aloc)
        db.session.commit()
        flash('Alocação removida.', 'success')
    else:
        flash('Acesso negado.', 'error')
    return redirect(url_for('diretoria'))

@app.route('/diretoria/trilha', methods=['POST'])
@login_required
def criar_trilha():
    user = get_current_user()
    escola_id = session.get('impersonate_id') or (user.escola_id if user else None)
    nome = request.form.get('nome')
    disciplina_id = request.form.get('disciplina_id')
    tipo_periodo = request.form.get('tipo_periodo')
    data_inicio_str = request.form.get('data_inicio')
    data_fim_str = request.form.get('data_fim')
    
    if nome and disciplina_id and escola_id:
        try:
            data_inicio = datetime.strptime(data_inicio_str, '%Y-%m-%d') if data_inicio_str else None
            data_fim = datetime.strptime(data_fim_str, '%Y-%m-%d') if data_fim_str else None
            t = Trilha(nome=nome, disciplina_id=disciplina_id, escola_id=escola_id,
                       tipo_periodo=tipo_periodo, data_inicio=data_inicio, data_fim=data_fim)
            db.session.add(t)
            db.session.commit()
            flash(f'Trilha "{nome}" criada com sucesso!', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Erro ao criar trilha: {str(e)}', 'error')
    else:
        flash('Preencha os campos obrigatórios (Nome e Disciplina).', 'error')
    return redirect(url_for('diretoria'))

@app.route('/diretoria/turma', methods=['POST'])
@login_required
def criar_turma():
    user = get_current_user()
    escola_id = session.get('impersonate_id') or (user.escola_id if user else None)
    nome = request.form.get('nome')
    serie = request.form.get('serie')
    prof_id = request.form.get('professor_id')
    if nome and serie and escola_id:
        t = Turma(nome=nome, serie=serie, escola_id=escola_id, professor_id=prof_id if prof_id else None)
        db.session.add(t)
        db.session.commit()
        flash(f'Turma "{nome}" criada!', 'success')
    else:
        flash('Preencha todos os campos obrigatórios.', 'error')
    return redirect(url_for('diretoria'))

@app.route('/diretoria/pessoa', methods=['POST'])
@login_required
def criar_pessoa():
    user = get_current_user()
    escola_id = session.get('impersonate_id') or (user.escola_id if user else None)
    nome = request.form.get('nome', '').strip()
    email = request.form.get('email', '').strip()
    senha = request.form.get('senha', '')
    papel = request.form.get('papel', 'aluno')
    turma_id = request.form.get('turma_id') or None
    if nome and email and senha and escola_id:
        existing = Usuario.query.filter_by(email=email).first()
        if existing:
            flash('Erro: E-mail já cadastrado.', 'error')
            return redirect(url_for('diretoria'))
        novo = Usuario(nome=nome, email=email, papel=papel, escola_id=escola_id,
                       turma_id=int(turma_id) if turma_id else None)
        novo.set_senha(senha)
        db.session.add(novo)
        db.session.commit()
        
        if papel == 'professor':
            prof_turma_id = request.form.get('prof_turma_id')
            prof_disciplina_id = request.form.get('prof_disciplina_id')
            if prof_turma_id and prof_disciplina_id:
                aloc = ProfessorAlocacao(professor_id=novo.id, turma_id=int(prof_turma_id), disciplina_id=int(prof_disciplina_id))
                db.session.add(aloc)
                db.session.commit()
                
        flash(f'{papel.capitalize()} "{nome}" cadastrado(a) com sucesso!', 'success')
    else:
        flash('Preencha todos os campos obrigatórios.', 'error')
    return redirect(url_for('diretoria'))

@app.route('/diretoria/configuracoes', methods=['GET', 'POST'])
@login_required
def diretoria_config():
    user = get_current_user()
    escola_id = session.get('impersonate_id') or (user.escola_id if user else None)
    if not escola_id:
        flash('Simule uma escola ou acesse como diretoria.', 'error')
        return redirect(url_for('admin'))
    escola = Escola.query.get_or_404(escola_id)
    if request.method == 'POST':
        escola.nome = request.form.get('nome', escola.nome)
        escola.cor_tema = request.form.get('cor_tema', escola.cor_tema)
        nova_logo = request.form.get('logo', '').strip()
        escola.logo = nova_logo if nova_logo else None
        escola.mensagem_boas_vindas = request.form.get('mensagem_boas_vindas', escola.mensagem_boas_vindas)
        escola.nome_pontos = request.form.get('nome_pontos', escola.nome_pontos)
        db.session.commit()
        flash('Configurações atualizadas!', 'success')
        return redirect(url_for('diretoria_config'))
    return render_template('diretoria_config.html', config=config, escola=escola, active_page='config')

@app.route('/diretoria/premios', methods=['GET', 'POST'])
@login_required
def diretoria_premios():
    user = get_current_user()
    escola_id = session.get('impersonate_id') or (user.escola_id if user else None)
    if not escola_id:
        flash('Simule uma escola ou acesse como diretoria.', 'error')
        return redirect(url_for('admin'))
    
    if request.method == 'POST':
        titulo = request.form.get('titulo')
        descricao = request.form.get('descricao')
        tipo = request.form.get('tipo')
        periodo = request.form.get('periodo')
        imagem_url = request.form.get('imagem_url')
        
        if titulo and tipo and periodo:
            novo_premio = Premio(escola_id=escola_id, titulo=titulo, descricao=descricao, 
                                 tipo=tipo, periodo=periodo, imagem_url=imagem_url)
            db.session.add(novo_premio)
            db.session.commit()
            flash('Prêmio adicionado com sucesso!', 'success')
        else:
            flash('Preencha os campos obrigatórios.', 'error')
        return redirect(url_for('diretoria_premios'))
        
    premios = Premio.query.filter_by(escola_id=escola_id).all()
    return render_template('diretoria_premios.html', config=config, premios=premios, active_page='premios')

@app.route('/diretoria/premios/excluir/<int:id>', methods=['POST'])
@login_required
def diretoria_excluir_premio(id):
    user = get_current_user()
    escola_id = session.get('impersonate_id') or (user.escola_id if user else None)
    premio = Premio.query.get_or_404(id)
    if premio.escola_id == escola_id:
        db.session.delete(premio)
        db.session.commit()
        flash('Prêmio removido.', 'success')
    return redirect(url_for('diretoria_premios'))

# --- PROFESSOR ---
@app.route('/dashboard/professor')
@login_required
def professor():
    user = get_current_user()
    if user:
        alocacoes = ProfessorAlocacao.query.filter_by(professor_id=user.id).all()
        turmas_alocadas = {a.turma for a in alocacoes}
        disciplinas_alocadas = {a.disciplina for a in alocacoes}
        
        # Manter compatibilidade com o professor_id principal caso não haja alocações
        turmas_principais = set(Turma.query.filter_by(professor_id=user.id).all())
        turmas = list(turmas_alocadas | turmas_principais)
        
        escola_id = user.escola_id
        # Se não tiver alocação de disciplinas, mostramos todas (compatibilidade com base antiga)
        if disciplinas_alocadas:
            disciplinas = list(disciplinas_alocadas)
        else:
            disciplinas = Disciplina.query.filter_by(escola_id=escola_id).all() if escola_id else []
        
        exercicios = Exercicio.query.filter_by(criado_por=user.id).order_by(Exercicio.data_criacao.desc()).all()
    else:
        turmas = []
        exercicios = []
        disciplinas = []
    
    turmas_desempenho = []
    alunos_risco = []
    
    for t in turmas:
        alunos_turma = Usuario.query.filter_by(turma_id=t.id, papel='aluno').all()
        soma_notas_turma = 0
        total_resps_turma = 0
        
        for a in alunos_turma:
            resps = Resposta.query.filter_by(aluno_id=a.id).all()
            if resps:
                media_aluno = sum(r.nota for r in resps) / len(resps)
                soma_notas_turma += sum(r.nota for r in resps)
                total_resps_turma += len(resps)
                
                if media_aluno < 6.0:
                    ultima_disciplina = resps[-1].exercicio.disciplina.nome if resps[-1].exercicio.disciplina else "Geral"
                    alunos_risco.append({
                        "id": a.id,
                        "nome": a.nome,
                        "turma": t.nome,
                        "dificuldade": ultima_disciplina,
                        "nota": round(media_aluno, 1)
                    })
        
        media_turma = round(soma_notas_turma / total_resps_turma, 1) if total_resps_turma > 0 else 0
        engajamento = "Alto" if total_resps_turma > len(alunos_turma)*2 else "Médio" if total_resps_turma > 0 else "Baixo"
        status = "Excelente" if media_turma >= 8 else "Atenção" if 0 < media_turma < 6 else "Regular"
        
        turmas_desempenho.append({
            "nome": t.nome,
            "media": media_turma,
            "engajamento": engajamento,
            "status": status
        })
        
    sugestoes_aula = [{"tema": "Revisão Geral e Prática Dirigida", "tempo": "45 min"}]
    if alunos_risco:
        sugestoes_aula.insert(0, {"tema": f"Reforço Focado em {alunos_risco[0]['dificuldade']}", "tempo": "50 min"})

    insights = {
        "turmas_desempenho": turmas_desempenho,
        "alunos_risco": alunos_risco[:5], # top 5
        "alunos_risco_todos": alunos_risco,
        "sugestoes_aula": sugestoes_aula
    }
    
    planos_aula = PlanoAula.query.filter_by(professor_id=user.id).order_by(PlanoAula.data.desc()).all()

    return render_template('professor.html', config=config, turmas=turmas, exercicios=exercicios, disciplinas=disciplinas, insights=insights, planos_aula=planos_aula, active_page='professor')

@app.route('/dashboard/professor/aluno/<int:id>')
@login_required
def professor_aluno(id):
    user = get_current_user()
    if user.papel != 'professor' and user.papel != 'admin':
        return redirect(url_for('login'))
        
    aluno = Usuario.query.get_or_404(id)
    turma = db.session.get(Turma, aluno.turma_id)
    
    tem_acesso = False
    if user.papel == 'admin':
        tem_acesso = True
    elif turma:
        if turma.professor_id == user.id:
            tem_acesso = True
        else:
            aloc = ProfessorAlocacao.query.filter_by(professor_id=user.id, turma_id=turma.id).first()
            if aloc:
                tem_acesso = True
                
    if not tem_acesso:
        flash('Sem permissão para ver este aluno.', 'error')
        return redirect(url_for('professor'))
        
    resps = Resposta.query.filter_by(aluno_id=aluno.id).order_by(Resposta.data.desc()).all()
    media_geral = round(sum(r.nota for r in resps) / len(resps), 1) if resps else 0
    
    return render_template('professor_aluno.html', config=config, aluno=aluno, turma=turma, resps=resps, media_geral=media_geral, active_page='professor')

@app.route('/dashboard/professor/gerar_lista_ia', methods=['POST'])
@login_required
def gerar_lista_ia():
    user = get_current_user()
    tema = request.form.get('tema', '').strip()
    turma_id = request.form.get('turma_id')
    disciplina_id = request.form.get('disciplina_id')

    if turma_id:
        turma = db.session.get(Turma, int(turma_id))
    else:
        aloc = ProfessorAlocacao.query.filter_by(professor_id=user.id).first()
        turma = aloc.turma if aloc else Turma.query.filter_by(professor_id=user.id).first()
        
    if not turma:
        flash('Erro: Você não tem turmas associadas para gerar exercícios.', 'error')
        return redirect(url_for('professor'))

    if disciplina_id:
        disciplina = db.session.get(Disciplina, int(disciplina_id))
    else:
        aloc = ProfessorAlocacao.query.filter_by(professor_id=user.id).first()
        disciplina = aloc.disciplina if aloc else Disciplina.query.filter_by(escola_id=user.escola_id).first()
        
    if not disciplina:
        flash('Erro: Nenhuma disciplina cadastrada na escola.', 'error')
        return redirect(url_for('professor'))

    try:
        if os.getenv("GEMINI_API_KEY"):
            prompt = f"""Gere exatamente 5 questões de múltipla escolha sobre "{tema}" para alunos do(a) {turma.serie}.
Regras:
- Cada questão deve ter 4 alternativas (opcoes) e um índice da correta (0 a 3).
- Questões devem ser educativas, claras e adequadas ao nível dos alunos.
- Identifique a habilidade da BNCC (Base Nacional Comum Curricular) correspondente.
- Retorne APENAS um objeto JSON válido no formato abaixo, sem mais nada:
{{
  "bncc": "EF09MA01",
  "questoes": [
    {{"tipo": "multipla_escolha", "pergunta": "...", "opcoes": ["A", "B", "C", "D"], "correta": 0}}
  ]
}}"""
            model = genai.GenerativeModel('gemini-2.0-flash')
            response = model.generate_content(prompt)
            raw = response.text.strip()
            match = re.search(r'\{.*\}', raw, re.DOTALL)
            if match:
                data = json.loads(match.group(0))
            else:
                raise Exception("JSON inválido retornado pela IA")
            questoes = data.get("questoes", [])
            bncc_tag = data.get("bncc", "")
        else:
            questoes = [
                {"tipo": "multipla_escolha", "pergunta": f"Sobre '{tema}', qual é o conceito principal?",
                 "opcoes": ["Fundamento A", "Fundamento B", "Fundamento C", "Fundamento D"], "correta": 0},
                {"tipo": "multipla_escolha", "pergunta": f"Qual a aplicação prática de '{tema}'?",
                 "opcoes": ["Nenhuma", "Resolver problemas", "Apenas teórica", "Não se aplica"], "correta": 1},
            ]
            bncc_tag = "N/A"

        ex = Exercicio(
            titulo=f"Lista IA: {tema}",
            disciplina_id=disciplina.id,
            turma_id=turma.id,
            criado_por=user.id,
            questoes=json.dumps(questoes),
            bncc=bncc_tag,
            vale_pontos=True
        )
        db.session.add(ex)
        db.session.commit()
        flash(f'✨ Lista com {len(questoes)} questões sobre "{tema}" gerada e publicada!', 'success')
    except Exception as e:
        print("Erro ao gerar lista IA professor:", e)
        flash('Erro ao gerar exercícios com IA. Tente novamente.', 'error')

    return redirect(url_for('professor'))

@app.route('/dashboard/professor/gerar_plano_ia', methods=['POST'])
@login_required
def gerar_plano_ia():
    user = get_current_user()
    topico = request.form.get('topico')
    
    conteudo = f"""
    ### Plano de Aula Sugerido pela IA
    **Tópico:** {topico}
    **Duração:** 45 minutos
    
    **Objetivos:**
    - Compreender os fundamentos de {topico}.
    - Aplicar conceitos em exercícios práticos.
    
    **Metodologia:**
    1. Introdução Teórica (10 min)
    2. Resolução de Exemplos Guiados (15 min)
    3. Prática Ativa com Lista EduK.AI (20 min)
    """
    
    plano = PlanoAula(professor_id=user.id, tema=topico, conteudo_gerado=conteudo)
    db.session.add(plano)
    db.session.commit()
    
    flash(f'📝 Plano de Aula para "{topico}" gerado com sucesso.', 'success')
    return redirect(url_for('professor'))

@app.route('/dashboard/professor/exercicio', methods=['POST'])
@login_required
def criar_exercicio():
    user = get_current_user()
    titulo = request.form.get('titulo')
    disciplina_id = request.form.get('disciplina_id')
    turma_id = request.form.get('turma_id')
    data_entrega_str = request.form.get('data_entrega', '').strip()
    vale_pontos = request.form.get('vale_pontos') == '1'
    perguntas = request.form.getlist('pergunta[]')
    questoes = []
    for i, p in enumerate(perguntas):
        if not p.strip():
            continue
        tipo = request.form.get(f'tipo_{i}', 'multipla_escolha')
        if tipo == 'aberta':
            resp_esp = request.form.get(f'resposta_esperada_{i}', '')
            questoes.append({"tipo": "aberta", "pergunta": p, "resposta_esperada": resp_esp})
        else:
            opcoes = [request.form.get(f'opcao_{i}_{j}', '') for j in range(4)]
            correta = int(request.form.get(f'correta_{i}', 0))
            questoes.append({"tipo": "multipla_escolha", "pergunta": p, "opcoes": opcoes, "correta": correta})
    if titulo and disciplina_id and turma_id and questoes:
        data_entrega = None
        if data_entrega_str:
            try:
                data_entrega = datetime.strptime(data_entrega_str, '%Y-%m-%d')
            except ValueError:
                pass
        ex = Exercicio(titulo=titulo, disciplina_id=disciplina_id, turma_id=turma_id,
                       criado_por=user.id, questoes=json.dumps(questoes),
                       data_entrega=data_entrega, vale_pontos=vale_pontos)
        db.session.add(ex)
        db.session.commit()
        flash(f'Exercício "{titulo}" criado com {len(questoes)} questões!', 'success')
    else:
        flash('Preencha todos os campos e adicione questões.', 'error')
    return redirect(url_for('professor'))

@app.route('/dashboard/professor/exercicio/<int:id>/editar', methods=['GET', 'POST'])
@login_required
def editar_exercicio(id):
    user = get_current_user()
    ex = Exercicio.query.get_or_404(id)
    if ex.criado_por != user.id and user.papel != 'admin':
        flash('Sem permissão para editar este exercício.', 'error')
        return redirect(url_for('professor'))
        
    if request.method == 'POST':
        titulo = request.form.get('titulo')
        disciplina_id = request.form.get('disciplina_id')
        data_entrega_str = request.form.get('data_entrega', '').strip()
        vale_pontos = request.form.get('vale_pontos') == '1'
        
        perguntas = request.form.getlist('pergunta[]')
        questoes = []
        for i, p in enumerate(perguntas):
            if not p.strip(): continue
            tipo = request.form.get(f'tipo_{i}', 'multipla_escolha')
            if tipo == 'aberta':
                resp_esp = request.form.get(f'resposta_esperada_{i}', '')
                questoes.append({"tipo": "aberta", "pergunta": p, "resposta_esperada": resp_esp})
            else:
                opcoes = [request.form.get(f'opcao_{i}_{j}', '') for j in range(4)]
                correta = int(request.form.get(f'correta_{i}', 0))
                questoes.append({"tipo": "multipla_escolha", "pergunta": p, "opcoes": opcoes, "correta": correta})
        
        if titulo and questoes:
            ex.titulo = titulo
            ex.disciplina_id = disciplina_id
            ex.vale_pontos = vale_pontos
            ex.questoes = json.dumps(questoes)
            if data_entrega_str:
                try: ex.data_entrega = datetime.strptime(data_entrega_str, '%Y-%m-%d')
                except ValueError: pass
            else:
                ex.data_entrega = None
            db.session.commit()
            flash('Exercício atualizado com sucesso!', 'success')
            return redirect(url_for('professor'))
            
    disciplinas = Disciplina.query.filter_by(escola_id=user.escola_id).all()
    return render_template('professor_editar_exercicio.html', config=config, exercicio=ex, disciplinas=disciplinas, active_page='professor')

@app.route('/api/gerar-resposta-esperada', methods=['POST'])
@login_required
def gerar_resposta_esperada():
    pergunta = request.form.get('pergunta', '').strip()
    if not pergunta:
        return jsonify({"resposta": ""})
    try:
        if os.getenv("GEMINI_API_KEY"):
            model = genai.GenerativeModel('gemini-2.0-flash')
            prompt = f"Gere uma resposta esperada (gabarito) direta, correta e sucinta (máximo 3 linhas) para a seguinte pergunta educacional: {pergunta}"
            resp = model.generate_content(prompt).text.strip()
            return jsonify({"resposta": resp})
    except Exception as e:
        print("Erro na API", e)
    return jsonify({"resposta": "Resposta esperada gerada automaticamente."})

@app.route('/dashboard/professor/exercicio/<int:id>/resultados')
@login_required
def resultados_exercicio(id):
    ex = Exercicio.query.get_or_404(id)
    respostas = Resposta.query.filter_by(exercicio_id=id).all()
    return render_template('resultados.html', config=config, exercicio=ex, respostas=respostas, active_page='professor')

@app.route('/dashboard/professor/trilhas')
@login_required
def professor_trilhas():
    user = get_current_user()
    if user.papel != 'professor':
        return redirect(url_for('login'))
        
    escola_id = user.escola_id
    trilhas = Trilha.query.filter_by(escola_id=escola_id).all()
    disciplinas = Disciplina.query.filter_by(escola_id=escola_id).all()
    exercicios_prof = Exercicio.query.filter_by(criado_por=user.id).order_by(Exercicio.data_criacao.desc()).all()
    turmas = Turma.query.filter_by(professor_id=user.id).all()
    
    return render_template('professor_trilhas.html', config=config, trilhas=trilhas, disciplinas=disciplinas, exercicios=exercicios_prof, turmas=turmas, active_page='trilhas_prof')

@app.route('/dashboard/professor/trilhas/etapa/nova', methods=['POST'])
@login_required
def professor_trilha_etapa_nova():
    user = get_current_user()
    trilha_id = request.form.get('trilha_id')
    gerar_ia = request.form.get('gerar_ia') == '1'
    
    trilha = db.session.get(Trilha, int(trilha_id))
    if not trilha:
        flash('Trilha não encontrada.', 'error')
        return redirect(url_for('professor_trilhas'))
        
    ultima_etapa = EtapaTrilha.query.filter_by(trilha_id=trilha.id).order_by(EtapaTrilha.ordem.desc()).first()
    proxima_ordem = ultima_etapa.ordem + 1 if ultima_etapa else 1

    if gerar_ia:
        tema = request.form.get('tema_ia', '').strip()
        turma_id = request.form.get('turma_id_ia')
        if not tema:
            flash('Informe o tema para a IA gerar.', 'error')
            return redirect(url_for('professor_trilhas'))
            
        try:
            if os.getenv("GEMINI_API_KEY"):
                prompt = f"""Gere um pequeno resumo teórico (2 parágrafos simples) e 5 questões de múltipla escolha sobre "{tema}".
Regras:
- Identifique a habilidade da BNCC correspondente ao tema.
- Retorne APENAS um objeto JSON válido neste formato:
{{
  "bncc": "EF08MA02",
  "teoria": "Texto...",
  "questoes": [
    {{"tipo": "multipla_escolha", "pergunta": "...", "opcoes": ["A", "B", "C", "D"], "correta": 0}}
  ]
}}"""
                model = genai.GenerativeModel('gemini-2.0-flash')
                response = model.generate_content(prompt)
                raw = response.text.strip()
                match = re.search(r'\{.*\}', raw, re.DOTALL)
                if match:
                    data = json.loads(match.group(0))
                    questoes = data.get("questoes", [])
                    teoria = data.get("teoria", "")
                    bncc_tag = data.get("bncc", "")
                else:
                    raise Exception("JSON inválido retornado pela IA")
            else:
                teoria = f"Teoria gerada sobre {tema}."
                questoes = [{"tipo": "multipla_escolha", "pergunta": f"Pergunta sobre {tema}?", "opcoes": ["A", "B", "C", "D"], "correta": 0}]
                bncc_tag = "N/A"

            novo_ex = Exercicio(
                titulo=f"Exercício: {tema}",
                disciplina_id=trilha.disciplina_id,
                turma_id=turma_id if turma_id else None,
                criado_por=user.id,
                questoes=json.dumps(questoes),
                bncc=bncc_tag,
                vale_pontos=True
            )
            db.session.add(novo_ex)
            db.session.flush()
            
            nova_etapa = EtapaTrilha(
                trilha_id=trilha.id,
                ordem=proxima_ordem,
                titulo=f"Módulo: {tema}",
                conteudo_teorico=teoria,
                exercicio_id=novo_ex.id,
                bncc=bncc_tag,
                nota_minima=6.0
            )
            db.session.add(nova_etapa)
            db.session.commit()
            flash(f'✨ Etapa e Exercícios sobre "{tema}" gerados com sucesso!', 'success')
            
        except Exception as e:
            print("Erro ao gerar etapa com IA:", e)
            db.session.rollback()
            flash('Erro ao gerar com IA. Tente novamente.', 'error')
            
    else:
        titulo = request.form.get('titulo', '').strip()
        conteudo_teorico = request.form.get('conteudo_teorico', '')
        video_url = request.form.get('video_url', '').strip()
        pdf_url = request.form.get('pdf_url', '').strip()
        imagem_url = request.form.get('imagem_url', '').strip()
        exercicio_id = request.form.get('exercicio_id')
        if not titulo:
            flash('Título da etapa é obrigatório.', 'error')
            return redirect(url_for('professor_trilhas'))
            
        nova_etapa = EtapaTrilha(
            trilha_id=trilha.id,
            ordem=proxima_ordem,
            titulo=titulo,
            conteudo_teorico=conteudo_teorico,
            video_url=video_url if video_url else None,
            pdf_url=pdf_url if pdf_url else None,
            imagem_url=imagem_url if imagem_url else None,
            exercicio_id=int(exercicio_id) if exercicio_id else None,
            nota_minima=6.0
        )
        db.session.add(nova_etapa)
        db.session.commit()
        flash('Nova etapa adicionada à trilha!', 'success')

    return redirect(url_for('professor_trilhas'))

@app.route('/dashboard/professor/trilhas/etapa/<int:id>/liberar', methods=['POST'])
@login_required
def professor_trilha_etapa_liberar(id):
    user = get_current_user()
    if user.papel != 'professor':
        return redirect(url_for('login'))
        
    turma_id = request.form.get('turma_id')
    etapa = EtapaTrilha.query.get_or_404(id)
    
    if turma_id:
        existente = LiberacaoEtapa.query.filter_by(etapa_id=etapa.id, turma_id=int(turma_id)).first()
        if existente:
            flash('Etapa já está liberada para esta turma.', 'error')
        else:
            nova_liberacao = LiberacaoEtapa(etapa_id=etapa.id, turma_id=int(turma_id))
            db.session.add(nova_liberacao)
            db.session.commit()
            flash('Etapa liberada com sucesso!', 'success')
    else:
        flash('Selecione uma turma.', 'error')
        
    return redirect(url_for('professor_trilhas'))

# --- RANKING E LIGAS ---
@app.route('/ranking')
@login_required
def ranking_ligas():
    user = get_current_user()
    escola_id = session.get('impersonate_id') or (user.escola_id if user else None)
    if not escola_id:
        flash('Sem escola vinculada.', 'error')
        return redirect(url_for('login'))
    
    # Prêmios
    premios = Premio.query.filter_by(escola_id=escola_id).all()
    
    # Top Alunos
    alunos = Usuario.query.filter_by(escola_id=escola_id, papel='aluno').order_by(Usuario.pontos.desc()).limit(20).all()
    ranking_alunos = []
    for a in alunos:
        ranking_alunos.append({
            "nome": a.nome,
            "turma": db.session.get(Turma, a.turma_id).nome if a.turma_id else "Sem turma",
            "pontos": a.pontos,
            "liga": calcular_liga(a.pontos),
            "id": a.id
        })
        
    # Top Turmas (Média de pontos)
    turmas = Turma.query.filter_by(escola_id=escola_id).all()
    ranking_turmas = []
    for t in turmas:
        alunos_turma = Usuario.query.filter_by(turma_id=t.id, papel='aluno').all()
        pontos_total = sum((a.pontos or 0) for a in alunos_turma)
        media = int(pontos_total / len(alunos_turma)) if len(alunos_turma) > 0 else 0
        ranking_turmas.append({
            "nome": t.nome,
            "serie": t.serie,
            "total_alunos": len(alunos_turma),
            "media_pontos": media,
            "liga": calcular_liga(media)
        })
    ranking_turmas.sort(key=lambda x: x["media_pontos"], reverse=True)
    
    return render_template('ranking.html', config=config, premios=premios, ranking_alunos=ranking_alunos, ranking_turmas=ranking_turmas, active_page='ranking')

# --- REDE ---
@app.route('/rede')
@login_required
def rede():
    escolas = Escola.query.all()
    ranking = []
    
    municipios_dict = {}
    
    for e in escolas:
        n_alunos = Usuario.query.filter_by(escola_id=e.id, papel='aluno').count()
        resps = Resposta.query.join(Usuario).filter(Usuario.escola_id == e.id).all()
        media = round(sum(r.nota for r in resps) / len(resps), 1) if resps else 0
        ranking.append({
            "nome": e.nome, 
            "municipio": e.municipio, 
            "desempenho": media or 0.0,
            "status": "Sucesso" if media >= 6 else "Alerta", 
            "alunos": n_alunos,
            "defasagem": f"{round((10 - media)*10)}%" if media else "N/A"
        })
        
        # Agrupamento para Comparativo Regional
        mun = e.municipio
        if mun not in municipios_dict:
            municipios_dict[mun] = {"escolas": 0, "resps": []}
        municipios_dict[mun]["escolas"] += 1
        municipios_dict[mun]["resps"].extend(resps)
        
    stats_rede = {
        "total_escolas": len(escolas), 
        "total_alunos": sum(r["alunos"] for r in ranking),
        "indice_aprendizado": round(sum(r["desempenho"] for r in ranking) / max(len(ranking),1), 1),
        "escolas_risco": len([r for r in ranking if r["status"] == "Alerta"])
    }
    
    comparativo_municipios = []
    for mun, data in municipios_dict.items():
        resps = data["resps"]
        # Filtrar Matemática (assumindo id=1) e Português (id=2) pelo seed.
        resps_mat = [r for r in resps if r.exercicio.disciplina_id == 1]
        resps_pt = [r for r in resps if r.exercicio.disciplina_id == 2]
        
        media_mat = round(sum(r.nota for r in resps_mat) / max(len(resps_mat), 1), 1)
        media_pt = round(sum(r.nota for r in resps_pt) / max(len(resps_pt), 1), 1)
        
        comparativo_municipios.append({
            "nome": mun,
            "escolas": data["escolas"],
            "proficiencia_mat": f"{media_mat}",
            "proficiencia_pt": f"{media_pt}"
        })
    
    return render_template('rede.html', config=config, rede=stats_rede, ranking=ranking, comparativo=comparativo_municipios, active_page='rede')

# --- ALUNO ---
@app.route('/aluno')
@login_required
def aluno_home():
    user = get_current_user()
    aluno = {"nome": user.nome, "serie": "", "pontos": user.pontos, "ofensiva": user.ofensiva, "liga": calcular_liga(user.pontos)}
    if user.turma_id:
        turma = db.session.get(Turma, user.turma_id)
        if turma:
            aluno["serie"] = turma.serie
    pendentes = 0
    total_feitos = 0
    ultimas_notas = []
    if user.turma_id:
        exs = Exercicio.query.filter_by(turma_id=user.turma_id).all()
        resps_user = Resposta.query.filter_by(aluno_id=user.id).order_by(Resposta.data.desc()).all()
        respondidos = {r.exercicio_id for r in resps_user}
        pendentes = len([e for e in exs if e.id not in respondidos])
        total_feitos = len(respondidos)
        for r in resps_user[:5]:
            ultimas_notas.append({"titulo": r.exercicio.titulo, "nota": r.nota})
    return render_template('alunos/aluno_home.html', config=config, aluno=aluno,
                           pendentes=pendentes, total_feitos=total_feitos,
                           ultimas_notas=ultimas_notas, active_page='inicio')

@app.route('/aluno/tutor')
@login_required
def aluno_tutor():
    user = get_current_user()
    mensagens = MensagemTutor.query.filter_by(aluno_id=user.id).order_by(MensagemTutor.data).all()
    revisar_topic = request.args.get('revisar', '')
    return render_template('alunos/aluno_tutor.html', config=config, aluno=user, mensagens=mensagens, revisar_topic=revisar_topic, active_page='tutor')


@app.route('/aluno/trilhas')
@login_required
def aluno_trilhas():
    user = get_current_user()
    
    # Disciplinas disponíveis
    disciplinas_ativas = []
    if user.escola_id:
        disciplinas = Disciplina.query.filter_by(escola_id=user.escola_id).all()
        for d in disciplinas:
            disciplinas_ativas.append({"id": d.id, "nome": d.nome, "cor": d.cor, "progresso": 0})
            
    # Trilhas do aluno (vamos assumir que a primeira Trilha encontrada é a mostrada)
    trilha_atual = Trilha.query.filter_by(escola_id=user.escola_id).first()
    etapas_formatadas = []
    progresso_total = 0
    
    if trilha_atual:
        etapas = EtapaTrilha.query.filter_by(trilha_id=trilha_atual.id).order_by(EtapaTrilha.ordem).all()
        liberacoes = LiberacaoEtapa.query.filter_by(turma_id=user.turma_id).all() if user.turma_id else []
        etapas_liberadas = [l.etapa_id for l in liberacoes]
        
        concluidas = 0
        for etapa in etapas:
            progresso = ProgressoTrilha.query.filter_by(aluno_id=user.id, etapa_id=etapa.id).first()
            status = progresso.status if progresso else 'bloqueada'
            
            # Se não estiver liberada pelo professor, ela deve ficar bloqueada, 
            # mesmo que fosse a próxima na sequência.
            if etapa.id not in etapas_liberadas:
                status = 'bloqueada_prof'
            elif status == 'bloqueada' and etapa.id in etapas_liberadas:
                # Se está liberada e ainda não tem progresso, 
                # vamos permitir que o aluno inicie (cursando)
                # NOTA: Aqui poderíamos também checar a etapa anterior.
                status = 'cursando'

            if status == 'concluida':
                concluidas += 1
                
            etapas_formatadas.append({
                "id": etapa.id,
                "titulo": etapa.titulo,
                "conteudo_teorico": etapa.conteudo_teorico,
                "video_url": etapa.video_url,
                "pdf_url": etapa.pdf_url,
                "imagem_url": etapa.imagem_url,
                "exercicio_id": etapa.exercicio_id,
                "status": status,
                "is_reforco": etapa.is_reforco,
                "ordem": etapa.ordem,
                "bncc": etapa.bncc
            })
        if etapas:
            progresso_total = int((concluidas / len(etapas)) * 100)

    # Cor do progresso na Trilha
    cor_trilha = "blue"
    if disciplinas_ativas:
        # Pega a cor da disciplina da trilha
        if trilha_atual:
            d = next((x for x in disciplinas_ativas if x['id'] == trilha_atual.disciplina_id), None)
            if d:
                cor_trilha = d['cor']
                d['progresso'] = progresso_total
    
    return render_template('alunos/aluno_trilhas.html', config=config, disciplinas=disciplinas_ativas, 
                           trilha=trilha_atual, etapas=etapas_formatadas, progresso_total=progresso_total,
                           cor_trilha=cor_trilha, active_page='trilhas')

@app.route('/aluno/desempenho')
@login_required
def aluno_desempenho():
    user = get_current_user()
    resps = Resposta.query.filter_by(aluno_id=user.id).all() if user else []
    notas_por_disc = {}
    for r in resps:
        disc = r.exercicio.disciplina
        if disc.nome not in notas_por_disc:
            notas_por_disc[disc.nome] = {"cor": disc.cor, "notas": []}
        notas_por_disc[disc.nome]["notas"].append(r.nota)
    disciplinas = []
    for nome, data in notas_por_disc.items():
        media = round(sum(data["notas"]) / len(data["notas"]), 1)
        status = "Excelente" if media >= 8 else "Na Média" if media >= 6 else "Atenção"
        disciplinas.append({"nome": nome, "nota": media, "cor": data["cor"], "status": status})
    acerto_global = round(sum(d["nota"] for d in disciplinas) / len(disciplinas) * 10, 0) if disciplinas else 0
    
    minutos_totais = len(resps) * 10
    horas = minutos_totais // 60
    minutos = minutos_totais % 60
    tempo_estudo = f"{horas}h {minutos}m" if horas > 0 else f"{minutos}m"
    
    mensagens = MensagemTutor.query.filter_by(aluno_id=user.id, is_bot=True).order_by(MensagemTutor.data.desc()).limit(3).all()
    historico_tutor = []
    for m in mensagens:
        historico_tutor.append({"data": m.data.strftime('%d/%m, %H:%M') if m.data else "", "topico": "Tutor IA", "acao": "Resposta Gerada"})
        
    mapa_dificuldades = []
    for r in resps:
        if r.nota < 6:
            disc_nome = r.exercicio.disciplina.nome if r.exercicio.disciplina else "Geral"
            mapa_dificuldades.append({"conteudo": r.exercicio.titulo, "disciplina": disc_nome, "acerto": f"{int(r.nota*10)}%", "urgencia": "Alta"})
    mapa_dificuldades = mapa_dificuldades[:5]
    
    # Construir histórico de aprendizado completo
    historico_completo = []
    # 1. Exercícios
    for r in resps:
        historico_completo.append({
            "tipo": "exercicio",
            "data": r.data,
            "data_str": r.data.strftime('%d/%m/%Y %H:%M') if r.data else "",
            "titulo": f"Exercício: {r.exercicio.titulo}",
            "nota": r.nota,
            "bncc": r.exercicio.bncc
        })
    # 2. Trilhas
    progressos = ProgressoTrilha.query.filter_by(aluno_id=user.id, status='concluida').all() if user else []
    for p in progressos:
        if p.data_conclusao:
            historico_completo.append({
                "tipo": "trilha",
                "data": p.data_conclusao,
                "data_str": p.data_conclusao.strftime('%d/%m/%Y %H:%M'),
                "titulo": f"Trilha: {p.etapa.titulo}",
                "nota": p.nota_obtida,
                "bncc": p.etapa.bncc
            })
    # 3. Interações IA (Apenas as últimas 10 para não poluir)
    mensagens_todas = MensagemTutor.query.filter_by(aluno_id=user.id, is_bot=True).order_by(MensagemTutor.data.desc()).limit(10).all()
    for m in mensagens_todas:
        if m.data:
            historico_completo.append({
                "tipo": "tutor",
                "data": m.data,
                "data_str": m.data.strftime('%d/%m/%Y %H:%M'),
                "titulo": "Interação com o Tutor IA",
                "nota": None,
                "bncc": None
            })
    
    historico_completo.sort(key=lambda x: x["data"], reverse=True)
    
    analytics = {"tempo_estudo": tempo_estudo, "taxa_acerto_global": f"{int(acerto_global)}%",
                 "interacoes_ia": len(MensagemTutor.query.filter_by(aluno_id=user.id).all()), "disciplinas": disciplinas,
                 "mapa_dificuldades": mapa_dificuldades,
                 "historico_tutor": historico_tutor,
                 "historico_completo": historico_completo,
                 "liga": calcular_liga(user.pontos)}
    return render_template('alunos/aluno_desempenho.html', config=config, analytics=analytics, active_page='desempenho', user=user)

@app.route('/aluno/perfil', methods=['GET', 'POST'])
@login_required
def aluno_perfil():
    user = get_current_user()
    if request.method == 'POST':
        objetivo = request.form.get('objetivo', '').strip()
        if objetivo:
            flash('Objetivo atualizado!', 'success')
        return redirect(url_for('aluno_perfil'))
    turma_nome = ""
    escola_nome = ""
    if user:
        if user.turma_id:
            t = db.session.get(Turma, user.turma_id)
            turma_nome = t.nome if t else ""
        if user.escola:
            escola_nome = user.escola.nome
    resps = Resposta.query.filter_by(aluno_id=user.id).order_by(Resposta.data.desc()).all() if user else []
    media_geral = round(sum(r.nota for r in resps) / len(resps), 1) if resps else 0
    historico = []
    for r in resps[:10]:
        historico.append({"titulo": r.exercicio.titulo,
                          "disciplina": r.exercicio.disciplina.nome if r.exercicio.disciplina else "",
                          "nota": r.nota,
                          "data": r.data.strftime('%d/%m/%Y') if r.data else "—"})
    conquistas = [
        {"emoji": "🎯", "nome": "Primeiro Acerto", "ativo": len(resps) > 0},
        {"emoji": "🔥", "nome": "3 Dias Seguidos", "ativo": user.ofensiva >= 3 if user else False},
        {"emoji": "💯", "nome": "Nota Máxima", "ativo": any(r.nota == 10 for r in resps)},
        {"emoji": "📚", "nome": "5 Exercícios", "ativo": len(resps) >= 5},
        {"emoji": "🏆", "nome": "Média 9+", "ativo": media_geral >= 9},
        {"emoji": "⭐", "nome": f"100 {config.nome_pontos}", "ativo": (user.pontos if user else 0) >= 100},
    ]
    info = {"escola": escola_nome or "EduK.AI", "turma": turma_nome or "—",
            "data_adesao": "Fevereiro 2026", "objetivo": "Melhorar desempenho em Ciências",
            "nome": user.nome if user else "Aluno", "email": user.email if user else "",
            "pontos": user.pontos if user else 0, "ofensiva": user.ofensiva if user else 0,
            "exercicios_feitos": len(resps), "media_geral": media_geral or "—",
            "liga": calcular_liga(user.pontos)}
    return render_template('alunos/aluno_perfil.html', config=config, info=info,
                           conquistas=conquistas, historico=historico, active_page='perfil')

@app.route('/aluno/exercicios')
@login_required
def aluno_exercicios():
    from datetime import date
    user = get_current_user()
    listas = []
    disciplinas_aluno = []
    if user:
        # Disciplinas disponíveis para o aluno pedir exercício de IA
        escola_id = user.escola_id
        if escola_id:
            disciplinas_aluno = Disciplina.query.filter_by(escola_id=escola_id).all()

        exs = []
        if user.turma_id:
            exs.extend(Exercicio.query.filter_by(turma_id=user.turma_id).order_by(Exercicio.data_criacao.desc()).all())
        exs.extend(Exercicio.query.filter_by(aluno_id=user.id).order_by(Exercicio.data_criacao.desc()).all())
        exs = list({ex.id: ex for ex in exs}.values())
        exs.sort(key=lambda x: x.data_criacao, reverse=True)

        respondidos = {r.exercicio_id: r for r in Resposta.query.filter_by(aluno_id=user.id).all()}
        hoje = date.today()
        for ex in exs:
            questoes = json.loads(ex.questoes)
            resp = respondidos.get(ex.id)
            dias_restantes = None
            prazo_vencido = False
            if ex.data_entrega:
                diff = (ex.data_entrega.date() - hoje).days
                dias_restantes = diff
                prazo_vencido = diff < 0
            listas.append({
                "id": ex.id,
                "titulo": ex.titulo,
                "origem": ex.professor.nome if ex.professor else "IA Tutor",
                "is_reforco": ex.aluno_id is not None,
                "disciplina": ex.disciplina.nome if ex.disciplina else "",
                "status": "Concluído" if resp else "Pendente",
                "questoes": len(questoes),
                "nota": resp.nota if resp else None,
                "vale_pontos": ex.vale_pontos,
                "data_entrega": ex.data_entrega.strftime('%d/%m/%Y') if ex.data_entrega else None,
                "dias_restantes": dias_restantes,
                "prazo_vencido": prazo_vencido,
                "bncc": ex.bncc,
            })
    return render_template('alunos/aluno_exercicios.html', config=config, listas=listas,
                           disciplinas_aluno=disciplinas_aluno, active_page='exercicios')

@app.route('/aluno/exercicio/<int:id>', methods=['GET', 'POST'])
@login_required
def resolver_exercicio(id):
    user = get_current_user()
    ex = Exercicio.query.get_or_404(id)
    questoes = json.loads(ex.questoes)
    ja_respondeu = Resposta.query.filter_by(aluno_id=user.id, exercicio_id=id).first()
    if ja_respondeu:
        flash('Você já respondeu este exercício.', 'error')
        return redirect(url_for('aluno_exercicios'))
    if request.method == 'POST':
        acertos = 0
        resps = []
        for i, q in enumerate(questoes):
            if q.get('tipo') == 'aberta':
                resposta_aluno = request.form.get(f'q_{i}_texto', '').strip()
                correto = False
                if os.getenv("GEMINI_API_KEY") and resposta_aluno:
                    try:
                        prompt_eval = f"Avalie a resposta do aluno.\nPergunta: {q.get('pergunta')}\nResposta Esperada: {q.get('resposta_esperada')}\nResposta do Aluno: {resposta_aluno}\nA resposta do aluno está essencialmente correta? Responda APENAS com a palavra CORRETO ou INCORRETO."
                        model = genai.GenerativeModel('gemini-2.0-flash')
                        eval_resp = model.generate_content(prompt_eval).text.strip().upper()
                        if 'CORRETO' in eval_resp and 'INCORRETO' not in eval_resp:
                            correto = True
                    except:
                        correto = False
                resps.append({"questao": i, "texto": resposta_aluno, "correto": correto, "tipo": "aberta"})
                if correto:
                    acertos += 1
            else:
                escolha = int(request.form.get(f'q_{i}', -1))
                correto = escolha == q.get('correta', -1)
                if correto:
                    acertos += 1
                resps.append({"questao": i, "escolha": escolha, "correto": correto, "tipo": "multipla_escolha"})
        nota = round((acertos / len(questoes)) * 10, 1)
        r = Resposta(aluno_id=user.id, exercicio_id=id, respostas_json=json.dumps(resps),
                     nota=nota, acertos=acertos, total=len(questoes))
        db.session.add(r)
        pontos_ganhos = 0
        if ex.vale_pontos:
            bonus_ofensiva = (user.ofensiva or 0) * 5
            bonus_nota = int(nota * 2)
            pontos_ganhos = (acertos * 10) + bonus_nota + bonus_ofensiva
            user.pontos += pontos_ganhos
            
        db.session.commit() # Grava a nota primeiro
        
        # === INSERIR ESTA LINHA AQUI ===
        avaliar_progresso_trilha(user.id, ex.id, nota)
        # ===============================
        return render_template('alunos/aluno_resultado.html', config=config, exercicio=ex, questoes=questoes,
                               respostas=resps, nota=nota, acertos=acertos, total=len(questoes),
                               pontos_ganhos=pontos_ganhos, active_page='exercicios')
    return render_template('alunos/aluno_resolver.html', config=config, exercicio=ex, questoes=questoes, active_page='exercicios')

# --- GERADOR DE EXERCÍCIOS IA (Aluno) ---
@app.route('/aluno/gerar-exercicio-ia', methods=['POST'])
@login_required
def gerar_exercicio_ia_aluno():
    user = get_current_user()
    disciplina_id = request.form.get('disciplina_id')
    topico = request.form.get('topico', '').strip()

    disciplina = db.session.get(Disciplina, int(disciplina_id)) if disciplina_id else None
    if not disciplina:
        flash('Selecione uma disciplina válida.', 'error')
        return redirect(url_for('aluno_exercicios'))

    nome_materia = disciplina.nome
    serie_aluno = "Ensino Fundamental"
    if user.turma_id:
        turma = db.session.get(Turma, user.turma_id)
        if turma:
            serie_aluno = turma.serie

    descricao_topico = f" com foco em \"{topico}\"" if topico else ""
    
    # Ajuste automático de dificuldade baseado no histórico
    nivel_dificuldade = "médio"
    dicas_pedagogicas = ""
    if disciplina:
        resps_aluno = Resposta.query.join(Exercicio).filter(Resposta.aluno_id == user.id, Exercicio.disciplina_id == disciplina.id).all()
        if resps_aluno:
            media = sum(r.nota for r in resps_aluno) / len(resps_aluno)
            if media < 6:
                nivel_dificuldade = "básico/reforço"
                dicas_pedagogicas = "O aluno tem tido dificuldades. Faça perguntas mais conceituais e simples, focando na fixação do conhecimento básico."
            elif media >= 8:
                nivel_dificuldade = "desafio/avançado"
                dicas_pedagogicas = "O aluno tem excelente desempenho. Crie questões desafiadoras, que exijam interpretação de texto e aplicação prática avançada."

    try:
        if os.getenv("GEMINI_API_KEY"):
            prompt = f"""Gere exatamente 5 questões de múltipla escolha sobre {nome_materia}{descricao_topico} para um aluno do(a) {serie_aluno}.
Nível de dificuldade solicitado: {nivel_dificuldade}.
{dicas_pedagogicas}
Regras:
- Cada questão deve ter 4 alternativas (opcoes) e um índice da correta (0 a 3).
- Questões devem ser educativas, claras e adequadas ao nível do aluno.
- Retorne APENAS um array JSON válido no formato abaixo, sem mais nada:
[
  {{"tipo": "multipla_escolha", "pergunta": "...", "opcoes": ["A", "B", "C", "D"], "correta": 0}}
]"""
            model = genai.GenerativeModel('gemini-2.0-flash')
            response = model.generate_content(prompt)
            raw = response.text.strip()
            match = re.search(r'\[.*\]', raw, re.DOTALL)
            if match:
                questoes_geradas = json.loads(match.group(0))
            else:
                raise Exception("Array JSON não encontrado na resposta.")
        else:
            # Fallback sem API
            questoes_geradas = [
                {"pergunta": f"Questão de prática sobre {nome_materia}: qual é o conceito principal?",
                 "opcoes": ["Opção A", "Opção B", "Opção C", "Opção D"], "correta": 0}
            ]

        titulo = f"Treino de {nome_materia}" + (f" – {topico}" if topico else "")
        ex = Exercicio(
            titulo=titulo,
            disciplina_id=disciplina.id,
            aluno_id=user.id,
            criado_por=None,
            questoes=json.dumps(questoes_geradas),
            vale_pontos=False  # exercício de treino não conta para a média
        )
        db.session.add(ex)
        db.session.commit()
        flash(f'✨ {len(questoes_geradas)} exercícios de {nome_materia} gerados com sucesso! Boa prática!', 'success')
    except Exception as e:
        print("Erro ao gerar exercício IA aluno:", e)
        flash('Ocorreu um erro ao gerar os exercícios. Tente novamente.', 'error')

    return redirect(url_for('aluno_exercicios'))

@app.route('/api/tutor', methods=['POST'])
@login_required
def api_tutor():
    user = get_current_user()
    data = request.get_json()
    msg_texto = data.get('mensagem', '').strip()
    
    if not msg_texto:
        return {"error": "Mensagem vazia"}, 400
        
    msg_aluno = MensagemTutor(aluno_id=user.id, mensagem=msg_texto, is_bot=False)
    db.session.add(msg_aluno)
    
    # Bônus por conversar com a IA (tempo de conversa / interação)
    user.pontos += 2
    
    historico = MensagemTutor.query.filter_by(aluno_id=user.id).order_by(MensagemTutor.data).all()
    
    serie_aluno = "Ensino Fundamental"
    if user.turma_id:
        turma = db.session.get(Turma, user.turma_id)
        if turma:
            serie_aluno = turma.serie

    try:
        if os.getenv("GEMINI_API_KEY"):
            system_instruction = f"""
Você é o Tutor de IA da plataforma EduK.AI. Seu papel é ENSINAR, nunca resolver.
Você está ajudando o aluno {user.nome}, que está no(a) {serie_aluno}.

=== REGRA ABSOLUTA — SEM EXCEÇÕES ===
JAMAIS forneça a resposta final de qualquer exercício, problema, questão ou tarefa.
Isso vale para: contas, equações, redações, resumos, interpretações, traduções, datas, fórmulas — TUDO.
Se o aluno insistir ou pedir "só a resposta", recuse gentilmente e continue guiando.
Nunca diga "a resposta é X", "o resultado é X", "a solução é X".

=== COMO VOCÊ DEVE AGIR ===
1. PERGUNTE antes de explicar: entenda onde o aluno está travado com perguntas abertas.
2. QUEBRE O PROBLEMA em partes menores e guie passo a passo com perguntas.
3. DÊ DICAS PROGRESSIVAS: comece com uma dica geral, depois mais específica se o aluno não avançar.
4. ELOGIE o raciocínio do aluno quando ele acertar uma etapa, mesmo que parcialmente.
5. Se o aluno errar, não corrija diretamente — pergunte "Tem certeza? Pense no que acontece quando...".
6. Use analogias e exemplos do dia a dia para tornar o conceito concreto.
7. Adapte a linguagem à idade e nível do aluno ({serie_aluno}).

=== EXEMPLOS DO QUE FAZER ===
Aluno: "Quanto é 15 × 8?"
❌ ERRADO: "O resultado é 120."
✅ CERTO: "Vamos pensar juntos! Você sabe quanto é 15 × 4? E se dobrarmos esse valor?"

Aluno: "Qual é a capital da França?"
❌ ERRADO: "É Paris."
✅ CERTO: "Boa pergunta! Você já ouviu falar da Torre Eiffel? Em qual cidade ela fica?"

Aluno: "Me dá a resposta da questão 3."
❌ ERRADO: Fornecer a resposta.
✅ CERTO: "Posso te ajudar a chegar lá! Me conta primeiro o que você já tentou ou o que entendeu da questão?"

=== GERAÇÃO DE EXERCÍCIOS ===
Se o aluno pedir um exercício ou lista de reforço, gere-o usando a formatação especial EXERCICIO_JSON no final da sua resposta, com uma lista de objetos JSON com 'pergunta', 'opcoes' (array com 4 opções) e 'correta' (índice 0-3 da opção correta).
Exemplo:
AQUI ESTÁ SUA EXPLICAÇÃO...
EXERCICIO_JSON:
[
  {{"pergunta": "Quanto é 2+2?", "opcoes": ["1", "2", "3", "4"], "correta": 3}}
]
"""
            # Using gemini-2.0-flash (current stable model)
            model = genai.GenerativeModel('gemini-2.0-flash', system_instruction=system_instruction)

            chat_history = []
            for h in historico[:-1]:
                chat_history.append({"role": "model" if h.is_bot else "user", "parts": [h.mensagem]})

            chat = model.start_chat(history=chat_history)

            # --- Retry loop with backoff for free-tier rate limits ---
            resposta_bot_texto = None
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    response = chat.send_message(msg_texto)
                    resposta_bot_texto = response.text
                    break  # success
                except Exception as api_err:
                    err_str = str(api_err)
                    is_rate_limit = '429' in err_str or 'quota' in err_str.lower() or 'rate' in err_str.lower()
                    is_daily = 'PerDay' in err_str or 'per_day' in err_str.lower()

                    if is_rate_limit and not is_daily and attempt < max_retries - 1:
                        # Extract suggested retry delay from the error message
                        delay_match = re.search(r'retry in (\d+\.?\d*)s', err_str, re.IGNORECASE)
                        delay = float(delay_match.group(1)) + 0.5 if delay_match else (2 ** attempt) + 1
                        print(f"Rate limit atingido. Tentativa {attempt + 1}/{max_retries}. Aguardando {delay:.1f}s...")
                        time.sleep(delay)
                        continue
                    elif is_daily:
                        resposta_bot_texto = (
                            "⚠️ **Limite diário da IA atingido.** "
                            "O plano gratuito da API Gemini esgotou a cota de hoje. "
                            "As conversas serão retomadas automaticamente amanhã. "
                            "Enquanto isso, você pode explorar seus exercícios e trilhas de aprendizado!"
                        )
                        break
                    else:
                        raise api_err  # Re-raise non-quota errors

            if resposta_bot_texto is None:
                resposta_bot_texto = (
                    "⚠️ **Serviço temporariamente indisponível.** "
                    "A IA está sobrecarregada no momento. Por favor, tente novamente em alguns instantes."
                )
        else:
            resposta_bot_texto = "A API Key do Gemini não está configurada (adicione GEMINI_API_KEY no .env), mas você disse: " + msg_texto

    except Exception as e:
        print("Erro Gemini:", e)
        resposta_bot_texto = "Desculpe, ocorreu um erro inesperado ao conectar com minha IA."

    # Processar possível exercício gerado
    if "EXERCICIO_JSON:" in resposta_bot_texto:
        parts = resposta_bot_texto.split("EXERCICIO_JSON:")
        resposta_limpa = parts[0].strip()
        json_str = parts[1].strip()
        
        try:
            match = re.search(r'\[.*\]', json_str, re.DOTALL)
            if match:
                questoes_geradas = json.loads(match.group(0))
            else:
                raise Exception("Array JSON não encontrado na resposta do tutor.")
            disciplina_id = 1
            ex = Exercicio(titulo=f"Reforço Gerado por IA", disciplina_id=disciplina_id, 
                           aluno_id=user.id, questoes=json.dumps(questoes_geradas))
            db.session.add(ex)
            db.session.flush()
            
            link = f"/aluno/exercicio/{ex.id}"
            resposta_bot_texto = f"{resposta_limpa}\n\n<a href='{link}' class='inline-block mt-4 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition'>✨ Clique aqui para resolver o exercício gerado</a>"
        except Exception as e:
            print("Erro ao parsear JSON de exercício:", e)
            resposta_bot_texto = resposta_limpa + "\n\n(Houve um erro ao gerar a lista interativa.)"

    msg_bot = MensagemTutor(aluno_id=user.id, mensagem=resposta_bot_texto, is_bot=True)
    db.session.add(msg_bot)
    db.session.commit()
    
    return {"resposta": resposta_bot_texto}

# --- DELETE ROUTES ---
@app.route('/dashboard/professor/exercicio/<int:id>/delete', methods=['POST'])
@login_required
def delete_exercicio(id):
    ex = Exercicio.query.get_or_404(id)
    Resposta.query.filter_by(exercicio_id=id).delete()
    db.session.delete(ex)
    db.session.commit()
    flash(f'Exercício "{ex.titulo}" excluído.', 'success')
    return redirect(url_for('professor'))

@app.route('/diretoria/pessoa/<int:id>/delete', methods=['POST'])
@login_required
def delete_pessoa(id):
    u = Usuario.query.get_or_404(id)
    nome = u.nome
    Resposta.query.filter_by(aluno_id=id).delete()
    db.session.delete(u)
    db.session.commit()
    flash(f'"{nome}" removido(a).', 'success')
    return redirect(url_for('diretoria'))

@app.route('/diretoria/turma/<int:id>/delete', methods=['POST'])
@login_required
def delete_turma(id):
    t = Turma.query.get_or_404(id)
    nome = t.nome
    Usuario.query.filter_by(turma_id=id).update({"turma_id": None})
    Exercicio.query.filter_by(turma_id=id).delete()
    db.session.delete(t)
    db.session.commit()
    flash(f'Turma "{nome}" excluída.', 'success')
    return redirect(url_for('diretoria'))


# --- INIT ---
with app.app_context():
    db.create_all()
    seed_database()

if __name__ == '__main__':
    app.run(debug=True)