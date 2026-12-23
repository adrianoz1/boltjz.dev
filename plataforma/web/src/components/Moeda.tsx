import { useId } from 'react'

/** Face da moeda Raio (versão A: raio escuro sobre ouro). */
export function FaceMoeda({ tamanho = 20, titulo }: { tamanho?: number; titulo?: string }) {
  const id = useId().replace(/:/g, '')
  return (
    <svg width={tamanho} height={tamanho} viewBox="0 0 100 100" role={titulo ? 'img' : undefined}
      aria-label={titulo} aria-hidden={titulo ? undefined : true} className="face-moeda">
      <defs>
        <radialGradient id={`o${id}`} cx="36%" cy="30%" r="75%">
          <stop offset="0" stopColor="#fff6c4" />
          <stop offset=".35" stopColor="#ffd84f" />
          <stop offset=".75" stopColor="#e3a919" />
          <stop offset="1" stopColor="#a87f0a" />
        </radialGradient>
        <linearGradient id={`a${id}`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#fff0a0" />
          <stop offset=".5" stopColor="#d9a514" />
          <stop offset="1" stopColor="#7d5c06" />
        </linearGradient>
        <linearGradient id={`r${id}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#2a1a4d" />
          <stop offset="1" stopColor="#0a011a" />
        </linearGradient>
      </defs>
      <circle cx="50" cy="50" r="49" fill={`url(#a${id})`} />
      <circle cx="50" cy="50" r="43" fill={`url(#o${id})`} />
      <circle cx="50" cy="50" r="37.5" fill="none" stroke="#a87f0a" strokeOpacity=".55" strokeWidth="1.6" />
      <circle cx="50" cy="50" r="40.5" fill="none" stroke="#fff6c4" strokeOpacity=".5" strokeWidth=".8" strokeDasharray="1.4 2.2" />
      <path d="M57.5 19 L33 53 H48 L42.5 81 L67 45 H52 Z" fill="#7a5a05" opacity=".45" transform="translate(1.6 2)" />
      <path d="M57.5 19 L33 53 H48 L42.5 81 L67 45 H52 Z" fill={`url(#r${id})`} stroke="#fff3b0" strokeOpacity=".35" strokeWidth=".8" strokeLinejoin="round" />
      <ellipse cx="36" cy="27" rx="17" ry="8" fill="#fff" opacity=".28" transform="rotate(-28 36 27)" />
    </svg>
  )
}

/** Moeda 3D de verdade: duas faces e uma borda grossa feita de camadas, girando no eixo. */
export default function Moeda({ tamanho = 120, girando = true }: { tamanho?: number; girando?: boolean }) {
  const espessura = Math.max(6, Math.round(tamanho / 11))
  const camadas = Array.from({ length: espessura }, (_, i) => i - espessura / 2)
  return (
    <div className="moeda3d" style={{ width: tamanho, height: tamanho }} role="img" aria-label="Moeda Raio">
      <div className={girando ? 'moeda3d-corpo girando' : 'moeda3d-corpo'}>
        {camadas.map(z => (
          <div key={z} className="moeda3d-borda" style={{ transform: `translateZ(${z}px)` }} />
        ))}
        <div className="moeda3d-face" style={{ transform: `translateZ(${espessura / 2}px)` }}><FaceMoeda tamanho={tamanho} /></div>
        <div className="moeda3d-face" style={{ transform: `rotateY(180deg) translateZ(${espessura / 2}px)` }}><FaceMoeda tamanho={tamanho} /></div>
      </div>
      <div className="moeda3d-sombra" />
    </div>
  )
}

/** Valor com a moedinha: 20 ⚡ */
export function Raios({ valor, tamanho = 18 }: { valor: number; tamanho?: number }) {
  return <span className="raios-valor"><FaceMoeda tamanho={tamanho} />{valor.toLocaleString('pt-BR')}</span>
}

let contadorSvg = 0
/** Mesma face em texto, com ids únicos (para moedas criadas fora do React, como as que voam). */
export function faceMoedaHtml(tamanho = 28) {
  const id = `mv${++contadorSvg}`
  return `<svg width="${tamanho}" height="${tamanho}" viewBox="0 0 100 100" aria-hidden="true"><defs>
<radialGradient id="o${id}" cx="36%" cy="30%" r="75%"><stop offset="0" stop-color="#fff6c4"/><stop offset=".35" stop-color="#ffd84f"/><stop offset=".75" stop-color="#e3a919"/><stop offset="1" stop-color="#a87f0a"/></radialGradient>
<linearGradient id="a${id}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff0a0"/><stop offset=".5" stop-color="#d9a514"/><stop offset="1" stop-color="#7d5c06"/></linearGradient></defs>
<circle cx="50" cy="50" r="49" fill="url(#a${id})"/><circle cx="50" cy="50" r="43" fill="url(#o${id})"/>
<path d="M57.5 19 L33 53 H48 L42.5 81 L67 45 H52 Z" fill="#1a0f33"/>
<ellipse cx="36" cy="27" rx="17" ry="8" fill="#fff" opacity=".28" transform="rotate(-28 36 27)"/></svg>`
}
