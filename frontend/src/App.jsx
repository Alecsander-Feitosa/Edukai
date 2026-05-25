import React, { useState, useEffect } from 'react';
import './index.css';

function App() {
  const [messages, setMessages] = useState([
    { id: 1, text: "Olá! Sou o Edukai, seu tutor de IA. O que vamos aprender hoje?", sender: 'ai' }
  ]);
  const [input, setInput] = useState("");
  const [trilhas, setTrilhas] = useState([]);

  useEffect(() => {
    // Fetch mock data for learning trails from backend
    fetch("http://127.0.0.1:8000/api/aluno/trilhas")
      .then(res => res.json())
      .then(data => setTrilhas(data.trilhas || []))
      .catch(err => console.error("Error fetching trilhas", err));
  }, []);

  const sendMessage = async (e) => {
    e.preventDefault();
    if (!input.trim()) return;

    const newMessages = [...messages, { id: Date.now(), text: input, sender: 'user' }];
    setMessages(newMessages);
    const userMessage = input;
    setInput("");

    try {
      const res = await fetch(`http://127.0.0.1:8000/api/tutor/chat?message=${encodeURIComponent(userMessage)}`);
      const data = await res.json();
      setMessages(prev => [...prev, { id: Date.now(), text: data.response, sender: 'ai' }]);
    } catch (err) {
      console.error(err);
      setMessages(prev => [...prev, { id: Date.now(), text: "Erro ao conectar com o tutor.", sender: 'ai' }]);
    }
  };

  return (
    <div className="app-container">
      <header className="glass-panel" style={{ padding: '1.5rem', marginBottom: '2rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <h1 className="gradient-text">Edukai Aluno</h1>
        <div style={{ display: 'flex', gap: '1rem' }}>
          <button className="btn btn-secondary">Meu Perfil</button>
        </div>
      </header>

      <main className="main-content" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '2rem' }}>
        
        {/* Trilhas de Aprendizagem */}
        <section className="glass-panel animate-fade-in" style={{ padding: '2rem', display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
          <h2>Minhas Trilhas</h2>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            {trilhas.map(t => (
              <div key={t.id} className="glass-panel" style={{ padding: '1.5rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div>
                  <h3 style={{ color: 'var(--accent-primary)', marginBottom: '0.5rem' }}>{t.materia}</h3>
                  <p>{t.titulo}</p>
                </div>
                <div style={{ textAlign: 'right' }}>
                  <div style={{ fontSize: '1.2rem', fontWeight: 'bold' }}>{t.progresso}%</div>
                  <div style={{ width: '100px', height: '8px', background: 'var(--bg-secondary)', borderRadius: '4px', marginTop: '0.5rem' }}>
                    <div style={{ width: `${t.progresso}%`, height: '100%', background: 'var(--gradient-primary)', borderRadius: '4px' }}></div>
                  </div>
                </div>
              </div>
            ))}
          </div>
          <button className="btn btn-primary" style={{ marginTop: 'auto' }}>Explorar mais conteúdos</button>
        </section>

        {/* Chat IA */}
        <section className="glass-panel animate-fade-in" style={{ padding: '2rem', display: 'flex', flexDirection: 'column', height: '600px' }}>
          <h2>Tutor de IA</h2>
          
          <div style={{ flex: 1, overflowY: 'auto', padding: '1rem 0', display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            {messages.map(m => (
              <div key={m.id} style={{ 
                alignSelf: m.sender === 'user' ? 'flex-end' : 'flex-start',
                background: m.sender === 'user' ? 'var(--gradient-primary)' : 'var(--bg-secondary)',
                padding: '1rem',
                borderRadius: 'var(--radius-lg)',
                borderBottomRightRadius: m.sender === 'user' ? 0 : 'var(--radius-lg)',
                borderBottomLeftRadius: m.sender === 'ai' ? 0 : 'var(--radius-lg)',
                maxWidth: '80%',
                boxShadow: 'var(--shadow-sm)'
              }}>
                {m.text}
              </div>
            ))}
          </div>

          <form onSubmit={sendMessage} style={{ display: 'flex', gap: '1rem', marginTop: '1rem' }}>
            <input 
              type="text" 
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Pergunte algo sobre seus estudos..."
              style={{ 
                flex: 1, 
                padding: '1rem', 
                borderRadius: 'var(--radius-full)', 
                border: 'none', 
                background: 'var(--bg-secondary)',
                color: 'white',
                outline: 'none'
              }}
            />
            <button type="submit" className="btn btn-primary">Enviar</button>
          </form>
        </section>

      </main>
    </div>
  );
}

export default App;
