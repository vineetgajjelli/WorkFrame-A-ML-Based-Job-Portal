import { useEffect, useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom'
import { ArrowRight, ArrowUp, ArrowUpRight, Bookmark, BriefcaseBusiness, Check, Code2, Command, Globe2,
  Layers3, MapPin, Moon, Search, Sun, Target, WandSparkles } from 'lucide-react'
import { api, errorMessage } from './api'
import { useFeedback, useSession } from './context'

export const brandIcons = [Layers3, Command, Code2, Target, WandSparkles]

export function Logo() {
  return <Link to="/" className="logo"><span><BriefcaseBusiness size={20} strokeWidth={2.2}/></span>Workframe<span className="logo-dot">.</span></Link>
}

export function Navbar() {
  const { user, logout } = useSession()
  const { theme, setTheme, show } = useFeedback()
  const location = useLocation()
  const navigate = useNavigate()
  const dashboard = location.pathname.startsWith('/dashboard')
  function searchJobs(event) {
    event.preventDefault()
    const query = String(new FormData(event.currentTarget).get('q') || '').trim()
    navigate(query ? `/jobs?q=${encodeURIComponent(query)}` : '/jobs')
  }
  return <header className="site-header"><div className={`shell nav ${dashboard ? 'dashboard-nav' : ''}`}>
    <Logo/>
    {dashboard ? <form className="dashboard-header-search" role="search" onSubmit={searchJobs}>
      <label className="sr-only" htmlFor="dashboard-search">Search jobs, careers and people</label>
      <input id="dashboard-search" name="q" placeholder="Search for jobs, career help, and people"/>
      <button type="submit" aria-label="Search jobs"><Search size={17}/></button>
    </form> : <nav aria-label="Main navigation"><NavLink to="/jobs">Find jobs</NavLink><NavLink to="/companies">Companies</NavLink><NavLink to="/about">How it works</NavLink></nav>}
    <div className="nav-actions">
      {!dashboard && <button className="icon-btn theme" aria-label={theme === 'light' ? 'Use dark mode' : 'Use light mode'} onClick={() => setTheme(theme === 'light' ? 'dark' : 'light')}>{theme === 'light' ? <Moon size={18}/> : <Sun size={18}/>}</button>}
      {user ? <>{!dashboard && <Link to="/dashboard" className="button dark">Dashboard</Link>}<button className="button text" onClick={() => logout().then(() => navigate('/')).catch(error => show(errorMessage(error)))}>Sign out</button></>
        : <><Link to="/login" className="button text">Log in</Link><Link to="/register" className="button dark">Get started <ArrowUpRight size={15}/></Link></>}
    </div>
  </div></header>
}

export function Footer() {
  return <footer className="site-footer"><div className="shell footer-row"><Logo/><p>Find work that fits.</p><nav aria-label="Footer navigation">{[['About','about'],['Contact','contact'],['Privacy','privacy'],['Terms','terms']].map(([label, route]) => <Link key={route} to={`/${route}`}>{label}</Link>)}</nav></div></footer>
}

export function ScrollToTop() {
  const [visible, setVisible] = useState(false)
  function scrollToTop() {
    const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    window.scrollTo({ top: 0, behavior: reducedMotion ? 'auto' : 'smooth' })
  }
  useEffect(() => {
    function updateVisibility() {
      setVisible(window.scrollY > 420)
    }
    updateVisibility()
    window.addEventListener('scroll', updateVisibility, { passive: true })
    return () => window.removeEventListener('scroll', updateVisibility)
  }, [])
  return <button className={`scroll-to-top ${visible ? 'is-visible' : ''}`} type="button" aria-label="Scroll to top"
    aria-hidden={!visible} tabIndex={visible ? 0 : -1} onClick={scrollToTop}>
    <ArrowUp size={19}/>
  </button>
}

export function useData(path, options = {}) {
  return useQuery({ queryKey: [path], queryFn: async () => (await api.get(path)).data, ...options })
}

export function useAction(handler, { message, invalidate = true } = {}) {
  const client = useQueryClient()
  const { show } = useFeedback()
  return useMutation({ mutationFn: handler,
    onSuccess: () => { if (invalidate) client.invalidateQueries(); if (message) show(message) },
    onError: error => show(errorMessage(error)),
  })
}

export function DataState({ query, children }) {
  if (query.isPending) return <div className="skeleton" role="status" aria-label="Loading"/>
  if (query.isError) return <div className="empty" role="alert"><p>{errorMessage(query.error)}</p><button className="button outline" onClick={() => query.refetch()}>Try again</button></div>
  return children(query.data)
}

export function SearchBar({ initial = {}, onSearch }) {
  const navigate = useNavigate()
  function submit(event) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    const params = new URLSearchParams()
    for (const [key, value] of values) if (value.trim()) params.set(key, value.trim())
    if (onSearch) onSearch(params)
    else navigate(`/jobs?${params}`)
  }
  return <form className="searchbar" onSubmit={submit}>
    <label><Search size={20}/><input name="q" defaultValue={initial.q || ''} aria-label="Job title, skill or company" placeholder="Job title, skill or company"/></label>
    <label><MapPin size={20}/><input name="location" defaultValue={initial.location || ''} aria-label="Location" placeholder="City or location"/></label>
    <button className="button primary" type="submit">Search jobs <ArrowRight size={17}/></button>
  </form>
}

export function CompanyIcon({ company }) {
  const Icon = brandIcons[(company.name.codePointAt(0) + company.name.length) % brandIcons.length]
  return <span className={`company-icon ${company.color}`} aria-hidden="true"><Icon size={23} strokeWidth={2}/></span>
}

export function money(job) {
  if (job.minimum_salary == null && job.maximum_salary == null) return 'Salary undisclosed'
  const locale = job.currency === 'INR' ? 'en-IN' : 'en'
  const formatter = new Intl.NumberFormat(locale, { style: 'currency', currency: job.currency,
    notation: 'compact', maximumFractionDigits: 1, currencyDisplay: 'narrowSymbol' })
  return [job.minimum_salary, job.maximum_salary].filter(value => value != null).map(value => formatter.format(value)).join('–')
}

export function Badge({ children, tone = '' }) {
  return <span className={`badge ${tone}`}>{children}</span>
}

export function JobCard({ job, match, savedId, publicView = false }) {
  const { user } = useSession()
  const save = useAction(async () => {
    if (savedId) await api.delete(`saved-jobs/${savedId}/`)
    else await api.post('saved-jobs/', { job_id: job.id })
  }, { message: savedId ? 'Job removed from saved jobs.' : 'Job saved.' })
  return <article className="job-card">
    <div className="job-top"><CompanyIcon company={job.company}/><span className="company-name">{job.company.name}</span>
      {!publicView && user?.role === 'candidate' ? <button className={`icon-btn bookmark ${savedId ? 'marked' : ''}`} aria-label={savedId ? 'Unsave job' : 'Save job'} disabled={save.isPending} onClick={() => save.mutate()}><Bookmark size={19}/></button> :
        <Link className="icon-btn bookmark" to={`/jobs/${job.id}`} aria-label={`View ${job.title}`}><ArrowUpRight size={19}/></Link>}
    </div>
    <Link className="job-title" to={`/jobs/${job.id}`}>{job.title}</Link>
    <div className="meta"><MapPin size={15}/>{job.location}</div>
    <div className="badges"><Badge>{job.employment_type === 'not specified' ? 'Employment not specified' : job.employment_type}</Badge>
      <Badge tone={job.work_mode === 'remote' ? 'green' : 'violet'}>{job.work_mode === 'not specified' ? 'Work mode not specified' : job.work_mode}</Badge>
      {job.external_apply_url && <Badge tone="green">Official listing</Badge>}
      {match?.score != null && <Badge tone="green">{match.score}% match</Badge>}</div>
    <div className="job-bottom"><strong>{money(job)}</strong><Link to={`/jobs/${job.id}`}>View role <ArrowUpRight size={14}/></Link></div>
    {match && <div className="match-summary">{match.grade && <strong>{match.grade} match</strong>}<p>{match.explanation}</p><details><summary>Score breakdown</summary>
      <dl>{Object.entries(match.components).map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{value == null ? 'Unavailable' : `${value}%`}</dd></div>)}</dl>
      <p>{match.coverage}% information coverage</p></details></div>}
  </article>
}

export function CompanyCard({ company }) {
  return <Link className="company-card" to={`/companies/${company.id}`}><CompanyIcon company={company}/><div><strong>{company.name}</strong><small>{company.industry}</small></div><ArrowUpRight size={18}/></Link>
}

export function Pagination({ data, value = 1, onChange }) {
  if (!data?.previous && !data?.next) return null
  return <div className="pagination"><button className="button outline" disabled={!data.previous} onClick={() => onChange(value - 1)}>Previous</button><span>Page {value}</span><button className="button outline" disabled={!data.next} onClick={() => onChange(value + 1)}>Next</button></div>
}

export function Empty({ children }) {
  return <div className="empty"><BriefcaseBusiness size={24}/><p>{children}</p></div>
}

export function PageHeader({ title, children, action }) {
  return <div className="page-heading"><div><h1>{title}</h1>{children && <p>{children}</p>}</div>{action}</div>
}

export function MatchIllustration() {
  return <div className="hero-art" aria-hidden="true">
    <div className="orbit orbit-one"/><div className="orbit orbit-two"/><div className="orbit orbit-three"/>
    <span className="art-node node-one"><Code2 size={23}/></span>
    <span className="art-node node-two"><Globe2 size={22}/></span>
    <span className="art-node node-three"><BriefcaseBusiness size={22}/></span>
    <span className="art-plus plus-one">+</span><span className="art-plus plus-two">+</span><span className="art-plus plus-three">+</span>
    <div className="art-card"><div className="art-card-top"><div className="art-card-icon"><WandSparkles size={19}/></div><div><strong>Your top match</strong><small>Personalized for you</small></div><div className="art-score">96<span>%</span></div></div>
      <div className="art-meter"><div/></div><div className="art-card-bottom"><Check size={13}/> Skills aligned <span>Illustrative match</span></div>
    </div>
  </div>
}
