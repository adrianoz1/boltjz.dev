import { useEffect, useRef, useState } from 'react'
import type { Ganho, Perfil } from '../api'
import { somMoeda, somNivel, somTique, somXp } from '../lib/som'
import Moeda, { FaceMoeda, faceMoedaHtml } from './Moeda'

export const reduzMovimento = () => matchMedia('(prefers-reduced-motion: reduce)').matches

type Festa = { id: number; raios: number; xp: number; motivos: string[]; nivel?: string }

/** Celebração no meio da tela quando a pessoa ganha raios: moeda 3D, explosão de moedinhas
 *  e as moedas voando até o saldo no topo. */
export default function Celebracao() {
  const [festa, setFesta] = useState<Festa | null>(null)
  const [fase, setFase] = useState<'entra' | 'sai'>('entra')
  const pendente = useRef<Festa | null>(null)
  const nivelAntes = useRef<string | null>(null)
  const timer = useRef<number>()

  useEffect(() => {
    const aoPerfil = (e: Event) => {
      const p = (e as CustomEvent).detail as Perfil
      const antes = nivelAntes.current
      nivelAntes.current = p.nivel.nome
      if (antes && antes !== p.nivel.nome && (pendente.current || festa)) {
        const alvo = pendente.current || festa
        if (alvo) { alvo.nivel = p.nivel.nome; setFesta(f => (f ? { ...f, nivel: p.nivel.nome } : f)) }
        somNivel()
      }
    }
    const aoGanhar = (e: Event) => {
      const g = (e as CustomEvent).detail as Ganho[]
      const raios = g.reduce((s, x) => s + (x.raios || 0), 0)
      const xp = g.reduce((s, x) => s + (x.xp || 0), 0)
      if (!raios) { if (xp) somXp(); return }
      somMoeda()
      if (reduzMovimento()) { window.dispatchEvent(new Event('moedas-chegaram')); return }
      ;(window as any).__boltCelebrando = true
      const f: Festa = { id: Date.now(), raios, xp, motivos: g.map(x => x.motivo) }
      pendente.current = f
      setFase('entra')
      setFesta(f)
      clearTimeout(timer.current)
      timer.current = window.setTimeout(() => { setFase('sai'); voar(f) }, 1500)
    }
    window.addEventListener('perfil', aoPerfil)
    window.addEventListener('ganhos', aoGanhar)
    return () => { window.removeEventListener('perfil', aoPerfil); window.removeEventListener('ganhos', aoGanhar) }
  }, [festa])

  function voar(f: Festa) {
    const alvo = document.getElementById('saldo-topo')?.getBoundingClientRect()
    const qtd = Math.min(10, Math.max(3, Math.round(f.raios / 3)))
    const cx = innerWidth / 2, cy = innerHeight / 2
    const tx = alvo ? alvo.left + 12 : innerWidth - 60, ty = alvo ? alvo.top + alvo.height / 2 : 30
    let chegaram = 0
    for (let i = 0; i < qtd; i++) {
      const el = document.createElement('div')
      el.className = 'moeda-voando'
      el.innerHTML = faceMoedaHtml(28)
      document.body.appendChild(el)
      const desvio = (Math.random() - 0.5) * 220
      const a = el.animate([
        { transform: `translate(${cx - 14}px, ${cy - 14}px) scale(1.4)`, opacity: 1 },
        { transform: `translate(${(cx + tx) / 2 + desvio}px, ${Math.min(cy, ty) - 60 - Math.random() * 80}px) scale(1.1)`, opacity: 1, offset: 0.45 },
        { transform: `translate(${tx - 14}px, ${ty - 14}px) scale(.6)`, opacity: .9 },
      ], { duration: 750 + Math.random() * 200, delay: i * 75, easing: 'cubic-bezier(.5,0,.6,1)', fill: 'forwards' })
      a.onfinish = () => {
        el.remove()
        somTique(i)
        window.dispatchEvent(new Event('moeda-chegou'))
        if (++chegaram === qtd) {
          ;(window as any).__boltCelebrando = false
          window.dispatchEvent(new Event('moedas-chegaram'))
          pendente.current = null
          setFesta(null)
        }
      }
    }
  }

  return (
    <>
      {festa && (
        <div className={`celebracao ${fase}`} aria-live="polite" key={festa.id}>
          <div className="celebracao-brilho" />
          <div className="celebracao-explosao" aria-hidden="true">
            {Array.from({ length: 16 }, (_, i) => {
              const ang = (i / 16) * Math.PI * 2, dist = 140 + (i % 3) * 50
              return <span key={i} style={{ ['--dx' as any]: `${Math.cos(ang) * dist}px`, ['--dy' as any]: `${Math.sin(ang) * dist}px`, animationDelay: `${(i % 4) * 30}ms` }}>
                <FaceMoeda tamanho={22 + (i % 3) * 6} />
              </span>
            })}
          </div>
          <div className="celebracao-centro">
            <Moeda tamanho={150} />
            <div className="celebracao-valor"><span>+{festa.raios}</span> raios</div>
            {festa.xp > 0 && <div className="celebracao-xp">+{festa.xp} XP</div>}
            <div className="celebracao-motivo">{festa.motivos.join(' · ')}</div>
            {festa.nivel && <div className="celebracao-nivel">Você subiu para <b>{festa.nivel}</b>!</div>}
          </div>
        </div>
      )}
    </>
  )
}
