import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { useForm } from 'react-hook-form'
import { ArrowRight } from 'lucide-react'
import { useState } from 'react'
import { authPost, errorMessage } from './api'
import { useSession } from './context'
import { MatchIllustration } from './ui'

const copy = {
  login: ['Welcome back', 'Sign in to continue to Workframe.', 'Sign in'],
  register: ['Create your account', 'Get started as a candidate or recruiter.', 'Create account'],
  'forgot-password': ['Reset your password', 'Enter the email address associated with your account.', 'Send reset link'],
  'reset-password': ['Set a new password', 'Choose a strong password for your account.', 'Update password'],
  'verify-email': ['Verify your email', 'Confirm this email address to activate your account.', 'Verify email'],
}

export function AuthPage({ type }) {
  const [params] = useSearchParams()
  const { register, handleSubmit, formState } = useForm()
  const { user, login } = useSession()
  const navigate = useNavigate()
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [title, subtitle, button] = copy[type]
  if (user && ['login', 'register'].includes(type)) return <Navigate to="/dashboard" replace/>
  async function submit(data) {
    setError('')
    try {
      if (type === 'login') {
        await login(data)
        const next = params.get('next')
        navigate(next?.startsWith('/jobs/') ? next : '/dashboard', { replace: true })
      } else {
        const response = await authPost(type, { ...data, token: params.get('token') })
        setResult(response.message)
      }
    } catch (failure) {
      setError(errorMessage(failure))
    }
  }
  return <main className="shell page auth-layout"><section className="panel auth-card">
    <h1>{title}</h1><p>{subtitle}</p>
    {result ? <div role="status" className="auth-success"><p>{result}</p><Link to="/login" className="button primary">Go to sign in</Link></div> :
      <form className="form" onSubmit={handleSubmit(submit)}>
        {type === 'register' && <><div className="form-row"><label>First name<input required autoComplete="given-name" {...register('first_name')}/></label><label>Last name<input autoComplete="family-name" {...register('last_name')}/></label></div>
          <label>Account type<select defaultValue={params.get('role') === 'recruiter' ? 'recruiter' : 'candidate'} {...register('role')}><option value="candidate">Job seeker</option><option value="recruiter">Recruiter</option></select></label></>}
        {['login', 'register', 'forgot-password'].includes(type) && <label>Email address<input type="email" required autoComplete="email" {...register('email')}/></label>}
        {['login', 'register', 'reset-password'].includes(type) && <label>Password<input type="password" required maxLength={128} minLength={type === 'login' ? undefined : 8} autoComplete={type === 'login' ? 'current-password' : 'new-password'} {...register('password')}/></label>}
        {type === 'login' && <><details><summary>Administrator sign-in</summary><label>Authentication code<input inputMode="numeric" autoComplete="one-time-code" maxLength={6} {...register('code')}/></label></details><Link className="form-link" to="/forgot-password">Forgot password?</Link></>}
        {error && <p role="alert" className="form-error">{error}</p>}
        <button className="button primary" disabled={formState.isSubmitting}>{formState.isSubmitting ? 'Working…' : button}<ArrowRight size={16}/></button>
      </form>}
    {!result && type === 'login' && <p className="auth-alt">New to Workframe? <Link to="/register">Create an account</Link></p>}
    {!result && type === 'register' && <p className="auth-alt">Already have an account? <Link to="/login">Sign in</Link></p>}
  </section><div className="auth-aside"><MatchIllustration/></div></main>
}
