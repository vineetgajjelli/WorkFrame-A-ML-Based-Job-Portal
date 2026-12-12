import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { useForm } from 'react-hook-form'
import { ArrowDown, ArrowRight, ArrowUpRight, BriefcaseBusiness, Building2, Code2, Cpu, Database,
  Globe2, Layers3, MapPin, PenTool, SlidersHorizontal, Sparkles, Target } from 'lucide-react'
import { api } from './api'
import { useSession } from './context'
import { Badge, CompanyCard, CompanyIcon, DataState, Empty, JobCard, MatchIllustration, PageHeader,
  Pagination, SearchBar, money, useAction, useData } from './ui'

const categories = [
  ['software-development', Code2, 'blue'], ['artificial-intelligence', Cpu, 'mint'],
  ['data-science', Database, 'violet'],
  ['uiux-design', PenTool, 'pink'], ['machine-learning', Cpu, 'mint'],
]

export function Home() {
  const catalog = useData('catalog/')
  const jobs = useData('jobs/')
  const companies = useData('companies/')
  return <>
    <section className="hero shell">
      <div className="hero-copy">
        <div className="hero-label"><Sparkles size={15}/> SKILL-BASED JOB MATCHING</div>
        <h1>Find work<br/>that <em>fits you<span>.</span></em></h1>
        <p>Discover opportunities that align with your skills, experience, and where you want to go next.</p>
        <SearchBar/>
        <div className="popular"><span>Popular</span>{[['Remote','work_mode=remote'],
          ...(catalog.data?.categories.filter(category => category.job_count > 0).slice(0, 3)
            .map(category => [category.name, `category=${category.slug}`]) || [])].map(([label, filter]) =>
          <Link key={label} to={`/jobs?${filter}`}>{label}</Link>)}</div>
      </div>
      <MatchIllustration/>
      <div className="hero-stats"><a href="#job-categories"><ArrowDown size={17}/> Explore opportunities</a>
        <div><strong>{catalog.data?.open_jobs ?? '—'}</strong><span>open roles</span></div>        <div><strong>{catalog.data?.companies ?? '—'}</strong><span>companies with roles</span></div>
      </div>
    </section>
    <section id="job-categories" className="shell content-section">
      <SectionTitle title="Explore by category" subtitle="Browse categories represented in current listings." to="/jobs" link="All categories"/>
      <DataState query={catalog}>{data => <div className="category-grid">{categories.map(([slug, Icon, color]) => {
        const category = data.categories.find(item => item.slug === slug)
        return category?.job_count > 0 && <Link className="category-card" to={`/jobs?category=${slug}`} key={slug}>
          <span className={`company-icon ${color}`}><Icon size={22}/></span><ArrowUpRight size={17} className="category-arrow"/>
          <strong>{category.name}</strong><small>{category.job_count} open {category.job_count === 1 ? 'role' : 'roles'}</small>
        </Link>
      })}</div>}</DataState>
    </section>
    <section className="openings"><div className="shell content-section">
      <SectionTitle title="Latest openings" subtitle="Explore the newest roles from hiring teams." to="/jobs" link="View all jobs"/>
      <DataState query={jobs}>{data => data.results.length ? <div className="job-grid">{data.results.slice(0, 6).map(job => <JobCard key={job.id} job={job} publicView/>)}</div> : <Empty>No jobs have been published yet.</Empty>}</DataState>
    </div></section>
    <section className="shell content-section">
      <SectionTitle title="Companies with open roles" subtitle="Some listings take you to the employer's official careers site." to="/companies" link="All companies"/>
      <DataState query={companies}>{data => <div className="company-grid">{data.results.slice(0, 6).map(company => <CompanyCard key={company.id} company={company}/>)}</div>}</DataState>
    </section>
    <section className="shell content-section cta"><div><Sparkles size={25}/><h2>See where your skills fit.</h2><p>Build a profile, review the skills we find in your resume, and see why each role was recommended.</p></div>
      <div><Link className="button primary" to="/register">Create a profile <ArrowRight size={16}/></Link><Link className="button outline" to="/register?role=recruiter">Hire with Workframe</Link></div>
    </section>
  </>
}

function SectionTitle({ title, subtitle, to, link }) {
  return <div className="section-title"><div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>{to && <Link className="button outline" to={to}>{link}<ArrowUpRight size={16}/></Link>}</div>
}

export function JobList() {
  const [params, setParams] = useSearchParams()
  const catalog = useData('catalog/')
  const { user } = useSession()
  const saved = useData('saved-jobs/', { enabled: user?.role === 'candidate' })
  const jobs = useData(`jobs/?${params}`)
  const page = Number(params.get('page') || 1)
  const [query, setQuery] = useState(params.get('q') || '')
  useEffect(() => {
    const current = params.get('q') || ''
    if (current !== query) setQuery(current)
  }, [params]) // Keep the search input in sync with browser navigation.
  useEffect(() => {
    if (query === (params.get('q') || '')) return
    const timer = setTimeout(() => {
      const next = new URLSearchParams(params)
      if (query.trim()) next.set('q', query.trim())
      else next.delete('q')
      next.delete('page')
      setParams(next, { replace: true })
    }, 350)
    return () => clearTimeout(timer)
  }, [query, params, setParams])
  function change(name, value) {
    const next = new URLSearchParams(params)
    if (value) next.set(name, value)
    else next.delete(name)
    if (name !== 'page') next.delete('page')
    setParams(next)
  }
  return <main className="shell page"><PageHeader title="Find jobs">Search open roles by skill, company, or location.</PageHeader>
    <div className="listing-layout"><aside className="panel filters"><h2><SlidersHorizontal size={18}/> Filters</h2>
      <label>Location<input value={params.get('location') || ''} onChange={e => change('location', e.target.value)} placeholder="City or region"/></label>
      <label>Category<select value={params.get('category') || ''} onChange={e => change('category', e.target.value)}><option value="">All categories</option>{catalog.data?.categories.map(item => <option key={item.slug} value={item.slug}>{item.name}</option>)}</select></label>
      {Object.entries({ work_mode: ['remote','hybrid','on-site'], employment_type: ['full-time','part-time','contract','internship'] }).map(([key, options]) =>
        <label key={key}>{key === 'work_mode' ? 'Work mode' : 'Employment type'}<select value={params.get(key) || ''} onChange={e => change(key, e.target.value)}><option value="">Any</option>{options.map(value => <option key={value}>{value}</option>)}</select></label>)}
      <label>Minimum salary<input type="number" min="0" value={params.get('min_salary') || ''} onChange={e => change('min_salary', e.target.value)}/></label>
      <label>Maximum experience (years)<input type="number" min="0" value={params.get('experience') || ''} onChange={e => change('experience', e.target.value)}/></label>
      <button className="button outline" onClick={() => { setQuery(''); setParams({}) }}>Clear filters</button>
    </aside>
    <section><div className="listing-toolbar"><label className="sr-only" htmlFor="listing-query">Job title, skill or company</label><input id="listing-query" value={query} onChange={e => setQuery(e.target.value)} placeholder="Job title, skill or company"/>
      <label className="sr-only" htmlFor="listing-sort">Sort results</label><select id="listing-sort" value={params.get('sort') || ''} onChange={e => change('sort', e.target.value)}>
        <option value="">Relevance</option><option value="recent">Most recent</option><option value="salary">Highest salary</option>{user?.role === 'candidate' && <option value="match">Highest match</option>}</select></div>
      <DataState query={jobs}>{data => <><p className="muted result-count">{data.count} {data.count === 1 ? 'role' : 'roles'} found</p>
        {data.results.length ? <div className="job-grid listing-grid">{data.results.map(job => <JobCard key={job.id} job={job} savedId={saved.data?.results.find(item => item.job.id === job.id)?.id}/>)}</div> : <Empty>No roles match these filters.</Empty>}
        <Pagination value={page} data={data} onChange={value => change('page', value)}/></>}</DataState>
    </section></div>
  </main>
}

export function JobDetails() {
  const { id } = useParams()
  const { user } = useSession()
  const job = useData(`jobs/${id}/`)
  const resumes = useData('candidates/me/resumes/', { enabled: user?.role === 'candidate' })
  const match = useData(`jobs/${id}/match/`, { enabled: user?.role === 'candidate', retry: false })
  const saved = useData('saved-jobs/', { enabled: user?.role === 'candidate' })
  const application = useForm()
  const report = useForm()
  const submit = useAction(data => api.post(`jobs/${id}/apply/`, data), { message: 'Application submitted.' })
  const sendReport = useAction(data => api.post(`jobs/${id}/report/`, data).then(() => report.reset()), { message: 'Report submitted.' })
  return <main className="shell page"><Link to="/jobs" className="back-link">← All jobs</Link>
    <DataState query={job}>{data => <><PageHeader title={data.title}><Link to={`/companies/${data.company.id}`}>{data.company.name}</Link> · {data.location}</PageHeader>
      <div className="details-grid"><article className="panel job-body">
        <div className="badges"><Badge>{data.employment_type === 'not specified' ? 'Employment not specified' : data.employment_type}</Badge>
          <Badge tone="violet">{data.work_mode === 'not specified' ? 'Work mode not specified' : data.work_mode}</Badge><Badge>{money(data)}</Badge></div>
        <h2>About the role</h2><p>{data.description}</p>
        {data.responsibilities && <><h2>Responsibilities</h2><p>{data.responsibilities}</p></>}
        {data.qualifications && <><h2>Qualifications</h2><p>{data.qualifications}</p></>}
        <h2>Skills</h2><div className="badges">{data.requirements.map(item => <Badge key={item.skill} tone={item.is_required ? 'violet' : ''}>{item.name}{item.is_required ? ' · Required' : ''}</Badge>)}</div>
        {data.external_apply_url ? <p>Confirm this opening is still available on the employer's website before applying.</p>
          : <p>Apply by {new Date(data.application_deadline).toLocaleDateString()}</p>}
        {user && <details className="report"><summary>Report this job</summary><form className="form" onSubmit={report.handleSubmit(value => sendReport.mutate(value))}><label>Reason<textarea required maxLength={500} {...report.register('reason')}/></label><button className="button outline" disabled={sendReport.isPending}>Send report</button></form></details>}
      </article><aside>
        <JobCard job={data} match={match.data} savedId={saved.data?.results.find(item => item.job.id === id)?.id}/>
        {data.external_apply_url ? <section className="panel application-form">
          <h2>Apply on the employer's site</h2>
          <p>You'll leave Workframe to apply. The employer's listing is the source of truth for current availability and salary.</p>
          {data.source_checked_on && <p>Official source checked {new Date(`${data.source_checked_on}T12:00:00`)
            .toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })}.</p>}
          <a className="button primary" href={data.external_apply_url} target="_blank" rel="noopener noreferrer">
            Continue to employer <ArrowUpRight size={16}/>
          </a>
        </section> : user?.role === 'candidate' ? <form className="panel form application-form" onSubmit={application.handleSubmit(value => submit.mutate(value))}>
          <h2>Apply for this role</h2><label>Reviewed resume<select {...application.register('resume_id')}><option value="">No attachment</option>{resumes.data?.results.filter(item => item.confirmed).map(item => <option key={item.id} value={item.id}>{item.original_filename}</option>)}</select></label>
          <label>Cover letter<textarea maxLength={6000} {...application.register('cover_letter')}/></label>
          <button className="button primary" disabled={submit.isPending || submit.isSuccess}>{submit.isSuccess ? 'Application submitted' : 'Submit application'}</button>
        </form> : !user && <Link className="button primary application-form" to={`/login?next=/jobs/${id}`}>Sign in to apply <ArrowRight size={16}/></Link>}
      </aside></div></>}</DataState></main>
}

export function CompanyList() {
  const [page, setPage] = useState(1)
  const companies = useData(`companies/?page=${page}`)
  return <main className="shell page"><PageHeader title="Companies">Browse companies with open roles. Some listings take you to the employer's official careers site.</PageHeader>
    <DataState query={companies}>{data => <><div className="company-grid">{data.results.map(company => <CompanyCard key={company.id} company={company}/>)}</div><Pagination value={page} data={data} onChange={setPage}/></>}</DataState></main>
}

export function CompanyDetails() {
  const { id } = useParams()
  const [page, setPage] = useState(1)
  const company = useData(`companies/${id}/`)
  const jobs = useData(`jobs/?company_id=${id}&page=${page}`)
  return <main className="shell page"><Link to="/companies" className="back-link">← All companies</Link>
    <DataState query={company}>{data => <section className="panel company-profile"><CompanyIcon company={data}/>
      <PageHeader title={data.name}>{data.industry}</PageHeader><p>{data.description}</p><div className="badges"><Badge><MapPin size={14}/>{data.location}</Badge>{data.company_size && <Badge><Building2 size={14}/>{data.company_size} people</Badge>}{data.website && <a href={data.website} className="badge"><Globe2 size={14}/> Website <ArrowUpRight size={14}/></a>}</div></section>}</DataState>
    <section className="content-section"><SectionTitle title="Open roles"/><DataState query={jobs}>{data => data.results.length ?
      <><div className="job-grid">{data.results.map(job => <JobCard key={job.id} job={job} publicView/>)}</div><Pagination value={page} data={data} onChange={setPage}/></> : <Empty>No open roles at this company.</Empty>}</DataState></section>
  </main>
}

export function Info({ type }) {
  const { register, handleSubmit, reset } = useForm()
  const send = useAction(data => api.post('contact/', data).then(() => reset()), { message: 'Your message was sent.' })
  if (type === 'contact') return <main className="shell page narrow"><PageHeader title="Contact Workframe">Send a question about your account or experience.</PageHeader>
    <form className="panel form" onSubmit={handleSubmit(data => send.mutate(data))}><label>Email<input type="email" required {...register('email')}/></label><label>Message<textarea required maxLength={3000} {...register('message')}/></label><button className="button primary" disabled={send.isPending}>Send message</button></form></main>
  const copy = {
    privacy: ['Privacy', 'We use your account and profile details to operate the job portal. Resume processing requires your consent. Verified recruiters can download a reviewed resume only when you attach it to an application they manage.',
      'You can export your data, delete your resumes, or delete your account from the dashboard. Optional email updates can be turned off there.'],
    terms: ['Terms', 'Use Workframe to find work or recruit for genuine roles. Provide accurate information and use candidate data only for handling applications you are authorized to review.',
      'Match scores indicate how closely available profile information aligns with the posting. Hiring decisions require human review.'],
  }
  if (copy[type]) return <main className="shell page narrow"><PageHeader title={copy[type][0]}/><article className="panel job-body">{copy[type].slice(1).map(text => <p key={text}>{text}</p>)}</article></main>
  return <main className="shell page"><PageHeader title="How Workframe matches jobs">See the skills and preferences behind every recommendation.</PageHeader>
    <div className="job-grid">{[[Layers3, 'Build a profile', 'Add skills, experience, and work preferences. Upload a readable PDF or DOCX resume and confirm the skills we extracted.'],
      [Target, 'Compare your fit', 'Recommendations compare confirmed skills, relevant profile text, experience, and preferences against currently open jobs.'],
      [BriefcaseBusiness, 'Apply and follow up', 'For roles managed by Workframe, apply with a reviewed resume and follow updates here. For employer-hosted listings, continue on the official careers site; those submissions are not tracked in Workframe.']].map(([Icon, title, text]) =>
      <article className="panel job-body" key={title}><span className="company-icon violet"><Icon size={22}/></span><h2>{title}</h2><p>{text}</p></article>)}</div><Link className="button primary application-form" to="/jobs">Browse jobs <ArrowRight size={16}/></Link></main>
}
