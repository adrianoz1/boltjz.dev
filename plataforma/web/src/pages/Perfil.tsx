import { useEffect, useState, type FormEvent } from 'react'
import { buscarMe, salvarNome, type Me } from '../api'
import { sair } from '../auth'

export default function Perfil() {
  const [me, setMe] = useState<Me | null>(null)
  const [nome, setNome] = useState('')
  const [msg, setMsg] = useState('')
  const [erro, setErro] = useState('')
  const [salvando, setSalvando] = useState(false)

  useEffect(() => { buscarMe().then(m => { setMe(m); setNome(m.perfil.nome) }).catch(e => setErro(e.message)) }, [])

  const salvar = async (e: FormEvent) => {
    e.preventDefault()
    setSalvando(true); setMsg(''); setErro('')
    try { const r = await salvarNome(nome); setNome(r.nome); setMsg('Nome atualizado.') }
    catch (err) { setErro(err instanceof Error ? err.message : 'Não foi possível salvar.') }
    finally { setSalvando(false) }
  }

  if (!me) return <section className="wrap pagina">{erro ? <p className="erro">{erro}</p> : <p className="carregando">Carregando…</p>}</section>

  return (
    <section className="wrap pagina estreita">
      <h1>Seu <em>perfil</em></h1>
      <div className="cartao">
        <form onSubmit={salvar}>
          <label htmlFor="email">Email</label>
          <input id="email" value={me.perfil.email} disabled />
          <label htmlFor="nome">Nome (aparece no ranking e nos comentários)</label>
          <input id="nome" value={nome} onChange={e => setNome(e.target.value)} minLength={2} maxLength={60} required />
          {erro && <p className="erro">{erro}</p>}
          {msg && <p className="ok-msg">{msg}</p>}
          <button className="btn" disabled={salvando}>{salvando ? 'Salvando…' : 'Salvar'}</button>
        </form>
        <p className="dica">{me.perfil.nivel.nome} · {me.perfil.xp} XP · {me.perfil.raios} raios</p>
        <button className="link" onClick={() => sair()}>Sair da conta</button>
      </div>
    </section>
  )
}
