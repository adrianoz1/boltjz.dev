import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { buscarRanking, type PosRanking } from '../api'
import { FaceMoeda } from '../components/Moeda'

export default function RankingPagina() {
  const [lista, setLista] = useState<PosRanking[] | null>(null)
  const [erro, setErro] = useState('')
  useEffect(() => { buscarRanking().then(r => setLista(r.ranking)).catch(e => setErro(e.message)) }, [])
  return (
    <section className="wrap pagina">
      <h1>Ranking <em>do Bolt</em></h1>
      <p className="sub esquerda">Quem mais aprendeu e ajudou. O XP vem de concluir aulas, responder e ser útil para os outros. <Link to="/raios#niveis">Ver os níveis</Link></p>
      {erro && <p className="erro">{erro}</p>}
      {!lista && !erro && <p className="carregando">Carregando…</p>}
      {lista && lista.length === 0 && <p className="vazio">Ninguém pontuou ainda. Conclua uma aula e apareça aqui!</p>}
      {lista && lista.length > 0 && (
        <ol className="ranking">
          {lista.map((r, i) => (
            <li key={i} className={r.eu ? 'eu' : ''}>
              <span className="pos">{i < 3 ? ['🥇', '🥈', '🥉'][i] : `${i + 1}º`}</span>
              <span className={r.cosmeticos.includes('nome-dourado') ? 'nome dourado' : 'nome'}>
                {r.nome}{r.cosmeticos.includes('selo-raio') && <FaceMoeda tamanho={14} titulo="Selo Raio" />}{r.eu && ' (você)'}
              </span>
              <span className="com-nivel">{r.nivel}</span>
              <b>{r.xp.toLocaleString('pt-BR')} XP</b>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}
