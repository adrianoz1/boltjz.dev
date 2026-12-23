import { useEffect, useState } from 'react'

/** Contagem regressiva no formato da página de venda: 09d 01h 43min 59s. */
export default function Contador({ ate, rotulo, aoAcabar }: { ate: string; rotulo: string; aoAcabar?: () => void }) {
  const fim = new Date(ate).getTime()
  const [agora, setAgora] = useState(Date.now())

  useEffect(() => {
    const id = setInterval(() => setAgora(Date.now()), 1000)
    return () => clearInterval(id)
  }, [])

  const ms = fim - agora
  useEffect(() => { if (ms <= 0 && aoAcabar) aoAcabar() }, [ms <= 0])
  if (ms <= 0) return null

  const t = Math.floor(ms / 1000)
  const dois = (n: number) => String(n).padStart(2, '0')
  return (
    <div className="contador" aria-live="off">
      <span>{rotulo}</span>
      <b>{dois(Math.floor(t / 86400))}</b>d <b>{dois(Math.floor(t / 3600) % 24)}</b>h{' '}
      <b>{dois(Math.floor(t / 60) % 60)}</b>min <b>{dois(t % 60)}</b>s
    </div>
  )
}
