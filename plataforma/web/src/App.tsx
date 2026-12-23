import { useEffect, useState, type ReactNode } from 'react'
import { BrowserRouter, Link, Navigate, NavLink, Route, Routes, useLocation } from 'react-router-dom'
import { sair, sessaoAtual } from './auth'
import { Entrar, CriarConta, Confirmar, EsqueciSenha } from './pages/Acesso'
import Painel from './pages/Painel'
import MentoriaPagina from './pages/Mentoria'
import Perfil from './pages/Perfil'
import CursoPagina from './pages/Curso'

function useSessao() {
  const [s, setS] = useState(sessaoAtual())
  useEffect(() => {
    const atualizar = () => setS(sessaoAtual())
    window.addEventListener('sessao', atualizar)
    window.addEventListener('storage', atualizar)
    return () => { window.removeEventListener('sessao', atualizar); window.removeEventListener('storage', atualizar) }
  }, [])
  return s
}

function Protegida({ children }: { children: ReactNode }) {
  const s = useSessao()
  const local = useLocation()
  if (!s) return <Navigate to="/entrar" replace state={{ voltar: local.pathname }} />
  return <>{children}</>
}

function Topo() {
  const s = useSessao()
  return (
    <header className="topo">
      <div className="wrap topo-in">
        <Link to={s ? '/painel' : '/'} className="logo">Bolt<span>⚡</span></Link>
        {s ? (
          <nav>
            <NavLink to="/painel">Início</NavLink>
            <NavLink to="/perfil">Perfil</NavLink>
            <button className="link" onClick={() => sair()}>Sair</button>
          </nav>
        ) : (
          <nav><NavLink to="/entrar">Entrar</NavLink><NavLink to="/criar-conta" className="destaque">Criar conta</NavLink></nav>
        )}
      </div>
    </header>
  )
}

function Inicio() {
  if (sessaoAtual()) return <Navigate to="/painel" replace />
  return (
    <section className="hero wrap">
      <span className="tag">Plataforma do Bolt</span>
      <h1>Seus cursos, mentorias e conteúdos <em>num lugar só.</em></h1>
      <p className="sub">Crie sua conta grátis para acessar os conteúdos gratuitos. Se você comprou um produto, use o mesmo email da compra.</p>
      <div className="acoes">
        <Link to="/criar-conta" className="btn">Criar conta grátis</Link>
        <Link to="/entrar" className="btn btn-sec">Já tenho conta</Link>
      </div>
    </section>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <Topo />
      <main>
        <Routes>
          <Route path="/" element={<Inicio />} />
          <Route path="/entrar" element={<Entrar />} />
          <Route path="/criar-conta" element={<CriarConta />} />
          <Route path="/confirmar" element={<Confirmar />} />
          <Route path="/esqueci-senha" element={<EsqueciSenha />} />
          <Route path="/painel" element={<Protegida><Painel /></Protegida>} />
          <Route path="/mentoria" element={<Protegida><MentoriaPagina /></Protegida>} />
          <Route path="/curso/:curso/:aula?" element={<Protegida><CursoPagina /></Protegida>} />
          <Route path="/perfil" element={<Protegida><Perfil /></Protegida>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
      <footer className="rodape"><div className="wrap">Feito pelo <a href="https://boltjz.dev">Bolt ⚡</a></div></footer>
    </BrowserRouter>
  )
}
