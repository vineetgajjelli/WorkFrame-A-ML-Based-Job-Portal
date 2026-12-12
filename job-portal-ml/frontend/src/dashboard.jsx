import { useEffect, useState } from 'react'
import { Link, NavLink, Navigate, Outlet, useParams } from 'react-router-dom'
import { useForm } from 'react-hook-form'
import { ArrowUpRight, Bell, Bookmark, BriefcaseBusiness, Building2, CircleHelp, FileText, LayoutDashboard, Moon, Plus, Settings, Sparkles, Sun, UploadCloud, Users } from 'lucide-react'
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from './api'
import { useFeedback, useSession } from './context'
import { Badge, CompanyIcon, DataState, Empty, JobCard, PageHeader, Pagination, money, useAction, useData } from './ui'

const nav = {
  candidate: [['Home','',LayoutDashboard], ['My Jobs','saved',Bookmark], ['My Work','applications',BriefcaseBusiness], ['Recommendations','matches',Sparkles], ['Profile & resume','profile',FileText]],
  recruiter: [['Home','',LayoutDashboard], ['Company','company',Building2], ['Manage jobs','manage-jobs',BriefcaseBusiness], ['Applications','applications',Users]],
  admin: [['Home','',LayoutDashboard], ['Recruiter verification','verification',Building2], ['Users','users',Users], ['Job moderation','moderation',BriefcaseBusiness], ['Reports','reports',FileText]],
}

export function DashboardLayout() {
  const { user, loading } = useSession()
  const { theme, setTheme } = useFeedback()
  if (loading) return <main className="shell page"><div className="skeleton" role="status" aria-label="Loading account"/></main>
  if (!user) return <Navigate to="/login" replace/>
  return <div className="shell dashboard-layout"><aside className="dashboard-side"><div className="workspace-label"> {user.role === 'candidate' ? 'Candidate' : user.role === 'recruiter' ? 'Recruiter' : 'Administrator'} workspace</div>
    <nav aria-label="Dashboard">{[...nav[user.role], ['Notifications','notifications',Bell], ['Account settings','account',Settings]].map(([label, route, Icon]) =>
      <NavLink key={route} end={!route} to={route ? `/dashboard/${route}` : '/dashboard'}><Icon size={18}/>{label}</NavLink>)}</nav>
    <div className="dashboard-sidebar-bottom">
      <Link to="/contact"><CircleHelp size={17}/>Help center</Link>
      <button type="button" onClick={() => setTheme(theme === 'light' ? 'dark' : 'light')}><span>{theme === 'light' ? <Moon size={17}/> : <Sun size={17}/>}Dark mode</span><span className={`theme-switch ${theme === 'dark' ? 'is-on' : ''}`}/></button>
    </div>
    </aside><main className="dashboard-main"><Outlet/></main></div>
}

export function Role({ roles, children }) {
  const { user } = useSession()
  return roles.includes(user?.role) ? children : <Navigate to="/unauthorized" replace/>
}

function Chart({ rows }) {
  if (!rows?.length) return <Empty>No activity to chart yet.</Empty>
  return <div className="chart" aria-label={rows.map(row => `${row.label}: ${row.total}`).join(', ')} role="img"><ResponsiveContainer width="100%" height={220}>
    <BarChart data={rows} margin={{ top: 12, right: 14, left: -12, bottom: 4 }}><XAxis dataKey="label" tick={{ fontSize: 11 }}/><YAxis allowDecimals={false}/>
      <Tooltip cursor={{ fill: 'var(--accent-soft)' }}/><Bar dataKey="total" fill="#7150df" radius={[6,6,0,0]} maxBarSize={45}/></BarChart></ResponsiveContainer></div>
}

export function Overview() {
  const { user } = useSession()
  if (user.role === 'candidate') return <CandidateOverview user={user}/>
  return <StaffOverview user={user}/>
}

function CandidateOverview({ user }) {
  const profile = useData('candidates/me/')
  const applications = useData('applications/me/')
  const resumes = useData('candidates/me/resumes/')
  const recs = useData('recommendations/jobs/', { refetchInterval: query => query.state.data?.count ? false : 4000 })
  const statuses = applications.data?.results.reduce((result, item) => {
    result[item.status] = (result[item.status] || 0) + 1
    return result
  }, {})
  return <><PageHeader title={`Welcome, ${user.first_name || 'there'}`}>Manage your profile and find roles that fit your skills.</PageHeader>
    <div className="metric-grid"><Metric label="Profile completion" value={profile.data ? `${profile.data.profile_completion}%` : '—'}/>
      <Metric label="Latest resume" value={resumes.data?.results[0]?.processing_status || 'No resume'}/><Metric label="Applications" value={applications.data?.count ?? '—'}/></div>
    <section className="dashboard-section"><div className="section-title"><h2>Recommended for you</h2><Link className="button outline" to="/dashboard/matches">View matches</Link></div>
    <DataState query={recs}>{data => data.results.length ? <div className="job-grid dash-jobs">{data.results.slice(0, 3).map(match => <JobCard key={match.job.id} job={match.job} match={match}/>)}</div> :
      <Empty>Add your skills and refresh recommendations to see matches.</Empty>}</DataState></section>
    <section className="panel"><h2>Recent application statuses</h2><Chart rows={Object.entries(statuses || {}).map(([label,total]) => ({ label,total }))}/><Link to="/dashboard/applications">View applications</Link></section>
  </>
}

function Metric({ label, value }) {
  return <div className="panel metric"><span>{label}</span><strong>{value}</strong></div>
}

function StaffOverview({ user }) {
  const admin = user.role === 'admin'
  const stats = useData(admin ? 'admin/analytics/' : 'recruiters/dashboard/')
  return <><PageHeader title={admin ? 'Platform overview' : 'Recruiting overview'} action={!admin && <Link className="button primary" to="/dashboard/manage-jobs/new"><Plus size={17}/> Create job</Link>}>
    {admin ? 'Monitor hiring activity and review platform reports.' : 'Track openings, applications, and interviews.'}</PageHeader>
    <DataState query={stats}>{data => <><div className="metric-grid">{Object.entries(data).filter(([, value]) => typeof value === 'number').map(([label,value]) => <Metric key={label} label={label.replaceAll('_',' ')} value={value}/>)}</div>
      <section className="panel dashboard-section"><h2>{admin ? 'Open jobs by category' : 'Application pipeline'}</h2><Chart rows={admin ? data.categories : data.statuses}/></section>
      {admin && <section className="panel dashboard-section"><h2>Resume processing</h2><Chart rows={data.resume_tasks}/><a href="/manage/">Open Django administration</a></section>}</>}</DataState>
  </>
}

function Paged({ path, children, refetchInterval }) {
  const [page, setPage] = useState(1)
  const query = useData(`${path}${path.includes('?') ? '&' : '?'}page=${page}`, { refetchInterval })
  return <DataState query={query}>{data => <>{children(data.results)}<Pagination value={page} data={data} onChange={setPage}/></>}</DataState>
}

export function Matches() {
  const [pending, setPending] = useState(false)
  useEffect(() => {
    if (!pending) return
    const timer = setTimeout(() => setPending(false), 15000)
    return () => clearTimeout(timer)
  }, [pending])
  const refresh = useAction(() => api.post('recommendations/refresh/').then(() => setPending(true)), { message: 'Recommendations are refreshing.' })
  return <><PageHeader title="Recommended jobs" action={<button className="button primary" disabled={refresh.isPending || pending} onClick={() => refresh.mutate()}><Sparkles size={17}/>{pending ? 'Refreshing…' : 'Refresh matches'}</button>}>
    Scores reflect your fit against the posting and the information available in your profile.</PageHeader>
    <Paged path="recommendations/jobs/" refetchInterval={query => pending || !query.state.data?.count ? 2500 : false}>{items => items.length ?
      <div className="job-grid dash-jobs">{items.map(match => <JobCard key={match.job.id} job={match.job} match={match}/>)}</div> : <Empty>No recommendations yet. Complete your profile and refresh matches.</Empty>}</Paged></>
}

export function Saved() {
  const [page, setPage] = useState(1)
  const [selectedId, setSelectedId] = useState(null)
  const [sort, setSort] = useState('newest')
  const saved = useData(`saved-jobs/?page=${page}`)
  return <DataState query={saved}>{data => {
    const items = [...data.results].sort((a, b) => {
      if (sort === 'title') return a.job.title.localeCompare(b.job.title)
      const postedAt = item => new Date(item.job.published_at || item.job.created_at || 0).getTime()
      return sort === 'oldest' ? postedAt(a) - postedAt(b) : postedAt(b) - postedAt(a)
    })
    const selected = items.find(item => item.id === selectedId) || items[0]
    return <section className="saved-jobs-page">
      <PageHeader title="My Jobs">Keep track of the roles you want to explore.</PageHeader>
      <div className="saved-job-tabs" aria-label="Job lists">
        <Link to="/jobs">All jobs</Link><Link to="/dashboard/saved" className="active" aria-current="page">Saved jobs <span>{data.count}</span></Link>
      </div>
      {items.length ? <>
        <div className="saved-job-toolbar">
          <p>{data.count} saved {data.count === 1 ? 'job' : 'jobs'}</p>
          <label>Sort by <select aria-label="Sort saved jobs" value={sort} onChange={event => setSort(event.target.value)}>
            <option value="newest">Newest first</option><option value="oldest">Oldest first</option><option value="title">Job title</option>
          </select></label>
        </div>
        <div className="saved-workspace">
          <div className="saved-job-list" aria-label="Saved jobs">
            {items.map(item => <SavedJobRow key={item.id} item={item} selected={selected?.id === item.id} onSelect={() => setSelectedId(item.id)}/>)}
            <Pagination value={page} data={data} onChange={setPage}/>
          </div>
          {selected && <SavedJobDetails key={selected.job.id} item={selected}/>}
        </div>
      </> : <Empty>You haven’t saved any open jobs yet. <Link to="/jobs">Browse open jobs</Link></Empty>}
    </section>
  }}</DataState>
}

function SavedJobRow({ item, selected, onSelect }) {
  const remove = useAction(() => api.delete(`saved-jobs/${item.id}/`), { message: 'Job removed from saved jobs.' })
  const { job } = item
  return <article className={`saved-job-card ${selected ? 'selected' : ''}`}>
    <button type="button" className="saved-job-select" onClick={onSelect} aria-pressed={selected}>
      <CompanyIcon company={job.company}/>
      <span className="saved-job-copy"><strong>{job.title}</strong><small>{job.company.name} · {job.location}</small></span>
      <span className="saved-job-badges"><Badge>{job.employment_type === 'not specified' ? 'Employment not specified' : job.employment_type}</Badge>
        <Badge>{job.work_mode === 'not specified' ? 'Work mode not specified' : job.work_mode}</Badge></span>
      <span className="saved-job-bottom"><span>{money(job)}</span><small>{job.external_apply_url ? 'Official employer site' :
        job.application_deadline ? `Apply by ${new Date(job.application_deadline).toLocaleDateString()}` : 'Open role'}</small></span>
    </button>
    <button type="button" className="saved-job-remove" aria-label={`Remove ${job.title} from saved jobs`} disabled={remove.isPending} onClick={() => remove.mutate()}><Bookmark size={17} fill="currentColor"/></button>
  </article>
}

function SavedJobDetails({ item }) {
  const jobQuery = useData(`jobs/${item.job.id}/`)
  return <aside className="saved-job-detail" aria-label="Selected job details">
    <DataState query={jobQuery}>{job => <>
      <div className="saved-detail-heading"><CompanyIcon company={job.company}/><div><h2>{job.title}</h2><p>{job.company.name} · {job.location}</p></div></div>
      <div className="badges"><Badge>{job.employment_type === 'not specified' ? 'Employment not specified' : job.employment_type}</Badge>
        <Badge>{job.work_mode === 'not specified' ? 'Work mode not specified' : job.work_mode}</Badge><Badge>{money(job)}</Badge></div>
      <div className="saved-detail-actions">{job.external_apply_url
        ? <a className="button primary" href={job.external_apply_url} target="_blank" rel="noopener noreferrer">Apply on employer site <ArrowUpRight size={16}/></a>
        : <Link className="button primary" to={`/jobs/${job.id}`}>View job &amp; apply <ArrowUpRight size={16}/></Link>}</div>
      <section><h3>Job overview</h3><p>{job.description}</p></section>
      {job.responsibilities && <section><h3>Key responsibilities</h3><p>{job.responsibilities}</p></section>}
      {job.qualifications && <section><h3>Qualifications</h3><p>{job.qualifications}</p></section>}
      {job.requirements?.length > 0 && <section><h3>Skills</h3><div className="badges">{job.requirements.map(requirement =>
        <Badge key={requirement.skill} tone={requirement.is_required ? 'violet' : ''}>{requirement.name}</Badge>)}</div></section>}
    </>}</DataState>
  </aside>
}

function SkillSelect({ label, options, value, onChange }) {
  const [query, setQuery] = useState('')
  const chosen = options.filter(item => value.includes(item.id))
  const remaining = options.filter(item => !value.includes(item.id) && item.name.toLowerCase().includes(query.toLowerCase())).slice(0, 12)
  return <fieldset className="skill-select"><legend>{label}</legend><div className="badges">{chosen.map(item => <button type="button" className="badge violet" key={item.id} aria-label={`Remove ${item.name}`} onClick={() => onChange(value.filter(id => id !== item.id))}>{item.name} ×</button>)}</div>
    <input aria-label={`Search ${label.toLowerCase()}`} placeholder="Find a skill" value={query} onChange={event => setQuery(event.target.value)}/>
    {query && <div className="badges">{remaining.map(item => <button type="button" className="badge" key={item.id} onClick={() => { onChange([...value,item.id]); setQuery('') }}>{item.name} +</button>)}</div>}
  </fieldset>
}

const profileFields = [['headline','Headline'], ['location','Location'], ['years_of_experience','Years of experience','number'], ['expected_salary','Expected salary','number'], ['portfolio_url','Portfolio URL','url']]

export function Profile() {
  const profile = useData('candidates/me/')
  const catalog = useData('skills/')
  return <><PageHeader title="Profile & resume">Review your resume and choose which skills are used for matching.</PageHeader>
    <DataState query={profile}>{data => <><ProfileForm data={data} options={catalog.data || []}/><Entries entries={data.entries}/></>}</DataState>
    <ResumeUpload options={catalog.data || []}/>
  </>
}

function ProfileForm({ data, options }) {
  const { register, handleSubmit } = useForm({ defaultValues: { ...data, preferred_locations: data.preferred_locations.join(', ') } })
  const [skills, setSkills] = useState(data.skills.map(item => item.id))
  const categories = useData('catalog/')
  const save = useAction(values => api.patch('candidates/me/', { ...values, skill_ids: skills,
    preferred_locations: values.preferred_locations.split(',').map(item => item.trim()).filter(Boolean),
    years_of_experience: values.years_of_experience === '' ? null : values.years_of_experience,
    expected_salary: values.expected_salary === '' ? null : values.expected_salary }), { message: 'Profile saved.' })
  return <form className="panel form" onSubmit={handleSubmit(values => save.mutate(values))}><h2>Profile details</h2><progress aria-label="Profile completion" value={data.profile_completion} max="100"/>
    <div className="form-row">{profileFields.map(([field,label,type]) => <label key={field}>{label}<input type={type || 'text'} min={type === 'number' ? 0 : undefined} {...register(field)}/></label>)}
      <label>Preferred locations<input placeholder="Separate cities with commas" {...register('preferred_locations')}/></label>
      <label>Preferred work mode<select {...register('preferred_work_mode')}><option value="">Any</option>{['remote','hybrid','on-site'].map(value => <option key={value}>{value}</option>)}</select></label>
      <label>Preferred employment<select {...register('preferred_job_type')}><option value="">Any</option>{['full-time','part-time','contract','internship'].map(value => <option key={value}>{value}</option>)}</select></label>
      <label>Preferred category<select {...register('preferred_category')}><option value="">Any</option>{categories.data?.categories.map(item => <option key={item.slug} value={item.slug}>{item.name}</option>)}</select></label>
      <label>Salary currency<select {...register('preferred_currency')}>{['USD','INR','EUR','GBP','CAD'].map(value => <option key={value}>{value}</option>)}</select></label></div>
    <label>Professional summary<textarea maxLength={8000} {...register('professional_summary')}/></label>
    <SkillSelect label="Profile skills" options={options} value={skills} onChange={setSkills}/>
    <button className="button primary" disabled={save.isPending}>Save profile</button></form>
}

function Entries({ entries }) {
  const [edit, setEdit] = useState(null)
  const remove = useAction(id => api.delete(`candidates/me/entries/${id}/`), { message: 'Profile entry removed.' })
  return <section className="panel dashboard-section"><div className="section-title"><h2>Experience, education & projects</h2><button className="button outline" onClick={() => setEdit({})}>Add entry</button></div>
    {entries.map(entry => <div className="compact-row" key={entry.id}><div><strong>{entry.title}</strong><small>{entry.kind} {entry.organization && `· ${entry.organization}`}</small></div>
      <button className="button text" onClick={() => setEdit(entry)}>Edit</button><button className="button text" onClick={() => window.confirm('Delete this profile entry?') && remove.mutate(entry.id)}>Delete</button></div>)}
    {edit && <EntryForm key={edit.id || 'new'} entry={edit} close={() => setEdit(null)}/>}</section>
}

function EntryForm({ entry, close }) {
  const { register, handleSubmit } = useForm({ defaultValues: entry })
  const save = useAction(values => {
    const data = { ...values, start_date: values.start_date || null, end_date: values.end_date || null }
    return (entry.id ? api.patch(`candidates/me/entries/${entry.id}/`, data) : api.post('candidates/me/entries/', data)).then(close)
  }, { message: 'Profile entry saved.' })
  return <form className="form application-form" onSubmit={handleSubmit(values => save.mutate(values))}><div className="form-row"><label>Type<select {...register('kind')}>{['experience','education','certification','project'].map(value => <option key={value}>{value}</option>)}</select></label>
    <label>Title<input required {...register('title')}/></label><label>Organization<input {...register('organization')}/></label>
    <label>Start date<input type="date" {...register('start_date')}/></label><label>End date<input type="date" {...register('end_date')}/></label></div>
    <label>Description<textarea {...register('description')}/></label><div className="button-row"><button className="button primary" disabled={save.isPending}>Save entry</button><button type="button" className="button outline" onClick={close}>Cancel</button></div></form>
}

function ResumeUpload({ options }) {
  const { register, handleSubmit, reset } = useForm()
  const upload = useAction(async values => {
    const data = new FormData()
    data.append('file', values.file[0])
    data.append('consent', values.consent)
    await api.post('candidates/me/resumes/', data)
    reset()
  }, { message: 'Resume uploaded. Processing may take a moment.' })
  return <section className="panel dashboard-section"><h2>Resumes</h2><form className="form" onSubmit={handleSubmit(values => upload.mutate(values))}>
    <label className="drop-zone"><UploadCloud size={24}/> Upload a PDF or DOCX file<input type="file" required accept=".pdf,.docx" {...register('file')}/></label>
    <label className="checkbox"><input type="checkbox" required {...register('consent')}/> I agree to resume processing for skill extraction and matching.</label>
    <button className="button primary" disabled={upload.isPending}>Upload resume</button></form>
    <Paged path="candidates/me/resumes/" refetchInterval={query => query.state.data?.results.some(item => ['queued','processing'].includes(item.processing_status)) ? 1500 : false}>
      {items => items.map(resume => <ResumeRow key={resume.id} resume={resume} options={options}/>)}</Paged>
  </section>
}

function ResumeRow({ resume, options }) {
  const [selection, setSkills] = useState(null)
  const skills = selection ?? (resume.confirmed ? resume.confirmed_skills : resume.parsed_data.skills || []).map(skill => skill.id)
  const save = useAction(() => api.patch(`resumes/${resume.id}/`, { skill_ids: skills }), { message: 'Resume skills confirmed.' })
  const remove = useAction(() => api.delete(`resumes/${resume.id}/`), { message: 'Resume deleted.' })
  return <div className="resume-row"><div className="compact-row"><div><strong>{resume.original_filename}</strong><small>{resume.processing_error}</small></div><Badge tone={resume.confirmed ? 'green' : 'violet'}>{resume.confirmed ? 'Reviewed' : resume.processing_status}</Badge>
    <button className="button text" onClick={() => window.confirm('Delete this resume and remove it from existing applications?') && remove.mutate()}>Delete</button></div>
    {resume.processing_status === 'completed' && <details><summary>Review extracted skills</summary><SkillSelect key={resume.confirmed} label="Resume skills" options={options} value={skills} onChange={setSkills}/>
      <button className="button outline" disabled={save.isPending} onClick={() => save.mutate()}>Confirm skills</button></details>}
    {resume.processing_status === 'completed' && Object.keys(resume.parsed_data.sections || {}).length > 0 &&
      <details><summary>View extracted sections</summary>{Object.entries(resume.parsed_data.sections).map(([title,text]) =>
        <div key={title}><h3 className="capitalize">{title}</h3><p className="preserve">{text}</p></div>)}</details>}</div>
}

const transitions = { submitted:['reviewed','shortlisted','rejected'], reviewed:['shortlisted','rejected'],
  shortlisted:['interview','rejected'], interview:['offer','rejected'], offer:['hired','rejected'] }

async function download(path, filename) {
  const result = await api.get(path, { responseType: 'blob' })
  const url = URL.createObjectURL(result.data)
  const link = document.createElement('a')
  link.href = url; link.download = filename; link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function Applications() {
  const { user } = useSession()
  const { id } = useParams()
  const [status, setStatus] = useState('')
  const [sort, setSort] = useState('')
  const staff = user.role === 'recruiter'
  const filters = new URLSearchParams({ status, sort })
  return <><PageHeader title={staff ? 'Candidate applications' : 'My applications'}>Review application progress and status history.</PageHeader>
    <div className="listing-toolbar"><label>Status<select value={status} onChange={event => setStatus(event.target.value)}><option value="">All statuses</option>{['submitted','reviewed','shortlisted','interview','offer','hired','rejected','withdrawn'].map(value => <option key={value}>{value}</option>)}</select></label>
      {staff && <label>Sort<select value={sort} onChange={event => setSort(event.target.value)}><option value="">Most recent</option><option value="match">Highest match</option></select></label>}</div>
    <Paged key={String(filters)} path={`${id ? `jobs/${id}/applications/` : 'applications/me/'}?${filters}`}>{items => items.length ? <div className="stack">{items.map(item => <ApplicationRow key={item.id} item={item} staff={staff}/>)}</div> : <Empty>No applications to show.</Empty>}</Paged></>
}

function ApplicationRow({ item, staff }) {
  const { register, handleSubmit, watch } = useForm()
  const status = watch('status')
  const change = useAction(values => staff ? api.patch(`applications/${item.id}/status/`, {
    status: values.status, ...(values.status === 'interview' ? { interview: { scheduled_at: new Date(values.scheduled_at).toISOString(), details: values.details } } : {}),
  }) : api.post(`applications/${item.id}/withdraw/`), { message: 'Application updated.' })
  const getResume = useAction(() => download(`resumes/${item.resume_id}/download/`, 'candidate-resume'), { invalidate: false })
  return <article className="panel"><div className="section-title"><div><h2>{staff ? item.candidate_name : item.job.title}</h2>
    <p>{staff ? `${item.candidate_headline} · ${item.job.title}` : item.job.company.name}</p></div><Badge tone="violet">{item.status}</Badge></div>
    {item.match_score_at_application != null && <p>{item.match_score_at_application}% match at application</p>}
    {item.cover_letter && <p className="preserve">{item.cover_letter}</p>}
    {staff && item.resume_id && item.status !== 'withdrawn' && <button className="button outline" onClick={() => getResume.mutate()}>Download resume</button>}
    <details><summary>Status history</summary><ul>{item.history.map((entry,index) => <li key={index}>{entry.status} · {new Date(entry.created_at).toLocaleString()}</li>)}</ul></details>
    {item.interviews.map(interview => <p key={interview.id}>Interview on {new Date(interview.scheduled_at).toLocaleString()}. {interview.details}</p>)}
    {transitions[item.status] && (staff ? <form className="form application-form" onSubmit={handleSubmit(values => change.mutate(values))}><label>Update status<select required {...register('status')}><option value="">Select status</option>{transitions[item.status].map(value => <option key={value}>{value}</option>)}</select></label>
      {status === 'interview' && <><label>Interview date and time<input type="datetime-local" required {...register('scheduled_at')}/></label><label>Interview details<input maxLength={600} required {...register('details')}/></label></>}
      <button className="button primary" disabled={change.isPending}>Update application</button></form> :
      <button className="button outline application-form" disabled={change.isPending} onClick={() => window.confirm('Withdraw this application?') && change.mutate()}>Withdraw application</button>)}</article>
}

export function Notifications() {
  const read = useAction(id => id ? api.patch(`notifications/${id}/read/`) : api.post('notifications/read-all/'))
  return <><PageHeader title="Notifications" action={<button className="button outline" onClick={() => read.mutate()}>Mark all as read</button>}/>
    <Paged path="notifications/">{items => items.length ? <div className="panel">{items.map(item => <div className="compact-row" key={item.id}><div><strong>{item.message}</strong><small>{new Date(item.created_at).toLocaleString()}</small></div>{!item.read && <button className="button text" onClick={() => read.mutate(item.id)}>Mark as read</button>}</div>)}</div> : <Empty>You have no notifications.</Empty>}</Paged></>
}

export function Account() {
  const { user, setUser, logout } = useSession()
  const { register, handleSubmit } = useForm()
  const save = useAction(value => api.patch('auth/me/', { email_notifications: value }).then(result => setUser(result.data)), { message: 'Email preferences saved.' })
  const getData = useAction(() => download('account/data/', 'workframe-data.json'), { invalidate: false })
  const remove = useAction(data => api.delete('account/data/', { data }).then(logout), { message: 'Account deleted.' })
  return <><PageHeader title="Account settings">{user.email}</PageHeader><section className="panel form"><h2>Privacy and notifications</h2><label className="checkbox"><input type="checkbox" checked={user.email_notifications} onChange={event => save.mutate(event.target.checked)}/> Email me optional updates</label>
    {user.role !== 'admin' && <button className="button outline" onClick={() => getData.mutate()}>Download my data</button>}</section>
    {user.role !== 'admin' && <section className="panel dashboard-section"><h2>Delete your account</h2><p>This permanently removes your profile and associated records.</p>
      <form className="form" onSubmit={handleSubmit(data => window.confirm('Permanently delete your account?') && remove.mutate(data))}><label>Confirm password<input type="password" required {...register('password')}/></label><button className="button danger" disabled={remove.isPending}>Delete account</button></form></section>}</>
}

export function CompanySettings() {
  const company = useData('recruiters/company/')
  return <><PageHeader title="Company profile">Create your public company profile and submit verification details.</PageHeader>
    <DataState query={company}>{data => <CompanyForm data={data}/>}</DataState></>
}

function CompanyForm({ data }) {
  const main = useForm({ defaultValues: data.company || {} })
  const verification = useForm()
  const save = useAction(values => api.put('recruiters/company/', values), { message: 'Company profile saved.' })
  const verify = useAction(values => api.post('recruiters/company/', values), { message: 'Verification information submitted.' })
  return <><form className="panel form" onSubmit={main.handleSubmit(values => save.mutate(values))}>
    <div className="form-row">{[['name','Company name'],['industry','Industry'],['company_size','Company size'],['location','Location'],['website','Website']].map(([key,label]) =>
      <label key={key}>{label}<input type={key === 'website' ? 'url' : 'text'} required={['name','industry','location'].includes(key)} {...main.register(key)}/></label>)}</div>
    <label>Description<textarea required maxLength={8000} {...main.register('description')}/></label><button className="button primary" disabled={save.isPending}>Save company</button></form>
    {data.company && <form className="panel form dashboard-section" onSubmit={verification.handleSubmit(values => verify.mutate(values))}><h2>Verification <Badge tone="violet">{data.verification_status}</Badge></h2>
      <label>Verification information<textarea required maxLength={4000} placeholder="Provide your role and a public company reference." {...verification.register('information')}/></label>
      <button className="button outline" disabled={verify.isPending}>Submit verification</button></form>}</>
}

export function ManageJobs() {
  const state = useAction(({ id, action }) => api.post(`jobs/${id}/${action}/`), { message: 'Job status updated.' })
  const remove = useAction(id => api.delete(`jobs/${id}/`), { message: 'Draft deleted.' })
  return <><PageHeader title="Manage jobs" action={<Link className="button primary" to="/dashboard/manage-jobs/new"><Plus size={17}/> Create job</Link>}/>
    <Paged path="recruiters/jobs/">{items => items.length ? <div className="panel table-wrap"><table><thead><tr><th>Role</th><th>Status</th><th>Actions</th></tr></thead><tbody>
      {items.map(job => <tr key={job.id}><td><Link to={`/jobs/${job.id}`}>{job.title}</Link></td><td><Badge tone="violet">{job.status}</Badge></td>
        <td><div className="table-actions"><Link to={`/dashboard/manage-jobs/${job.id}`}>Edit</Link><Link to={`/dashboard/applications/${job.id}`}>Applicants</Link>
          {job.status === 'published' ? <button onClick={() => state.mutate({ id: job.id, action:'close' })}>Close</button> :
            job.status !== 'rejected' && <button onClick={() => state.mutate({ id: job.id, action:'publish' })}>Publish</button>}
          {job.status === 'draft' && <button onClick={() => window.confirm('Delete this draft?') && remove.mutate(job.id)}>Delete</button>}</div></td></tr>)}</tbody></table></div> : <Empty>No job postings yet.</Empty>}</Paged></>
}

export function JobEditor() {
  const { id } = useParams()
  const job = useData(`jobs/${id}/`, { enabled: Boolean(id) })
  return <><PageHeader title={id ? 'Edit job' : 'Create a job'}/>{id ? <DataState query={job}>{data => <JobForm data={data}/>}</DataState> : <JobForm/>}</>
}

function JobForm({ data }) {
  const catalog = useData('catalog/')
  const taxonomy = useData('skills/')
  const date = data ? new Date(data.application_deadline) : null
  const localDate = date ? new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0,16) : ''
  const { register, handleSubmit } = useForm({ defaultValues: { currency:'USD', vacancies:1, minimum_experience:0, ...data, application_deadline:localDate } })
  const [required, setRequired] = useState(data?.requirements.filter(item => item.is_required).map(item => item.skill) || [])
  const [preferred, setPreferred] = useState(data?.requirements.filter(item => !item.is_required).map(item => item.skill) || [])
  const [created, setCreated] = useState(null)
  const save = useAction(values => {
    const fields = { ...values, application_deadline: new Date(values.application_deadline).toISOString(),
      requirements: [...required.map(skill => ({ skill, is_required:true })), ...preferred.filter(skill => !required.includes(skill)).map(skill => ({ skill, is_required:false }))] }
    for (const key of ['minimum_salary','maximum_salary','maximum_experience']) if (fields[key] === '') fields[key] = null
    const id = data?.id || created
    return (id ? api.patch(`jobs/${id}/`, fields) : api.post('jobs/', fields)).then(response => setCreated(response.data.id))
  }, { message: 'Job saved.' })
  return <form className="panel form" onSubmit={handleSubmit(values => save.mutate(values))}><div className="form-row">
    { [['title','Job title','text'],['location','Location','text'],['application_deadline','Deadline','datetime-local'],['vacancies','Vacancies','number'],
      ['minimum_experience','Minimum years','number'],['maximum_experience','Maximum years','number'],['minimum_salary','Minimum salary','number'],['maximum_salary','Maximum salary','number']].map(([key,label,type]) =>
      <label key={key}>{label}<input type={type} min={type === 'number' ? key === 'vacancies' ? 1 : 0 : undefined} required={['title','location','application_deadline','vacancies','minimum_experience'].includes(key)} {...register(key)}/></label>)}
    <label>Category<select required {...register('category')}><option value="">Select category</option>{catalog.data?.categories.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
    {Object.entries({ work_mode:['remote','hybrid','on-site'], employment_type:['full-time','part-time','contract','internship'], currency:['USD','INR','EUR','GBP','CAD'] }).map(([key,values]) =>
      <label key={key}>{key.replaceAll('_',' ')}<select {...register(key)}>{values.map(value => <option key={value}>{value}</option>)}</select></label>)}</div>
    {['description','responsibilities','qualifications'].map(key => <label key={key} className="capitalize">{key}<textarea required={key === 'description'} {...register(key)}/></label>)}
    <SkillSelect options={taxonomy.data || []} label="Required skills" value={required} onChange={setRequired}/>
    <SkillSelect options={taxonomy.data || []} label="Preferred skills" value={preferred} onChange={setPreferred}/>
    <div className="button-row"><button className="button primary" disabled={save.isPending}>Save job</button><Link className="button outline" to="/dashboard/manage-jobs">Back to jobs</Link></div></form>
}

const adminSections = {
  verification: ['Recruiter verification','admin/recruiters/pending/'],
  users: ['Registered users','admin/users/'],
  reports: ['Reported jobs','admin/reports/'],
  moderation: ['Job moderation','admin/jobs/'],
}

export function AdminList({ section }) {
  const [title,path] = adminSections[section]
  const update = useAction(({ item, value }) => {
    if (section === 'verification') return api.post(`admin/recruiters/${item.id}/verify/`, { approved:value })
    if (section === 'users') return api.patch(`admin/users/${item.id}/status/`, { active:value })
    if (section === 'reports') return api.patch(`admin/reports/${item.id}/`)
    return api.patch(`admin/jobs/${item.id}/`)
  }, { message: 'Moderation action recorded.' })
  return <><PageHeader title={title}/><Paged key={section} path={path}>{items => items.length ?
    <div className="panel">{items.map(item => <div className="compact-row" key={item.id}><div><strong>{item.title || item.email}</strong>
      <small>{item.information || item.reason || item.company?.name || item.company || item.role}</small>{item.status && <Badge>{item.status}</Badge>}</div>
      {section === 'verification' ? <><button className="button outline" onClick={() => update.mutate({ item, value:true })}>Approve</button><button className="button text" onClick={() => update.mutate({ item, value:false })}>Reject</button></> :
       section === 'users' ? item.role !== 'admin' && <button className="button outline" onClick={() => update.mutate({ item, value:!item.active })}>{item.active ? 'Suspend' : 'Reactivate'}</button> :
       <button className="button outline" disabled={item.status === 'rejected'} onClick={() => window.confirm(section === 'reports' ? 'Mark this report resolved?' : 'Remove this job from public listings?') && update.mutate({ item })}>{section === 'reports' ? 'Resolve' : 'Remove posting'}</button>}</div>)}</div> :
    <Empty>No items require review.</Empty>}</Paged></>
}
