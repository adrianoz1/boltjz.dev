// Sons da economia, sintetizados no navegador (sem arquivo de áudio).
let ctx: AudioContext | null = null

export function somLigado() {
  try { return localStorage.getItem('boltjz.som') !== 'off' } catch { return true }
}
export function ligarSom(ligado: boolean) {
  try { localStorage.setItem('boltjz.som', ligado ? 'on' : 'off') } catch { /* sem storage */ }
}

function audio() {
  if (!somLigado()) return null
  const AC = window.AudioContext || (window as any).webkitAudioContext
  if (!AC) return null
  if (!ctx) ctx = new AC()
  if (ctx.state === 'suspended') ctx.resume()
  return ctx
}

function nota(c: AudioContext, freq: number, ini: number, dur: number, tipo: OscillatorType, vol: number) {
  const o = c.createOscillator()
  const g = c.createGain()
  o.type = tipo
  o.frequency.setValueAtTime(freq, ini)
  g.gain.setValueAtTime(0.0001, ini)
  g.gain.exponentialRampToValueAtTime(vol, ini + 0.008)
  g.gain.exponentialRampToValueAtTime(0.0001, ini + dur)
  o.connect(g).connect(c.destination)
  o.start(ini)
  o.stop(ini + dur + 0.02)
}

/** "Plin-plin" de moeda: duas notas rápidas subindo. */
export function somMoeda() {
  const c = audio(); if (!c) return
  const t = c.currentTime
  nota(c, 988, t, 0.09, 'square', 0.07)
  nota(c, 1319, t + 0.075, 0.42, 'square', 0.07)
}

/** Tique curtinho de cada moeda chegando no saldo. */
export function somTique(i = 0) {
  const c = audio(); if (!c) return
  nota(c, 1760 + (i % 4) * 110, c.currentTime, 0.06, 'triangle', 0.05)
}

/** Ganhou só XP: um "blip" mais suave. */
export function somXp() {
  const c = audio(); if (!c) return
  const t = c.currentTime
  nota(c, 660, t, 0.08, 'sine', 0.06)
  nota(c, 990, t + 0.06, 0.16, 'sine', 0.05)
}

/** Subiu de nível: arpejo de fanfarra. */
export function somNivel() {
  const c = audio(); if (!c) return
  const t = c.currentTime
  ;[523, 659, 784, 1047].forEach((f, i) => nota(c, f, t + i * 0.09, i === 3 ? 0.6 : 0.14, 'square', 0.06))
}
