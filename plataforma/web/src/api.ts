import { idTokenValido, sair } from './auth'

const API = import.meta.env.VITE_API_URL || ''

export type Produto = { produto: string; nome: string; liberadoEm?: string; expiraEm?: string | null }
export type Oferta = { produto: string; titulo: string; descricao: string; url: string; fecha: string; espera: string; expirou?: boolean }
export type Gratuito = { id: string; titulo: string; descricao: string; capa?: string; status?: string; url?: string; rota?: string }
export type Me = { perfil: { email: string; nome: string; pontos: number; criadoEm?: string }; produtos: Produto[]; oferta?: Oferta | null; gratuitos: Gratuito[] }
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

export const buscarMe = () => chamar<Me>('GET', '/me')
export const salvarNome = (nome: string) => chamar<{ ok: boolean; nome: string }>('PATCH', '/me', { nome })
export const buscarMentoria = () => chamar<Mentoria>('GET', '/mentoria')

export type Aula = { id: string; numero: string; titulo: string; youtube: string; duracao?: string }
export type Curso = { id: string; titulo: string; descricao: string; aulas: Aula[] }
export type Comentario = {
  id: string; pai?: string | null; criadoEm: string; texto: string; removido: boolean; meu: boolean
  autor: { nome: string; equipe: boolean }
}

export const buscarCurso = (curso: string) => chamar<Curso>('GET', `/cursos/${encodeURIComponent(curso)}`)
export const buscarComentarios = (curso: string, aula: string) =>
  chamar<{ comentarios: Comentario[]; equipe: boolean }>('GET', `/aulas/${encodeURIComponent(curso)}/${encodeURIComponent(aula)}/comentarios`)
export const comentar = (curso: string, aula: string, texto: string, pai?: string) =>
  chamar<{ comentario: Comentario }>('POST', `/aulas/${encodeURIComponent(curso)}/${encodeURIComponent(aula)}/comentarios`, { texto, pai })
export const removerComentario = (curso: string, aula: string, id: string) =>
  chamar<{ ok: boolean }>('DELETE', `/aulas/${encodeURIComponent(curso)}/${encodeURIComponent(aula)}/comentarios/${encodeURIComponent(id)}`)
