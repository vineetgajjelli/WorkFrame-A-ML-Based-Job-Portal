import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Providers } from './context'
import { DataState, JobCard, ScrollToTop, SearchBar, money } from './ui'

function mount(component) {
  const client = new QueryClient()
  return render(<QueryClientProvider client={client}><MemoryRouter><Providers>{component}</Providers></MemoryRouter></QueryClientProvider>)
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})
describe('Job portal components', () => {
  it('passes trimmed search terms to the listing', () => {
    const onSearch = vi.fn()
    mount(<SearchBar onSearch={onSearch}/>)
    fireEvent.change(screen.getByLabelText('Job title, skill or company'), {target:{value:' React '}})
    fireEvent.click(screen.getByRole('button', {name:'Search jobs'}))
    expect(onSearch.mock.calls[0][0].toString()).toBe('q=React')
  })

  it('renders a job title, workplace mode, and salary from the job record', () => {
    const job = {id:'one',title:'Backend Engineer',company:{name:'Demo',color:'violet'},location:'London',
      minimum_salary:120000,maximum_salary:150000,currency:'USD',work_mode:'remote',employment_type:'full-time'}
    mount(<JobCard job={job}/>)
    expect(screen.getByRole('link', {name:'Backend Engineer'}).getAttribute('href')).toBe('/jobs/one')
    expect(screen.getByText('remote')).toBeTruthy()
    expect(screen.getByText(money(job))).toBeTruthy()
  })

  it('marks employer-hosted listings and does not invent a work mode', () => {
    const job = {id:'official',title:'Software Engineer',company:{name:'Example',color:'blue'},location:'Bengaluru',
      minimum_salary:null,maximum_salary:null,currency:'INR',work_mode:'not specified',employment_type:'not specified',
      external_apply_url:'https://careers.example.org/jobs/123'}
    mount(<JobCard job={job}/>)
    expect(screen.getByText('Official listing')).toBeTruthy()
    expect(screen.getByText('Work mode not specified')).toBeTruthy()
    expect(screen.getByText('Salary undisclosed')).toBeTruthy()
  })

  it('formats disclosed INR salaries with Indian compact units', () => {
    const job = {minimum_salary:1200000,maximum_salary:1600000,currency:'INR'}
    expect(money(job)).toContain('₹12L')
    expect(money(job)).toContain('₹16L')
  })

  it('surfaces loading and supports retrying errors', () => {
    const refetch = vi.fn()
    const view = mount(<DataState query={{isPending:true}}>{() => null}</DataState>)
    expect(screen.getByRole('status')).toBeTruthy()
    view.unmount()
    mount(<DataState query={{isError:true,refetch}}>{() => null}</DataState>)
    fireEvent.click(screen.getByRole('button',{name:'Try again'}))
    expect(refetch).toHaveBeenCalledOnce()
  })

  it('reveals an accessible back-to-top control after scrolling and respects reduced motion', () => {
    const scrollTo = vi.fn()
    vi.stubGlobal('scrollY', 0)
    vi.stubGlobal('scrollTo', scrollTo)
    vi.stubGlobal('matchMedia', () => ({ matches: true }))
    mount(<ScrollToTop/>)
    expect(document.querySelector('.scroll-to-top').tabIndex).toBe(-1)
    vi.stubGlobal('scrollY', 500)
    fireEvent.scroll(window)
    const button = screen.getByRole('button', { name: 'Scroll to top' })
    expect(button.tabIndex).toBe(0)
    fireEvent.click(button)
    expect(scrollTo).toHaveBeenCalledWith({ top: 0, behavior: 'auto' })
  })
})
