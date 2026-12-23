import { useEffect, useState } from 'react'
import {
  buscarEconomia, buscarExtrato, buscarLoja, buscarMe, publicarPerfil, resgatar,
  type ItemLoja, type Lancamento, type Me,
} from '../api'
import Moeda, { FaceMoeda, Raios } from '../components/Moeda'
import { ligarSom, somLigado, somMoeda } from '../lib/som'

const SOBRE: Record<string, string> = {
  'Estagiário': 'Todo mundo começa aqui.',
  'Júnior': 'Já concluiu aulas e começou a participar.',
  'Pleno': 'Estuda com constância e ajuda os outros.',
  'Sênior': 'Referência nas dúvidas: as respostas dele ajudam de verdade.',
  'Staff': 'Pouca gente chega aqui. Puxa a comunidade junto.',
  'Principal': 'O topo da carreira no Bolt.',
}

function Niveis({ niveis, xp }: { niveis: { xp: number; nome: string }[]; xp: number }) {
  const atual = niveis.reduce((a, n, i) => (xp >= n.xp ? i : a), 0)
  return (
    <ol className="niveis">
      {niveis.map((n, i) => {
        const estado = i < atual ? 'feito' : i === atual ? 'atual' : 'futuro'
        return (
          <li key={n.nome} className={estado}>
            <span className="niveis-marca" aria-hidden="true">{estado === 'feito' ? '✓' : i + 1}</span>
            <div className="niveis-info">
              <b>{n.nome}</b>
              <small>{SOBRE[n.nome] || ''}</small>
            </div>
            <span className="niveis-xp">{n.xp === 0 ? 'início' : `${n.xp.toLocaleString('pt-BR')} XP`}</span>
            <span className="niveis-estado">
              {estado === 'feito' ? 'alcançado' : estado === 'atual' ? 'você está aqui' : `faltam ${(n.xp - xp).toLocaleString('pt-BR')} XP`}
            </span>
          </li>
        )
      })}
    </ol>
  )
}

const data = (iso: string) => new Date(iso).toLocaleDateString('pt-BR', { day: '2-digit', month: 'short' })

export default function RaiosPagina() {
  const [me, setMe] = useState<Me | null>(null)
  const [loja, setLoja] = useState<ItemLoja[]>([])
  const [extrato, setExtrato] = useState<Lancamento[]>([])
  const [eco, setEco] = useState<{ emitidos: number; queimados: number; circulando: number } | null>(null)
  const [erro, setErro] = useState('')
  const [aviso, setAviso] = useState('')
  const [copiado, setCopiado] = useState(false)
  const [som, setSom] = useState(somLigado())

  const carregar = () => {
    buscarMe().then(setMe).catch(e => setErro(e.message))
    buscarLoja().then(r => setLoja(r.itens)).catch(() => {})
    buscarExtrato().then(r => setExtrato(r.lancamentos)).catch(() => {})
    buscarEconomia().then(setEco).catch(() => {})
  }
  useEffect(carregar, [])
  useEffect(() => {
    if (me && location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [!!me])

  if (erro) return <section className="wrap pagina"><p className="erro">{erro}</p></section>
  if (!me) return <section className="wrap pagina"><p className="carregando">Carregando…</p></section>

  const p = me.perfil
  const R = me.regras
  const prox = p.nivel.proximo
  const pct = prox ? ((p.xp - p.nivel.minimo) / (prox.xp - p.nivel.minimo)) * 100 : 100
  const link = `${location.origin}/criar-conta?ref=${p.codigo}`

  async function comprar(it: ItemLoja) {
    const msg = it.tipo === 'cupom' ? `Trocar ${it.preco} raios por "${it.titulo}"?` : `Comprar "${it.titulo}" por ${it.preco} raios?`
    if (!confirm(msg)) return
    setAviso('')
    try {
      const r = await resgatar(it.id)
      publicarPerfil(r.perfil)
      setAviso(r.codigo ? `Seu cupom: ${r.codigo}. Ele também fica guardado aqui na loja.` : 'Item liberado!')
      carregar()
    } catch (e) {
      setAviso((e as Error).message)
    }
  }

  return (
    <section className="wrap pagina raios-pagina">
      <div className="carteira">
        <Moeda tamanho={150} />
        <div>
          <span className="tag">$RAIO</span>
          <h1><Raios valor={p.raios} tamanho={40} /></h1>
          <p className="carteira-nivel"><a href="#niveis"><b>{p.nivel.nome}</b></a> · {p.xp.toLocaleString('pt-BR')} XP{p.sequencia > 1 ? ` · 🔥 ${p.sequencia} dias seguidos` : ''}</p>
          <div className="barra" aria-label={prox ? `Faltam ${prox.xp - p.xp} XP para ${prox.nome}` : 'Nível máximo'}><span style={{ width: `${pct}%` }} /></div>
          <button className="link som" onClick={() => { const v = !som; ligarSom(v); setSom(v); if (v) somMoeda() }}>
            {som ? '🔊 Som das moedas ligado' : '🔇 Som das moedas desligado'}
          </button>
          <small className="dica">{prox ? `Faltam ${(prox.xp - p.xp).toLocaleString('pt-BR')} XP para ${prox.nome}` : 'Você chegou ao topo da carreira!'}</small>
        </div>
      </div>

      <h2 id="niveis">Níveis</h2>
      <p className="dica">Seu nível sobe com o XP, que você nunca perde gastando raios.</p>
      <Niveis niveis={R.niveis} xp={p.xp} />

      <h2>Como ganhar</h2>
      <div className="grade regras">
        <div className="card"><h3>Conclua aulas</h3><p><FaceMoeda tamanho={14} /> +{R.aula.raios} e +{R.aula.xp} XP por aula assistida (80%). Terminou o curso: <FaceMoeda tamanho={14} /> +{R.curso.raios} e +{R.curso.xp} XP.</p></div>
        <div className="card"><h3>Ajude quem está estudando</h3><p>Quando quem perguntou marca sua resposta com "isso me ajudou": <FaceMoeda tamanho={14} /> +{R.ajudou.raios} e +{R.ajudou.xp} XP. Cada raio que você recebe: +{R.darRaio.autor} e +{R.darRaio.xp_autor} XP.</p></div>
        <div className="card"><h3>Participe</h3><p>Comentar: +{R.comentar.xp} XP · responder alguém: +{R.responder.xp} XP (até {R.responder.limite_dia} por dia). {R.sequencia.dias} dias seguidos estudando: <FaceMoeda tamanho={14} /> +{R.sequencia.raios}.</p></div>
        <div className="card"><h3>Indique</h3><p><FaceMoeda tamanho={14} /> +{R.indicacao.raios} quando a pessoa indicada conclui a primeira aula (até {R.indicacao.limite_mes} por mês).</p></div>
      </div>

      <h2>Seu link de indicação</h2>
      <div className="card indica">
        <code>{link}</code>
        <button className="btn btn-peq" onClick={() => { navigator.clipboard?.writeText(link); setCopiado(true); setTimeout(() => setCopiado(false), 2000) }}>
          {copiado ? 'Copiado!' : 'Copiar link'}
        </button>
        <p className="dica">{p.indicados ? `${p.indicados} indicação${p.indicados > 1 ? 'ões' : ''} já renderam raios.` : 'Ninguém concluiu uma aula pelo seu link ainda.'}</p>
      </div>

      <h2>Loja</h2>
      {aviso && <p className="aviso" role="status">{aviso}</p>}
      <div className="grade">
        {loja.map(it => (
          <div key={it.id} className="card loja-item">
            <span className="selo selo-sec">{it.tipo === 'cupom' ? 'cupom' : 'visual'}</span>
            <h3>{it.titulo}</h3>
            <p>{it.descricao}</p>
            <p className="preco"><Raios valor={it.preco} /></p>
            {it.comprado ? <span className="aula-feita">✓ Você já tem</span>
              : it.codigo ? <p>Seu cupom: <code className="cupom">{it.codigo}</code></p>
              : it.tipo === 'cupom' && !it.disponivel ? <span className="dica">Esgotado por enquanto</span>
              : <button className="btn btn-peq" onClick={() => comprar(it)} disabled={p.raios < it.preco}>
                  {p.raios < it.preco ? `Faltam ${it.preco - p.raios} raios` : 'Resgatar'}
                </button>}
          </div>
        ))}
      </div>

      <h2>Extrato</h2>
      {extrato.length === 0 ? <p className="vazio">Nada por aqui ainda.</p> : (
        <ul className="extrato">
          {extrato.map((l, i) => (
            <li key={i}>
              <span className="dica">{data(l.criadoEm)}</span>
              <span className="extrato-desc">{l.descricao}</span>
              {l.xp !== 0 && <span className={l.xp > 0 ? 'mais' : 'menos'}>{l.xp > 0 ? '+' : ''}{l.xp} XP</span>}
              {l.raios !== 0 && <span className={l.raios > 0 ? 'mais' : 'menos'}><FaceMoeda tamanho={14} /> {l.raios > 0 ? '+' : ''}{l.raios}</span>}
            </li>
          ))}
        </ul>
      )}

      {eco && (
        <>
          <h2>Economia do Bolt</h2>
          <div className="grade eco">
            <div className="card"><small>Raios já criados</small><b><Raios valor={eco.emitidos} /></b></div>
            <div className="card"><small>Queimados para sempre 🔥</small><b><Raios valor={eco.queimados} /></b></div>
            <div className="card"><small>Circulando</small><b><Raios valor={Math.max(0, eco.circulando)} /></b></div>
          </div>
          <p className="dica termos">Cada raio dado num comentário queima 1, e tudo o que é gasto na loja ou para fixar também é queimado. Os raios valem só dentro da plataforma do Bolt: não têm valor em dinheiro, não podem ser vendidos nem transferidos para fora, e as regras podem mudar para manter a economia justa.</p>
        </>
      )}
    </section>
  )
}
