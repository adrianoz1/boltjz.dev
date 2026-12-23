import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { buscarMe, type Me, type Oferta } from '../api'
import Contador from '../components/Contador'
import { Raios } from '../components/Moeda'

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
      <Link to="/raios#niveis" className="faixa-raios">
        <Raios valor={me.perfil.raios} tamanho={22} />
        <span><b>{me.perfil.nivel.nome}</b> · {me.perfil.xp} XP</span>
        <span className="faixa-acao">Ver carteira e loja →</span>
      </Link>

      <h2>Conteúdos</h2>
      <div className="grade">
        {me.produtos.map(p => (
          <Link key={p.produto} to={ROTAS[p.produto] || '/painel'} className="card card-link">
            <span className="selo">Liberado</span>
            <h3>{p.nome}</h3>
            {p.expiraEm && <Contador ate={p.expiraEm} rotulo="Seu acesso termina em" />}
            <p>Acessar →</p>
          </Link>
        ))}
        {me.gratuitos.map(g => {
          const miolo = (
            <>
              {g.capa && <img src={g.capa} alt="" loading="lazy" />}
              <div>
                {g.status && <span className="selo selo-sec">{g.status}</span>}
                <h3>{g.titulo}</h3>
                <p>{g.descricao}</p>
              </div>
            </>
          )
          return g.rota ? (
            <Link key={g.id} to={g.rota} className="card card-link card-capa">{miolo}</Link>
          ) : (
            <a key={g.id} href={g.url} target="_blank" rel="noopener noreferrer" className="card card-link card-capa">{miolo}</a>
          )
        })}
        {me.oferta && <CardOferta oferta={me.oferta} />}
      </div>
    </section>
  )
}

function CardOferta({ oferta }: { oferta: Oferta }) {
  const [fechada, setFechada] = useState(new Date(oferta.fecha).getTime() <= Date.now())
  const href = fechada ? oferta.espera : oferta.url
  return (
    <a href={href} target="_blank" rel="noopener" className="card card-link card-oferta">
      <span className={fechada ? 'selo selo-sec' : 'selo'}>{fechada ? 'Inscrições encerradas' : 'Inscrições abertas'}</span>
      <h3>{oferta.titulo}</h3>
      <p>{oferta.expirou ? 'Seu mês de mentoria terminou. Quer continuar? Garanta sua vaga.' : oferta.descricao}</p>
      {!fechada && <Contador ate={oferta.fecha} rotulo="Fecha em" aoAcabar={() => setFechada(true)} />}
      <p className="acao">{fechada ? 'Entrar na lista de espera →' : 'Quero minha vaga →'}</p>
    </a>
  )
}
