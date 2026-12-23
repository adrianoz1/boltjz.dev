import { useEffect, useMemo, useState } from 'react'
import { buscarComentarios, comentar, removerComentario, type Comentario } from '../api'

const tempo = new Intl.RelativeTimeFormat('pt-BR', { numeric: 'auto' })
function haQuanto(iso: string) {
  const s = (new Date(iso).getTime() - Date.now()) / 1000
  const passos: [number, Intl.RelativeTimeFormatUnit][] = [[60, 'second'], [60, 'minute'], [24, 'hour'], [30, 'day'], [12, 'month'], [Infinity, 'year']]
  let v = s
  for (const [tam, un] of passos) {
    if (Math.abs(v) < tam) return un === 'second' ? 'agora' : tempo.format(Math.round(v), un)
    v /= tam
  }
  return ''
}

type No = Comentario & { filhos: No[] }

function Caixa({ aoEnviar, aoCancelar, placeholder, foco }: {
  aoEnviar: (t: string) => Promise<void>; aoCancelar?: () => void; placeholder: string; foco?: boolean
}) {
  const [texto, setTexto] = useState('')
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState('')
  async function enviar() {
    if (texto.trim().length < 2) return
    setEnviando(true); setErro('')
    try { await aoEnviar(texto.trim()); setTexto('') } catch (e) { setErro((e as Error).message) } finally { setEnviando(false) }
  }
  return (
    <div className="caixa">
      <textarea value={texto} onChange={e => setTexto(e.target.value)} placeholder={placeholder} maxLength={2000} rows={3} autoFocus={foco}
        onKeyDown={e => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) enviar() }} />
      {erro && <p className="erro">{erro}</p>}
      <div className="caixa-acoes">
        {aoCancelar && <button className="btn btn-sec btn-peq" onClick={aoCancelar}>Cancelar</button>}
        <button className="btn btn-peq" onClick={enviar} disabled={enviando || texto.trim().length < 2}>{enviando ? 'Enviando…' : 'Enviar'}</button>
      </div>
    </div>
  )
}

function Item({ no, nivel, ctx }: { no: No; nivel: number; ctx: Ctx }) {
  const [aberto, setAberto] = useState(true)
  const [respondendo, setRespondendo] = useState(false)
  const total = (n: No): number => n.filhos.reduce((s, f) => s + 1 + total(f), 0)
  return (
    <li className="com">
      <div className="com-cabeca">
        <button className="com-recolher" onClick={() => setAberto(!aberto)} aria-label={aberto ? 'Recolher' : 'Expandir'} aria-expanded={aberto}>
          {aberto ? '⌃' : '⌄'}
        </button>
        {no.removido ? <span className="com-nome removido">removido</span> : <span className="com-nome">{no.autor.nome}</span>}
        {!no.removido && no.autor.equipe && <span className="com-equipe">equipe</span>}
        <time dateTime={no.criadoEm} title={new Date(no.criadoEm).toLocaleString('pt-BR')}>{haQuanto(no.criadoEm)}</time>
        {!aberto && no.filhos.length > 0 && <span className="com-oculto">+{total(no)} resposta{total(no) > 1 ? 's' : ''}</span>}
      </div>
      {aberto && (
        <div className="com-corpo">
          <p className={no.removido ? 'com-texto removido' : 'com-texto'}>{no.removido ? 'Este comentário foi removido.' : no.texto}</p>
          <div className="com-acoes">
            {!no.removido && <button className="btn btn-sec btn-peq" onClick={() => setRespondendo(!respondendo)}>Responder</button>}
            {!no.removido && (no.meu || ctx.equipe) && (
              <button className="link" onClick={() => { if (confirm('Remover este comentário?')) ctx.remover(no.id) }}>Remover</button>
            )}
          </div>
          {respondendo && (
            <Caixa foco placeholder={`Responder ${no.autor.nome}…`} aoCancelar={() => setRespondendo(false)}
              aoEnviar={async t => { await ctx.enviar(t, no.id); setRespondendo(false) }} />
          )}
          {no.filhos.length > 0 && (
            <ul className={nivel < 4 ? 'com-filhos' : 'com-filhos raso'}>
              {no.filhos.map(f => <Item key={f.id} no={f} nivel={nivel + 1} ctx={ctx} />)}
            </ul>
          )}
        </div>
      )}
    </li>
  )
}

type Ctx = { equipe: boolean; enviar: (t: string, pai?: string) => Promise<void>; remover: (id: string) => Promise<void> }

export default function Comentarios({ curso, aula }: { curso: string; aula: string }) {
  const [lista, setLista] = useState<Comentario[] | null>(null)
  const [equipe, setEquipe] = useState(false)
  const [erro, setErro] = useState('')

  useEffect(() => {
    buscarComentarios(curso, aula).then(r => { setLista(r.comentarios); setEquipe(r.equipe) }).catch(e => setErro(e.message))
  }, [curso, aula])

  const arvore = useMemo(() => {
    const nos = new Map<string, No>()
    for (const c of lista || []) nos.set(c.id, { ...c, filhos: [] })
    const raiz: No[] = []
    for (const n of nos.values()) (n.pai && nos.get(n.pai) ? nos.get(n.pai)!.filhos : raiz).push(n)
    // removidos sem resposta somem; mais novos primeiro no topo, respostas em ordem
    const vivo = (n: No): boolean => (n.filhos = n.filhos.filter(vivo), !n.removido || n.filhos.length > 0)
    return raiz.filter(vivo).reverse()
  }, [lista])

  const ctx: Ctx = {
    equipe,
    enviar: async (texto, pai) => {
      const r = await comentar(curso, aula, texto, pai)
      setLista(l => [...(l || []), r.comentario])
    },
    remover: async id => {
      await removerComentario(curso, aula, id)
      setLista(l => (l || []).map(c => (c.id === id ? { ...c, removido: true, texto: '' } : c)))
    },
  }

  const qtd = (lista || []).filter(c => !c.removido).length
  return (
    <section className="comentarios">
      <h2>Comentários {lista && <span className="qtd">{qtd}</span>}</h2>
      <Caixa placeholder="Comente sobre a aula, tire uma dúvida ou conte o que achou…" aoEnviar={t => ctx.enviar(t)} />
      {erro && <p className="erro">{erro}</p>}
      {!lista && !erro && <p className="carregando">Carregando comentários…</p>}
      {lista && arvore.length === 0 && <p className="vazio">Ninguém comentou ainda. Seja o primeiro!</p>}
      <ul className="com-lista">{arvore.map(n => <Item key={n.id} no={n} nivel={0} ctx={ctx} />)}</ul>
    </section>
  )
}
