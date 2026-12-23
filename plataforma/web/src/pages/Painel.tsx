import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { buscarMe, type Me } from '../api'

const ROTAS: Record<string, string> = { mentoria: '/mentoria' }

export default function Painel() {
  const [me, setMe] = useState<Me | null>(null)
  const [erro, setErro] = useState('')

  useEffect(() => { buscarMe().then(setMe).catch(e => setErro(e.message)) }, [])

  if (erro) return <section className="wrap pagina"><p className="erro">{erro}</p></section>
  if (!me) return <section className="wrap pagina"><p className="carregando">Carregando…</p></section>

  const primeiro = me.perfil.nome.split(' ')[0]
  return (
    <section className="wrap pagina">
      <h1>Olá, <em>{primeiro}</em> ⚡</h1>

      <h2>Seus produtos</h2>
      {me.produtos.length === 0 ? (
        <p className="vazio">Você ainda não tem produtos. Se comprou algo, confira se entrou com o mesmo email da compra.</p>
      ) : (
        <div className="grade">
          {me.produtos.map(p => (
            <Link key={p.produto} to={ROTAS[p.produto] || '/painel'} className="card card-link">
              <span className="selo">Liberado</span>
              <h3>{p.nome}</h3>
              <p>Acessar →</p>
            </Link>
          ))}
        </div>
      )}

      <h2>Conteúdos gratuitos</h2>
      <div className="grade">
        {me.gratuitos.map(g => (
          <a key={g.id} href={g.url} target="_blank" rel="noopener noreferrer" className="card card-link card-capa">
            {g.capa && <img src={g.capa} alt="" loading="lazy" />}
            <div>
              {g.status && <span className="selo selo-sec">{g.status}</span>}
              <h3>{g.titulo}</h3>
              <p>{g.descricao}</p>
            </div>
          </a>
        ))}
      </div>
    </section>
  )
}
