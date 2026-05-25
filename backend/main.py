from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Edukai Platform API", version="1.0.0")

# Enable CORS for the frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"], # Vite default port
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def read_root():
    return {"message": "Bem-vindo à API da Plataforma Edukai!"}

@app.get("/api/tutor/chat")
def tutor_chat(message: str):
    # Mock do tutor de IA para testes iniciais
    return {"response": f"Você disse: '{message}'. Como posso ajudar com seus estudos hoje?"}

@app.get("/api/aluno/trilhas")
def get_trilhas():
    # Mock das trilhas de aprendizagem
    return {
        "trilhas": [
            {"id": 1, "materia": "Matemática", "titulo": "Frações e Proporções", "progresso": 40},
            {"id": 2, "materia": "História", "titulo": "Revolução Industrial", "progresso": 10},
            {"id": 3, "materia": "Ciências", "titulo": "O Sistema Solar", "progresso": 85}
        ]
    }
