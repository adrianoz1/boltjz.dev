// Login com o Amazon Cognito chamando a API dele direto (sem bibliotecas pesadas).
const REGION = import.meta.env.VITE_REGION || 'us-east-1'
const CLIENT_ID = import.meta.env.VITE_USER_POOL_CLIENT_ID || ''
const ENDPOINT = `https://cognito-idp.${REGION}.amazonaws.com/`
const CHAVE = 'boltjz.sessao'

export type Sessao = { idToken: string; accessToken: string; refreshToken: string; expiraEm: number; email: string }

const MENSAGENS: Record<string, string> = {
  UsernameExistsException: 'Já existe uma conta com esse email. Tente entrar ou recuperar a senha.',
  CodeMismatchException: 'Código incorreto. Confira o email e tente de novo.',
  ExpiredCodeException: 'Esse código expirou. Peça um novo.',
  NotAuthorizedException: 'Email ou senha incorretos.',
  UserNotFoundException: 'Email ou senha incorretos.',
  InvalidPasswordException: 'A senha precisa ter pelo menos 8 caracteres, com letras minúsculas e números.',
  InvalidParameterException: 'Confira os dados informados.',
  LimitExceededException: 'Muitas tentativas. Espere alguns minutos e tente de novo.',
  TooManyRequestsException: 'Muitas tentativas. Espere alguns minutos e tente de novo.',
  TooManyFailedAttemptsException: 'Muitas tentativas. Espere alguns minutos e tente de novo.',
}

export class ErroAuth extends Error {
  constructor(public codigo: string, mensagem: string) { super(mensagem) }
}

async function cognito<T = any>(acao: string, corpo: object): Promise<T> {
  const r = await fetch(ENDPOINT, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-amz-json-1.1', 'X-Amz-Target': `AWSCognitoIdentityProviderService.${acao}` },
    body: JSON.stringify(corpo),
  })
  const dados = await r.json().catch(() => ({}))
  if (!r.ok) {
    const codigo = String(dados.__type || '').split('#').pop() || 'Erro'
    let msg = MENSAGENS[codigo] || 'Algo deu errado. Tente de novo em instantes.'
    if (codigo === 'NotAuthorizedException' && /expired|expirou/i.test(dados.message || ''))
      msg = 'Sua senha temporária expirou. Use "Esqueci minha senha" para criar uma nova.'
    throw new ErroAuth(codigo, msg)
  }
  return dados as T
}

function decodificar(jwt: string): any {
  const base = jwt.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')
  return JSON.parse(decodeURIComponent(escape(atob(base))))
}

function salvar(r: { IdToken: string; AccessToken: string; RefreshToken?: string; ExpiresIn: number }, refresh?: string): Sessao {
  const s: Sessao = {
    idToken: r.IdToken,
    accessToken: r.AccessToken,
    refreshToken: r.RefreshToken || refresh || '',
    expiraEm: Date.now() + (r.ExpiresIn - 60) * 1000,
    email: decodificar(r.IdToken).email,
  }
  try { localStorage.setItem(CHAVE, JSON.stringify(s)) } catch { /* modo privado */ }
  window.dispatchEvent(new Event('sessao'))
  return s
}

export function sessaoAtual(): Sessao | null {
  try { return JSON.parse(localStorage.getItem(CHAVE) || 'null') } catch { return null }
}

export async function idTokenValido(): Promise<string | null> {
  const s = sessaoAtual()
  if (!s) return null
  if (Date.now() < s.expiraEm) return s.idToken
  try {
    const r = await cognito('InitiateAuth', { AuthFlow: 'REFRESH_TOKEN_AUTH', ClientId: CLIENT_ID, AuthParameters: { REFRESH_TOKEN: s.refreshToken } })
    return salvar(r.AuthenticationResult, s.refreshToken).idToken
  } catch {
    sair(false)
    return null
  }
}

export type ResultadoEntrar = { ok: true } | { novaSenha: true; sessao: string }

export async function entrar(email: string, senha: string): Promise<ResultadoEntrar> {
  const r = await cognito('InitiateAuth', { AuthFlow: 'USER_PASSWORD_AUTH', ClientId: CLIENT_ID, AuthParameters: { USERNAME: email, PASSWORD: senha } })
  if (r.ChallengeName === 'NEW_PASSWORD_REQUIRED') return { novaSenha: true, sessao: r.Session }
  salvar(r.AuthenticationResult)
  return { ok: true }
}

export async function definirNovaSenha(email: string, sessao: string, senha: string) {
  const r = await cognito('RespondToAuthChallenge', {
    ChallengeName: 'NEW_PASSWORD_REQUIRED', ClientId: CLIENT_ID, Session: sessao,
    ChallengeResponses: { USERNAME: email, NEW_PASSWORD: senha },
  })
  salvar(r.AuthenticationResult)
}

export const criarConta = (nome: string, email: string, senha: string) =>
  cognito('SignUp', { ClientId: CLIENT_ID, Username: email, Password: senha, UserAttributes: [{ Name: 'name', Value: nome }, { Name: 'email', Value: email }] })

export const confirmarConta = (email: string, codigo: string) =>
  cognito('ConfirmSignUp', { ClientId: CLIENT_ID, Username: email, ConfirmationCode: codigo })

export const reenviarCodigo = (email: string) => cognito('ResendConfirmationCode', { ClientId: CLIENT_ID, Username: email })

export const esqueciSenha = (email: string) => cognito('ForgotPassword', { ClientId: CLIENT_ID, Username: email })

export const redefinirSenha = (email: string, codigo: string, senha: string) =>
  cognito('ConfirmForgotPassword', { ClientId: CLIENT_ID, Username: email, ConfirmationCode: codigo, Password: senha })

export function sair(revogar = true) {
  const s = sessaoAtual()
  if (revogar && s?.refreshToken) cognito('RevokeToken', { ClientId: CLIENT_ID, Token: s.refreshToken }).catch(() => {})
  try { localStorage.removeItem(CHAVE) } catch { /* */ }
  window.dispatchEvent(new Event('sessao'))
}
