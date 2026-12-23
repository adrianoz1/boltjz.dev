import { idTokenValido, sair } from './auth'

const API = import.meta.env.VITE_API_URL || ''

export type Produto = { produto: string; nome: string; liberadoEm?: string; expiraEm?: string | null }
export type Oferta = { produto: string; titulo: string; descricao: string; url: string; fecha: string; espera: string; expirou?: boolean }
export type Gratuito = { id: string; titulo: string; descricao: string; capa?: string; status?: string; url?: string; rota?: string }
export type Nivel = { nome: string; minimo: number; proximo: { nome: string; xp: number } | null }
export type Perfil = {
  email: string; nome: string; xp: number; raios: number; nivel: Nivel; sequencia: number
  codigo?: string; cosmeticos: string[]; criadoEm?: string; indicados?: number
}
export type Regras = Record<string, any>
export type Me = { perfil: Perfil; produtos: Produto[]; oferta?: Oferta | null; gratuitos: Gratuito[]; regras: Regras }
export type Ganho = { raios: number; xp: number; motivo: string }
export type Recurso = { id: string; titulo: string; descricao: string; url: string; rotulo: string }
export type Mentoria = { titulo: string; boasVindas: string; recursos: Recurso[]; expiraEm?: string | null }

export class ErroApi extends Error {
  constructor(public status: number, mensagem: string) { super(mensagem) }
}

async function chamar<T>(metodo: string, caminho: string, corpo?: object): Promise<T> {
  const token = await idTokenValido()
  if (!token) throw new ErroApi(401, 'Faça login de novo.')
  const r = await fetch(API + caminho, {
    method: metodo,
    headers: { Authorization: token, ...(corpo ? { 'Content-Type': 'application/json' } : {}) },
    body: corpo ? JSON.stringify(corpo) : undefined,
  })
  const dados = await r.json().catch(() => ({}))
  if (r.status === 401) sair(false)
  if (!r.ok) throw new ErroApi(r.status, dados.erro || 'Não foi possível carregar agora.')
  return dados as T
}

// guarda o código de indicação (?ref=) até a primeira visita logada
export function guardarIndicacao() {
  const ref = new URLSearchParams(location.search).get('ref')
  if (ref && /^[a-z0-9]{6,10}$/i.test(ref)) try { localStorage.setItem('boltjz.ref', ref.toLowerCase()) } catch { /* sem storage */ }
}
export async function buscarMe() {
  let ref = ''
  try { ref = localStorage.getItem('boltjz.ref') || '' } catch { /* sem storage */ }
  const me = await chamar<Me>('GET', '/me' + (ref ? `?ref=${encodeURIComponent(ref)}` : ''))
  try { localStorage.removeItem('boltjz.ref') } catch { /* sem storage */ }
  publicarPerfil(me.perfil)
  return me
}

// saldo compartilhado entre topo, páginas e avisos de ganho
let perfilAtual: Perfil | null = null
export function perfilEmCache() { return perfilAtual }
export function publicarPerfil(p?: Perfil) {
  if (!p) return
  perfilAtual = p
  window.dispatchEvent(new CustomEvent('perfil', { detail: p }))
}
export function avisarGanhos(g?: Ganho[]) {
  if (g && g.length) window.dispatchEvent(new CustomEvent('ganhos', { detail: g }))
}
export const salvarNome = (nome: string) => chamar<{ ok: boolean; nome: string }>('PATCH', '/me', { nome })
export const buscarMentoria = () => chamar<Mentoria>('GET', '/mentoria')

export type Aula = { id: string; numero: string; titulo: string; youtube: string; duracao?: string; segundos?: number }
export type Curso = { id: string; titulo: string; descricao: string; aulas: Aula[]; concluidas: string[]; recompensas: { aula: { raios: number; xp: number }; curso: { raios: number; xp: number } } }
export type Comentario = {
  id: string; pai?: string | null; criadoEm: string; texto: string; removido: boolean; meu: boolean
  autor: { nome: string; equipe: boolean; nivel?: string; cosmeticos?: string[] }
  raios: number; deiRaio: boolean; ajudou: boolean; fixadoAte?: string | null
}

export const buscarCurso = (curso: string) => chamar<Curso>('GET', `/cursos/${encodeURIComponent(curso)}`)
export const buscarComentarios = (curso: string, aula: string) =>
  chamar<{ comentarios: Comentario[]; equipe: boolean; regras: { darRaio: number; fixar: number } }>('GET', `/aulas/${encodeURIComponent(curso)}/${encodeURIComponent(aula)}/comentarios`)
export const comentar = (curso: string, aula: string, texto: string, pai?: string) =>
  chamar<{ comentario: Comentario; ganhos: Ganho[] }>('POST', `/aulas/${encodeURIComponent(curso)}/${encodeURIComponent(aula)}/comentarios`, { texto, pai })
export const removerComentario = (curso: string, aula: string, id: string) =>
  chamar<{ ok: boolean }>('DELETE', `/aulas/${encodeURIComponent(curso)}/${encodeURIComponent(aula)}/comentarios/${encodeURIComponent(id)}`)

const aulaUrl = (c: string, a: string) => `/aulas/${encodeURIComponent(c)}/${encodeURIComponent(a)}`
const comUrl = (c: string, a: string, id: string) => `${aulaUrl(c, a)}/comentarios/${encodeURIComponent(id)}`
export const iniciarAula = (c: string, a: string) => chamar<{ ok: boolean }>('POST', `${aulaUrl(c, a)}/iniciar`)
export const concluirAula = (c: string, a: string) =>
  chamar<{ ok: boolean; jaConcluida?: boolean; ganhos: Ganho[]; perfil?: Perfil }>('POST', `${aulaUrl(c, a)}/concluir`)
export const darRaio = (c: string, a: string, id: string) => chamar<{ raios: number; perfil: Perfil }>('POST', `${comUrl(c, a, id)}/raio`)
export const marcarAjudou = (c: string, a: string, id: string) => chamar<{ ok: boolean }>('POST', `${comUrl(c, a, id)}/ajudou`)
export const fixarComentario = (c: string, a: string, id: string) => chamar<{ fixadoAte: string; perfil: Perfil }>('POST', `${comUrl(c, a, id)}/fixar`)

export type ItemLoja = { id: string; tipo: 'visual' | 'cupom'; titulo: string; descricao: string; preco: number; comprado?: boolean; codigo?: string; disponivel?: number }
export const buscarLoja = () => chamar<{ itens: ItemLoja[]; raios: number }>('GET', '/loja')
export const resgatar = (item: string) => chamar<{ ok: boolean; codigo?: string; perfil: Perfil }>('POST', `/loja/${encodeURIComponent(item)}/resgatar`)
export type Lancamento = { tipo: string; raios: number; xp: number; descricao: string; criadoEm: string }
export const buscarExtrato = () => chamar<{ lancamentos: Lancamento[] }>('GET', '/me/extrato')
export type PosRanking = { nome: string; xp: number; nivel: string; cosmeticos: string[]; eu: boolean }
export const buscarRanking = () => chamar<{ ranking: PosRanking[] }>('GET', '/ranking')
export const buscarEconomia = () => chamar<{ emitidos: number; queimados: number; circulando: number }>('GET', '/economia')
