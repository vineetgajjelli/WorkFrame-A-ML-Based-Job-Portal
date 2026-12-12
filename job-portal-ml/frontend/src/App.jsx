import { lazy, Suspense } from 'react'
import { Link, Route, Routes, useLocation } from 'react-router-dom'
import { AuthPage } from './auth-pages'
import { CompanyDetails, CompanyList, Home, Info, JobDetails, JobList } from './public'
import { Footer, Navbar, PageHeader, ScrollToTop } from './ui'

const dashboard = name => lazy(() => import('./dashboard').then(module => ({ default: module[name] })))
const Layout = dashboard('DashboardLayout')
const Role = dashboard('Role')
const Overview = dashboard('Overview')
const Matches = dashboard('Matches')
const Saved = dashboard('Saved')
const Profile = dashboard('Profile')
const Applications = dashboard('Applications')
const Notifications = dashboard('Notifications')
const Account = dashboard('Account')
const ManageJobs = dashboard('ManageJobs')
const JobEditor = dashboard('JobEditor')
const CompanySettings = dashboard('CompanySettings')
const AdminList = dashboard('AdminList')

function MessagePage({ denied }) {
  return <main className="shell page narrow"><PageHeader title={denied ? 'Access restricted' : 'Page not found'}>{denied ? 'This page is unavailable for your account.' : 'The page you’re looking for may have moved.'}</PageHeader><Link className="button primary" to="/">Go to homepage</Link></main>
}

export default function App() {
  const location = useLocation()
  const candidate = component => <Role roles={['candidate']}>{component}</Role>
  const recruiter = component => <Role roles={['recruiter']}>{component}</Role>
  return <><a className="skip" href="#main-content">Skip to content</a><Navbar/><div id="main-content" tabIndex={-1} className="main-content">
    <Suspense fallback={<div className="shell page"><div className="skeleton" role="status" aria-label="Loading page"/></div>}>
    <Routes location={location}>
      <Route path="/" element={<main><Home/></main>}/>
      <Route path="/jobs" element={<JobList/>}/><Route path="/jobs/:id" element={<JobDetails/>}/>
      <Route path="/companies" element={<CompanyList/>}/><Route path="/companies/:id" element={<CompanyDetails/>}/>
      {['about','contact','privacy','terms'].map(type => <Route key={type} path={type} element={<Info key={type} type={type}/>}/>)}
      {['login','register','forgot-password','reset-password','verify-email'].map(type => <Route key={type} path={type} element={<AuthPage key={type} type={type}/>}/>)}
      <Route path="dashboard" element={<Layout/>}><Route index element={<Overview/>}/>
        <Route path="matches" element={candidate(<Matches/>)}/><Route path="saved" element={candidate(<Saved/>)}/><Route path="profile" element={candidate(<Profile/>)}/>
        <Route path="applications" element={<Role roles={['candidate','recruiter']}><Applications/></Role>}/>
        <Route path="applications/:id" element={recruiter(<Applications/>)}/>
        <Route path="company" element={recruiter(<CompanySettings/>)}/><Route path="manage-jobs" element={recruiter(<ManageJobs/>)}/>
        <Route path="manage-jobs/new" element={recruiter(<JobEditor key="new"/>)}/><Route path="manage-jobs/:id" element={recruiter(<JobEditor key="edit"/>)}/>
        {['verification','users','moderation','reports'].map(section => <Route key={section} path={section} element={<Role roles={['admin']}><AdminList section={section}/></Role>}/>)}
        <Route path="notifications" element={<Notifications/>}/><Route path="account" element={<Account/>}/>
      </Route>
      <Route path="unauthorized" element={<MessagePage denied/>}/><Route path="*" element={<MessagePage/>}/>
    </Routes></Suspense></div><Footer/><ScrollToTop/></>
}
