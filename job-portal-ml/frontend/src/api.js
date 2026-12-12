import axios from 'axios'

export const api = axios.create({ baseURL: '/api/v1/', timeout: 20000 })
let token
let refreshing
let csrfToken

export async function authPost(route, data) {
  if (!csrfToken) csrfToken = (await api.get('auth/csrf/')).data.csrfToken
  return (await api.post(`auth/${route}/`, data, { headers: { 'X-CSRFToken': csrfToken } })).data
}

export function setToken(value) {
  token = value
}

export function restoreSession() {
  refreshing ||= authPost('token/refresh').then(session => {
    setToken(session.access)
    return session.user
  }).finally(() => { refreshing = null })
  return refreshing
}

api.interceptors.request.use(config => {
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})
api.interceptors.response.use(response => response, async error => {
  const config = error.config
  if (error.response?.status === 401 && token && config && !config.retried && !config.url.startsWith('auth/')) {
    config.retried = true
    try {
      await restoreSession()
      return api(config)
    } catch {
      setToken(null)
      window.dispatchEvent(new Event('session-expired'))
    }
  }
  throw error
})

export function errorMessage(error) {
  const payload = error?.response?.data
  if (!payload || typeof payload === 'string') return 'Something went wrong. Please try again.'
  return Object.values(payload).flat(4).map(value => typeof value === 'string' ? value : JSON.stringify(value)).join(' ')
}
