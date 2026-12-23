import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { buscarCurso, type Curso } from '../api'
import Comentarios from '../components/Comentarios'

export default function CursoPagina() {
  const { curso = '', aula } = useParams()
  const ir = useNavigate()
  const [dados, setDados] = useState<Curso | null>(null)
  const [erro, setErro] = useState('')

  useEffect(() => { buscarCurso(curso).then(setDados).catch(e => setErro(e.message)) }, [curso])

  if (erro) return <section className="wrap pagina"><p className="erro">{erro}</p><p><Link to="/painel">← Início</Link></p></section>
  if (!dados) return <section className="wrap pagina"><p className="carregando">Carregando…</p></section>

  const atual = dados.aulas.find(a => a.id === aula) || dados.aulas[0]
  const i = dados.aulas.indexOf(atual)
  const proxima = dados.aulas[i + 1]

  return (
    <section className="wrap pagina curso">
      <p><Link to="/painel">← Início</Link></p>
      <h1 className="curso-titulo">{dados.titulo}</h1>

      <div className="curso-grade">
        <div className="curso-principal">
          <div className="player">
            <iframe
              key={atual.youtube}
              src={`https://www.youtube-nocookie.com/embed/${atual.youtube}?rel=0&modestbranding=1`}
              title={atual.titulo}
              allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
              referrerPolicy="strict-origin-when-cross-origin"
              allowFullScreen
            />
          </div>
          <div className="aula-cabeca">
            <span className="selo selo-sec">{atual.numero}</span>
            <h2>{atual.titulo}</h2>
            {proxima && (
              <button className="btn btn-peq" onClick={() => ir(`/curso/${curso}/${proxima.id}`)}>Próxima aula →</button>
            )}
          </div>
        </div>

        <aside className="aulas">
          <h3>Aulas</h3>
          <ol>
            {dados.aulas.map(a => (
              <li key={a.id}>
                <Link to={`/curso/${curso}/${a.id}`} className={a.id === atual.id ? 'ativa' : ''} aria-current={a.id === atual.id ? 'page' : undefined}>
                  <img src={`https://i.ytimg.com/vi/${a.youtube}/mqdefault.jpg`} alt="" loading="lazy" />
                  <span>
                    <small>{a.numero}{a.duracao ? ` · ${a.duracao}` : ''}</small>
                    {a.titulo}
                  </span>
                </Link>
              </li>
            ))}
          </ol>
        </aside>
      </div>

      <Comentarios key={`${curso}/${atual.id}`} curso={curso} aula={atual.id} />
    </section>
  )
}
