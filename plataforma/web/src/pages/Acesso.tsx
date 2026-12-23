import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { confirmarConta, criarConta, definirNovaSenha, entrar, ErroAuth, esqueciSenha, reenviarCodigo, redefinirSenha } from '../auth'

function Cartao({ titulo, sub, children }: { titulo: ReactNode; sub?: ReactNode; children: ReactNode }) {
  return (
    <section className="acesso wrap">
      <div className="cartao">
        <h1>{titulo}</h1>
        {sub && <p className="sub">{sub}</p>}
        {children}
      </div>
    </section>
  )
}

function useEnvio() {
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState('')
  async function executar(fn: () => Promise<void>) {
    setEnviando(true); setErro('')
    try { await fn() } catch (e) { setErro(e instanceof Error ? e.message : 'Algo deu errado.') } finally { setEnviando(false) }
  }
  return { enviando, erro, setErro, executar }
}

const Erro = ({ texto }: { texto: string }) => (texto ? <p className="erro" role="alert">{texto}</p> : null)

export function Entrar() {
  const nav = useNavigate()
  const local = useLocation() as { state?: { voltar?: string; email?: string; aviso?: string } }
  const [email, setEmail] = useState(local.state?.email || '')
  const [senha, setSenha] = useState('')
  const [desafio, setDesafio] = useState<string | null>(null)
  const [nova, setNova] = useState('')
  const { enviando, erro, executar } = useEnvio()
  const destino = local.state?.voltar || '/painel'

  const enviar = (e: FormEvent) => {
    e.preventDefault()
    executar(async () => {
      try {
        const r = await entrar(email.trim().toLowerCase(), senha)
        if ('novaSenha' in r) setDesafio(r.sessao)
        else nav(destino, { replace: true })
      } catch (err) {
        if (err instanceof ErroAuth && err.codigo === 'UserNotConfirmedException') {
          await reenviarCodigo(email.trim().toLowerCase()).catch(() => {})
          nav('/confirmar', { state: { email: email.trim().toLowerCase() } })
          return
        }
        throw err
      }
    })
  }

  const enviarNova = (e: FormEvent) => {
    e.preventDefault()
    executar(async () => {
      await definirNovaSenha(email.trim().toLowerCase(), desafio!, nova)
      nav(destino, { replace: true })
    })
  }

  if (desafio)
    return (
      <Cartao titulo={<>Escolha sua <em>senha</em></>} sub="É seu primeiro acesso. Crie uma senha nova para substituir a temporária que chegou por email.">
        <form onSubmit={enviarNova}>
          <label htmlFor="nova">Nova senha</label>
          <input id="nova" type="password" autoComplete="new-password" value={nova} onChange={e => setNova(e.target.value)} minLength={8} required />
          <p className="dica">Mínimo de 8 caracteres, com letras minúsculas e números.</p>
          <Erro texto={erro} />
          <button className="btn" disabled={enviando}>{enviando ? 'Salvando…' : 'Salvar e entrar'}</button>
        </form>
      </Cartao>
    )

  return (
    <Cartao titulo={<>Entrar</>} sub={local.state?.aviso}>
      <form onSubmit={enviar}>
        <label htmlFor="email">Email</label>
        <input id="email" type="email" autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} required />
        <label htmlFor="senha">Senha</label>
        <input id="senha" type="password" autoComplete="current-password" value={senha} onChange={e => setSenha(e.target.value)} required />
        <Erro texto={erro} />
        <button className="btn" disabled={enviando}>{enviando ? 'Entrando…' : 'Entrar'}</button>
      </form>
      <p className="links"><Link to="/esqueci-senha" state={{ email }}>Esqueci minha senha</Link> · <Link to="/criar-conta">Criar conta</Link></p>
      <p className="dica">Comprou um produto? Use o email da compra e a senha temporária que chegou no seu email.</p>
    </Cartao>
  )
}

export function CriarConta() {
  const nav = useNavigate()
  const [nome, setNome] = useState('')
  const [email, setEmail] = useState('')
  const [senha, setSenha] = useState('')
  const { enviando, erro, executar } = useEnvio()

  const enviar = (e: FormEvent) => {
    e.preventDefault()
    executar(async () => {
      const em = email.trim().toLowerCase()
      await criarConta(nome.trim().slice(0, 60), em, senha)
      nav('/confirmar', { state: { email: em } })
    })
  }

  return (
    <Cartao titulo={<>Criar <em>conta grátis</em></>} sub="Com a conta você acessa os conteúdos gratuitos e os produtos que comprar.">
      <form onSubmit={enviar}>
        <label htmlFor="nome">Nome</label>
        <input id="nome" autoComplete="name" value={nome} onChange={e => setNome(e.target.value)} maxLength={60} required />
        <label htmlFor="email">Email</label>
        <input id="email" type="email" autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} required />
        <label htmlFor="senha">Senha</label>
        <input id="senha" type="password" autoComplete="new-password" value={senha} onChange={e => setSenha(e.target.value)} minLength={8} required />
        <p className="dica">Mínimo de 8 caracteres, com letras minúsculas e números.</p>
        <Erro texto={erro} />
        <button className="btn" disabled={enviando}>{enviando ? 'Criando…' : 'Criar conta'}</button>
      </form>
      <p className="links">Já tem conta? <Link to="/entrar">Entrar</Link></p>
    </Cartao>
  )
}

export function Confirmar() {
  const nav = useNavigate()
  const local = useLocation() as { state?: { email?: string } }
  const [email, setEmail] = useState(local.state?.email || '')
  const [codigo, setCodigo] = useState('')
  const [aviso, setAviso] = useState('')
  const { enviando, erro, executar } = useEnvio()

  const enviar = (e: FormEvent) => {
    e.preventDefault()
    executar(async () => {
      await confirmarConta(email.trim().toLowerCase(), codigo.trim())
      nav('/entrar', { state: { email: email.trim().toLowerCase(), aviso: 'Conta confirmada! Agora é só entrar.' } })
    })
  }

  return (
    <Cartao titulo={<>Confirme seu <em>email</em></>} sub="Enviamos um código de 6 dígitos para o seu email. Se não achar, confira o spam e a aba Promoções.">
      <form onSubmit={enviar}>
        <label htmlFor="email">Email</label>
        <input id="email" type="email" value={email} onChange={e => setEmail(e.target.value)} required />
        <label htmlFor="codigo">Código</label>
        <input id="codigo" inputMode="numeric" autoComplete="one-time-code" value={codigo} onChange={e => setCodigo(e.target.value)} required />
        <Erro texto={erro} />
        {aviso && <p className="ok-msg">{aviso}</p>}
        <button className="btn" disabled={enviando}>{enviando ? 'Confirmando…' : 'Confirmar'}</button>
      </form>
      <p className="links">
        <button className="link" type="button" onClick={() => executar(async () => { await reenviarCodigo(email.trim().toLowerCase()); setAviso('Código reenviado.') })}>Reenviar código</button>
      </p>
    </Cartao>
  )
}

export function EsqueciSenha() {
  const nav = useNavigate()
  const local = useLocation() as { state?: { email?: string } }
  const [email, setEmail] = useState(local.state?.email || '')
  const [etapa, setEtapa] = useState<'pedir' | 'redefinir'>('pedir')
  const [codigo, setCodigo] = useState('')
  const [senha, setSenha] = useState('')
  const { enviando, erro, executar } = useEnvio()

  const pedir = (e: FormEvent) => {
    e.preventDefault()
    executar(async () => { await esqueciSenha(email.trim().toLowerCase()); setEtapa('redefinir') })
  }
  const redefinir = (e: FormEvent) => {
    e.preventDefault()
    executar(async () => {
      await redefinirSenha(email.trim().toLowerCase(), codigo.trim(), senha)
      nav('/entrar', { state: { email: email.trim().toLowerCase(), aviso: 'Senha alterada! Entre com a senha nova.' } })
    })
  }

  if (etapa === 'redefinir')
    return (
      <Cartao titulo={<>Nova <em>senha</em></>} sub="Se existir uma conta com esse email, enviamos um código para ele.">
        <form onSubmit={redefinir}>
          <label htmlFor="codigo">Código</label>
          <input id="codigo" inputMode="numeric" autoComplete="one-time-code" value={codigo} onChange={e => setCodigo(e.target.value)} required />
          <label htmlFor="senha">Nova senha</label>
          <input id="senha" type="password" autoComplete="new-password" value={senha} onChange={e => setSenha(e.target.value)} minLength={8} required />
          <p className="dica">Mínimo de 8 caracteres, com letras minúsculas e números.</p>
          <Erro texto={erro} />
          <button className="btn" disabled={enviando}>{enviando ? 'Salvando…' : 'Salvar nova senha'}</button>
        </form>
      </Cartao>
    )

  return (
    <Cartao titulo={<>Esqueci minha <em>senha</em></>} sub="Informe seu email para receber um código.">
      <form onSubmit={pedir}>
        <label htmlFor="email">Email</label>
        <input id="email" type="email" autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} required />
        <Erro texto={erro} />
        <button className="btn" disabled={enviando}>{enviando ? 'Enviando…' : 'Enviar código'}</button>
      </form>
      <p className="links"><Link to="/entrar">Voltar para entrar</Link></p>
    </Cartao>
  )
}
