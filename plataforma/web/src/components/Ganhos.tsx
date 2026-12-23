import { useEffect, useState } from 'react'
import type { Ganho } from '../api'
import { FaceMoeda } from './Moeda'

type Aviso = Ganho & { id: number }

/** Avisos flutuantes de "+10 ⚡ +50 XP" quando a pessoa ganha algo. */
export default function Ganhos() {
  const [avisos, setAvisos] = useState<Aviso[]>([])
  useEffect(() => {
    let n = 0
    const ouvir = (e: Event) => {
      const novos = ((e as CustomEvent).detail as Ganho[]).map(g => ({ ...g, id: Date.now() + n++ }))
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
