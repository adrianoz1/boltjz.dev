import { useEffect, useRef, useState } from 'react'
import { NavLink } from 'react-router-dom'
import type { Perfil } from '../api'
import { FaceMoeda } from './Moeda'

/** Saldo no topo: a moedinha pula a cada moeda que chega e o número sobe contando. */
export default function SaldoTopo({ perfil }: { perfil: Perfil | null }) {
  const alvo = perfil?.raios ?? 0
  const [mostrado, setMostrado] = useState(alvo)
  const [pulo, setPulo] = useState(0)
  const anim = useRef<number>()

  const contar = (de: number, ate: number) => {
    cancelAnimationFrame(anim.current!)
    const ini = performance.now(), dur = 700
    const passo = (t: number) => {
      const k = Math.min(1, (t - ini) / dur)
      setMostrado(Math.round(de + (ate - de) * (1 - Math.pow(1 - k, 3))))
      if (k < 1) anim.current = requestAnimationFrame(passo)
    }
    anim.current = requestAnimationFrame(passo)
  }

  const pronto = useRef(perfil != null)
  useEffect(() => {
    if (!pronto.current && perfil) { pronto.current = true; setMostrado(alvo); return } // primeira carga: sem contar
    if (alvo === mostrado) return
    if (alvo < mostrado || !(window as any).__boltCelebrando) { contar(mostrado, alvo); return }
    // espera as moedas chegarem voando antes de contar
    const chegou = () => contar(mostrado, alvo)
    window.addEventListener('moedas-chegaram', chegou, { once: true })
    const seguranca = setTimeout(chegou, 4000)
    return () => { window.removeEventListener('moedas-chegaram', chegou); clearTimeout(seguranca) }
  }, [alvo])

  useEffect(() => {
    const pular = () => setPulo(n => n + 1)
    window.addEventListener('moeda-chegou', pular)
    window.addEventListener('moedas-chegaram', pular)
    return () => { window.removeEventListener('moeda-chegou', pular); window.removeEventListener('moedas-chegaram', pular) }
  }, [])

  return (
    <NavLink to="/raios" className="saldo" id="saldo-topo" aria-label={`${alvo} raios`}>
      <span className="raios-valor">
        <span key={pulo} className={pulo ? 'saldo-moeda pula' : 'saldo-moeda'}><FaceMoeda tamanho={20} /></span>
        <span key={`n${pulo}`} className={pulo ? 'saldo-num brilha' : 'saldo-num'}>{mostrado.toLocaleString('pt-BR')}</span>
      </span>
    </NavLink>
  )
}
