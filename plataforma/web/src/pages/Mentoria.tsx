import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { buscarMentoria, ErroApi, type Mentoria } from '../api'
import Contador from '../components/Contador'

export default function MentoriaPagina() {
  const [dados, setDados] = useState<Mentoria | null>(null)
  const [erro, setErro] = useState<{ status: number; msg: string } | null>(null)

  useEffect(() => {
    buscarMentoria().then(setDados).catch(e => setErro({ status: e instanceof ErroApi ? e.status : 0, msg: e.message }))
  }, [])

  if (erro)
    return (
      <section className="wrap pagina">
        <h1>Mentoria <em>1:1</em></h1>
        <p className="erro">{erro.msg}</p>
        {erro.status === 403 && (
          <p className="vazio">Quer entrar na mentoria? <a href="https://boltjz.dev/consultoria/?utm_source=app.boltjz.dev&utm_medium=mentoria&utm_campaign=mentoria-1">Conheça a mentoria</a>. Se já comprou, entre com o email da compra.</p>
        )}
        <p><Link to="/painel">← Voltar</Link></p>
      </section>
    )
  if (!dados) return <section className="wrap pagina"><p className="carregando">Carregando…</p></section>

  return (
    <section className="wrap pagina">
      <p><Link to="/painel">← Início</Link></p>
      <h1>{dados.titulo.split(' ')[0]} <em>{dados.titulo.split(' ').slice(1).join(' ')}</em></h1>
      <p className="sub esquerda">{dados.boasVindas}</p>
      {dados.expiraEm && <Contador ate={dados.expiraEm} rotulo="Seu acesso termina em" />}
      <div className="grade">
        {dados.recursos.map(r => (
          <div key={r.id} className="card">
            <h3>{r.titulo}</h3>
            <p>{r.descricao}</p>
            {r.url ? (
              <a className="btn btn-peq" href={r.url} target="_blank" rel="noopener noreferrer">{r.rotulo}</a>
            ) : (
              <span className="selo selo-sec">em breve</span>
            )}
          </div>
        ))}
      </div>
    </section>
  )
}
