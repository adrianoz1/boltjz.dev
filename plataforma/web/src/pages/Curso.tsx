import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { avisarGanhos, buscarCurso, concluirAula, iniciarAula, publicarPerfil, type Aula, type Curso } from '../api'
import Comentarios from '../components/Comentarios'
import { FaceMoeda } from '../components/Moeda'

const META = 0.8 // precisa assistir 80% da aula para concluir

declare global {
  interface Window { YT?: any; onYouTubeIframeAPIReady?: () => void }
}

let apiPromessa: Promise<any> | null = null
function carregarYouTube(): Promise<any> {
  if (window.YT?.Player) return Promise.resolve(window.YT)
  if (!apiPromessa) {
    apiPromessa = new Promise(res => {
      const anterior = window.onYouTubeIframeAPIReady
      window.onYouTubeIframeAPIReady = () => { anterior?.(); res(window.YT) }
      const s = document.createElement('script')
      s.src = 'https://www.youtube.com/iframe_api'
      document.head.appendChild(s)
    })
  }
  return apiPromessa
}

/** Player do YouTube que conta os segundos realmente assistidos (pular não conta). */
function Player({ aula, chave, aoProgresso }: { aula: Aula; chave: string; aoProgresso: (p: number) => void }) {
  const alvo = useRef<HTMLDivElement>(null)
  useEffect(() => {
    let player: any, timer: number | undefined, vivo = true
    const visto = new Set<number>()
    try { (JSON.parse(localStorage.getItem(chave) || '[]') as number[]).forEach(s => visto.add(s)) } catch { /* sem storage */ }
    const total = () => aula.segundos || player?.getDuration?.() || 0
    const informar = () => { const t = total(); if (t) aoProgresso(Math.min(1, visto.size / t)) }
    informar()
    carregarYouTube().then(YT => {
      if (!vivo || !alvo.current) return
      player = new YT.Player(alvo.current, {
        videoId: aula.youtube,
        host: 'https://www.youtube-nocookie.com',
        playerVars: { rel: 0, modestbranding: 1, playsinline: 1 },
        events: {
          onStateChange: (e: any) => {
            clearInterval(timer)
            if (e.data === YT.PlayerState.PLAYING) {
              timer = window.setInterval(() => {
                if (player.getPlaybackRate?.() > 2.01) return
                visto.add(Math.floor(player.getCurrentTime()))
                try { localStorage.setItem(chave, JSON.stringify([...visto])) } catch { /* sem storage */ }
                informar()
              }, 1000)
            }
          },
        },
      })
    })
    return () => { vivo = false; clearInterval(timer); try { player?.destroy() } catch { /* já destruído */ } }
  }, [aula.youtube, chave])
  return <div className="player"><div ref={alvo} /></div>
}

export default function CursoPagina() {
  const { curso = '', aula } = useParams()
  const ir = useNavigate()
  const [dados, setDados] = useState<Curso | null>(null)
  const [erro, setErro] = useState('')
  const [progresso, setProgresso] = useState(0)
  const [concluindo, setConcluindo] = useState(false)
  const [aviso, setAviso] = useState('')

  useEffect(() => { buscarCurso(curso).then(setDados).catch(e => setErro(e.message)) }, [curso])

  const atual = dados ? (dados.aulas.find(a => a.id === aula) || dados.aulas[0]) : null
  useEffect(() => {
    if (!atual) return
    setProgresso(0); setAviso('')
    iniciarAula(curso, atual.id).catch(() => {})
  }, [curso, atual?.id])

  if (erro) return <section className="wrap pagina"><p className="erro">{erro}</p><p><Link to="/painel">← Início</Link></p></section>
  if (!dados || !atual) return <section className="wrap pagina"><p className="carregando">Carregando…</p></section>

  const i = dados.aulas.indexOf(atual)
  const proxima = dados.aulas[i + 1]
  const feita = dados.concluidas.includes(atual.id)
  const pronto = progresso >= META
  const r = dados.recompensas

  async function concluir() {
    setConcluindo(true); setAviso('')
    try {
      const res = await concluirAula(curso, atual!.id)
      avisarGanhos(res.ganhos)
      publicarPerfil(res.perfil)
      setDados(d => d && ({ ...d, concluidas: [...new Set([...d.concluidas, atual!.id])] }))
    } catch (e) {
      setAviso((e as Error).message)
    } finally {
      setConcluindo(false)
    }
  }

  return (
    <section className="wrap pagina curso">
      <p><Link to="/painel">← Início</Link></p>
      <h1 className="curso-titulo">{dados.titulo}</h1>
      <div className="curso-progresso" aria-label={`${dados.concluidas.length} de ${dados.aulas.length} aulas concluídas`}>
        <div className="barra"><span style={{ width: `${(dados.concluidas.length / dados.aulas.length) * 100}%` }} /></div>
        <small>{dados.concluidas.length}/{dados.aulas.length} aulas · terminar o curso vale <FaceMoeda tamanho={14} /> {r.curso.raios} + {r.curso.xp} XP</small>
      </div>

      <div className="curso-grade">
        <div className="curso-principal">
          <Player key={atual.id} aula={atual} chave={`boltjz.visto.${curso}.${atual.id}`} aoProgresso={setProgresso} />
          <div className="aula-cabeca">
            <span className="selo selo-sec">{atual.numero}</span>
            <h2>{atual.titulo}</h2>
          </div>
          <div className="aula-acoes">
            {feita ? (
              <span className="aula-feita">✓ Aula concluída</span>
            ) : (
              <>
                <button className="btn btn-peq" onClick={concluir} disabled={!pronto || concluindo}
                  title={pronto ? '' : 'Assista a pelo menos 80% da aula para concluir'}>
                  {concluindo ? 'Concluindo…' : <>Concluir aula · <FaceMoeda tamanho={16} /> +{r.aula.raios} · +{r.aula.xp} XP</>}
                </button>
                <span className="aula-meta">
                  <span className="barra mini"><span style={{ width: `${Math.min(100, (progresso / META) * 100)}%` }} /></span>
                  {pronto ? 'Pronto para concluir' : `${Math.round(progresso * 100)}% assistido · precisa de 80%`}
                </span>
              </>
            )}
            {proxima && <button className="btn btn-sec btn-peq" onClick={() => ir(`/curso/${curso}/${proxima.id}`)}>Próxima aula →</button>}
          </div>
          {aviso && <p className="erro">{aviso}</p>}
        </div>

        <aside className="aulas">
          <h3>Aulas</h3>
          <ol>
            {dados.aulas.map(a => (
              <li key={a.id}>
                <Link to={`/curso/${curso}/${a.id}`} className={a.id === atual.id ? 'ativa' : ''} aria-current={a.id === atual.id ? 'page' : undefined}>
                  <img src={`https://i.ytimg.com/vi/${a.youtube}/mqdefault.jpg`} alt="" loading="lazy" />
                  <span>
                    <small>{a.numero}{a.duracao ? ` · ${a.duracao}` : ''}{dados.concluidas.includes(a.id) ? ' · ✓' : ''}</small>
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
