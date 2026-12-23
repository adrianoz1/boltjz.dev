import { useEffect, useState } from 'react'
import type { Ganho } from '../api'
import { FaceMoeda } from './Moeda'
import { reduzMovimento } from './Celebracao'

type Aviso = Ganho & { id: number }

/** Avisos flutuantes de "+10 ⚡ +50 XP" quando a pessoa ganha algo. */
export default function Ganhos() {
  const [avisos, setAvisos] = useState<Aviso[]>([])
  useEffect(() => {
    let n = 0
    const ouvir = (e: Event) => {
      const lista = (e as CustomEvent).detail as Ganho[]
      // com raios, quem mostra é a celebração no meio da tela (a não ser com movimento reduzido)
      if (!reduzMovimento() && lista.some(g => g.raios > 0)) return
      const novos = lista.map(g => ({ ...g, id: Date.now() + n++ }))
      setAvisos(a => [...a, ...novos])
      novos.forEach(x => setTimeout(() => setAvisos(a => a.filter(y => y.id !== x.id)), 4200))
    }
    window.addEventListener('ganhos', ouvir)
    return () => window.removeEventListener('ganhos', ouvir)
  }, [])
  return (
    <div className="ganhos" aria-live="polite">
      {avisos.map(a => (
        <div key={a.id} className="ganho">
          {a.raios > 0 && <span className="ganho-raios"><FaceMoeda tamanho={22} />+{a.raios}</span>}
          {a.xp > 0 && <span className="ganho-xp">+{a.xp} XP</span>}
          <span className="ganho-motivo">{a.motivo}</span>
        </div>
      ))}
    </div>
  )
}
