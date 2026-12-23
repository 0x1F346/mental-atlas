import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'

import DoseOffers from './DoseOffers'
import ExportPage from './ExportPage'
import { dayStart, periodLine, scheduleLine, shiftDay, toDay } from './labels'
import MedicationPage from './MedicationPage'

afterEach(async () => {
  // Unmount first, and let a request already on its way finish against the stub:
  // nothing may reach the real network.
  cleanup()
  await new Promise((done) => setTimeout(done, 0))
  vi.unstubAllGlobals()
})

const TODAY = toDay(new Date())

const SUBSTANCE = { id: 'sub1', name: 'Inventol', kind: 'medication', form: '', notes: '' }

function regimen(id: string, more: object = {}) {
  return {
    id,
    substance_id: 'sub1',
    substance_name: 'Inventol',
    substance_kind: 'medication',
    dose_text: 'one tablet',
    schedule: { kind: 'daily', times: ['08:00'], weekdays: [] },
    started_on: '2027-02-01',
    ended_on: null,
    reason_text: '',
    prescriber: '',
    ...more,
  }
}

function slot(time: string, intake: object | null = null) {
  return { regimen_id: 'r1', substance_name: 'Inventol', dose_text: 'one tablet', time, due_at: `2027-03-01T${time}:00Z`, intake }
}

interface Sent {
  method: string
  path: string
  query: URLSearchParams
  body: unknown
}

interface Stub {
  substances?: unknown[]
  regimens?: unknown[]
  labs?: unknown[]
  slots?: unknown[]
  asNeeded?: unknown[]
}

/** Answer the page's lists, and keep every request. */
function stub({ substances = [SUBSTANCE], regimens = [], labs = [], slots = [], asNeeded = [] }: Stub = {}) {
  const sent: Sent[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const url = new URL(request.url)
      const path = url.pathname.replace('/api/v1', '')
      const json = { 'content-type': 'application/json' }
      const body = request.method === 'GET' || request.method === 'DELETE' ? null : await request.json()
      sent.push({ method: request.method, path, query: url.searchParams, body })
      if (request.method === 'DELETE') return new Response(null, { status: 204 })
      if (request.method !== 'GET') {
        const made = path === '/substances' ? { ...SUBSTANCE, id: 'sub-new' } : path === '/labs' ? { id: 'lab-new', upload: null } : { id: 'new' }
        return new Response(JSON.stringify(made), { status: request.method === 'POST' ? 201 : 200, headers: json })
      }
      const answer =
        path === '/substances'
          ? { substances }
          : path === '/regimens'
            ? { regimens }
            : path === '/labs'
              ? { results: labs }
              : { day: url.searchParams.get('day'), slots, as_needed: asNeeded }
      return new Response(JSON.stringify(answer), { status: 200, headers: json })
    }),
  )
  return sent
}

function showPage() {
  return render(
    <MemoryRouter>
      <MedicationPage />
    </MemoryRouter>,
  )
}

const changes = (sent: Sent[]) => sent.filter((request) => request.method !== 'GET')

test('a schedule and a period are worded plainly', () => {
  expect(scheduleLine({ kind: 'daily', times: ['08:00', '21:30'], weekdays: [] })).toBe('Every day at 08:00 and 21:30')
  expect(scheduleLine({ kind: 'weekly', times: ['09:00'], weekdays: [0, 3] })).toBe('Monday and Thursday at 09:00')
  expect(scheduleLine({ kind: 'as_needed', times: [], weekdays: [] })).toBe('As needed')
  expect(periodLine({ started_on: '2027-02-01', ended_on: null })).toMatch(/^Since .*1/)
  expect(periodLine({ started_on: '2027-02-01', ended_on: '2027-02-20' })).toMatch(/ to .*20/)
})

test('a day is this device’s own, and can be stepped', () => {
  expect(shiftDay('2027-03-01', -1)).toBe('2027-02-28')
  expect(shiftDay('2027-12-31', 1)).toBe('2028-01-01')
  expect(new Date(dayStart('2027-03-01')).getHours()).toBe(0)
  expect(toDay(new Date(dayStart('2027-03-01')))).toBe('2027-03-01')
})

test('today lists what is due, and a tap logs it', async () => {
  const sent = stub({ slots: [slot('08:00'), slot('21:30', { id: 'i1', regimen_id: 'r1', outcome: 'skipped', at: '2027-03-01T21:40:00Z', due_at: null, note: '' })] })
  showPage()
  const morning = await screen.findByRole('group', { name: 'Inventol at 08:00' })
  expect(sent.find((request) => request.path === '/intake/today')?.query.get('day')).toBe(TODAY)
  expect(within(morning).getByRole('button', { name: 'Taken' })).toHaveAttribute('aria-pressed', 'false')
  const evening = screen.getByRole('group', { name: 'Inventol at 21:30' })
  expect(within(evening).getByRole('button', { name: 'Skipped' })).toHaveAttribute('aria-pressed', 'true')

  fireEvent.click(within(morning).getByRole('button', { name: 'Taken' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(1))
  expect(changes(sent)[0]).toMatchObject({
    method: 'POST',
    path: '/intake',
    body: { regimen_id: 'r1', outcome: 'taken', due_at: '2027-03-01T08:00:00Z' },
  })

  // Pressing what is already chosen takes it back.
  fireEvent.click(within(screen.getByRole('group', { name: 'Inventol at 21:30' })).getByRole('button', { name: 'Skipped' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(2))
  expect(changes(sent)[1]).toMatchObject({ method: 'DELETE', path: '/intake/i1' })
})

test('a dose with nothing logged says nothing about being missed', async () => {
  stub({ slots: [slot('08:00')] })
  const { container } = showPage()
  await screen.findByRole('group', { name: 'Inventol at 08:00' })
  expect(container.textContent).not.toMatch(/missed|overdue|forgot|streak|in a row|%/i)
})

test('an earlier day can be opened and filled in', async () => {
  const sent = stub({ slots: [slot('08:00')] })
  showPage()
  await screen.findByRole('heading', { name: 'Today' })
  fireEvent.click(screen.getByRole('button', { name: 'Day before' }))
  await waitFor(() => expect(screen.queryByRole('heading', { name: 'Today' })).not.toBeInTheDocument())
  const asked = sent.filter((request) => request.path === '/intake/today').map((request) => request.query.get('day'))
  expect(asked).toContain(shiftDay(TODAY, -1))
  fireEvent.click(screen.getByRole('button', { name: 'Today' }))
  await screen.findByRole('heading', { name: 'Today' })
})

test('something taken as needed is logged with one tap', async () => {
  const sent = stub({ asNeeded: [{ regimen_id: 'r2', substance_name: 'Calmex', dose_text: 'one, when needed', intakes: [] }] })
  showPage()
  fireEvent.click(await screen.findByRole('button', { name: 'Took it now' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(1))
  expect(changes(sent)[0]?.body).toMatchObject({ regimen_id: 'r2', outcome: 'taken' })
  expect((changes(sent)[0]?.body as { due_at?: string }).due_at).toBeUndefined()
})

test('adding something new makes the substance and its regimen, with the dose as typed', async () => {
  const sent = stub({ substances: [] })
  showPage()
  const form = await screen.findByRole('form', { name: 'Add something you take' })
  fireEvent.change(within(form).getByLabelText('Name'), { target: { value: 'Newol' } })
  fireEvent.change(within(form).getByLabelText('Kind'), { target: { value: 'supplement' } })
  fireEvent.change(within(form).getByLabelText('Dose, in your own words'), { target: { value: ' ½ tablet ' } })
  fireEvent.click(within(form).getByRole('button', { name: 'Add a time' }))
  fireEvent.change(within(form).getByLabelText('Time 2'), { target: { value: '21:30' } })
  fireEvent.click(within(form).getByRole('button', { name: 'Add to the list' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(2))
  expect(changes(sent)[0]).toMatchObject({ path: '/substances', body: { name: 'Newol', kind: 'supplement' } })
  expect(changes(sent)[1]).toMatchObject({
    path: '/regimens',
    body: { substance_id: 'sub-new', dose_text: ' ½ tablet ', schedule: { kind: 'daily', times: ['08:00', '21:30'] }, started_on: TODAY },
  })
})

test('a second try after the dose was refused does not make the name again', async () => {
  const sent = stub({ substances: [] })
  // The first regimen is refused, after its substance was made.
  const answer = globalThis.fetch
  let refused = false
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const first = !refused && request.method === 'POST' && new URL(request.url).pathname.endsWith('/regimens')
      if (!first) return answer(request)
      refused = true
      await answer(request.clone())
      const body = { error: { code: 'schedule_invalid', message: 'Give a time of day.' } }
      return new Response(JSON.stringify(body), { status: 422, headers: { 'content-type': 'application/json' } })
    }),
  )
  showPage()
  const form = await screen.findByRole('form', { name: 'Add something you take' })
  // The stub answers with this name, as the server answers with the name that was typed.
  fireEvent.change(within(form).getByLabelText('Name'), { target: { value: SUBSTANCE.name } })
  fireEvent.change(within(form).getByLabelText('Dose, in your own words'), { target: { value: 'one' } })
  fireEvent.click(within(form).getByRole('button', { name: 'Add to the list' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Give a time of day.')

  fireEvent.click(within(form).getByRole('button', { name: 'Add to the list' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(3))
  expect(changes(sent).map((request) => request.path)).toEqual(['/substances', '/regimens', '/regimens'])
  expect(changes(sent)[2]).toMatchObject({ body: { substance_id: 'sub-new' } })
})

test('a name already on the list is used again, and weekly needs a day', async () => {
  const sent = stub()
  showPage()
  const form = await screen.findByRole('form', { name: 'Add something you take' })
  fireEvent.change(within(form).getByLabelText('Name'), { target: { value: 'inventol' } })
  expect(within(form).queryByLabelText('Kind')).not.toBeInTheDocument()
  fireEvent.change(within(form).getByLabelText('Dose, in your own words'), { target: { value: 'two' } })
  fireEvent.change(within(form).getByLabelText('How often'), { target: { value: 'weekly' } })
  expect(within(form).getByRole('button', { name: 'Add to the list' })).toBeDisabled()
  fireEvent.click(within(form).getByLabelText('Thursday'))
  fireEvent.click(within(form).getByRole('button', { name: 'Add to the list' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(1))
  expect(changes(sent)[0]).toMatchObject({
    path: '/regimens',
    body: { substance_id: 'sub1', schedule: { kind: 'weekly', weekdays: [3] } },
  })
})

test('a change of dose replaces the regimen, and ending one keeps it', async () => {
  const sent = stub({ regimens: [regimen('r1'), regimen('r0', { dose_text: 'half a tablet', ended_on: '2027-01-31', started_on: '2027-01-01' })] })
  showPage()
  const running = await screen.findByRole('list', { name: 'What you take now' })
  expect(within(running).getAllByRole('listitem')).toHaveLength(1)
  expect(screen.getByText('Earlier (1)')).toBeInTheDocument()

  fireEvent.click(within(running).getByRole('button', { name: 'Change the dose' }))
  const change = screen.getByRole('form', { name: 'Change the dose of Inventol' })
  fireEvent.change(within(change).getByLabelText('New dose, in your own words'), { target: { value: 'two tablets' } })
  fireEvent.click(within(change).getByRole('button', { name: 'Save the change' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(1))
  expect(changes(sent)[0]).toMatchObject({ method: 'POST', path: '/regimens', body: { dose_text: 'two tablets', replaces: 'r1', started_on: TODAY } })

  fireEvent.click(within(await screen.findByRole('list', { name: 'What you take now' })).getByRole('button', { name: 'End' }))
  fireEvent.click(within(screen.getByRole('form', { name: 'End Inventol' })).getByRole('button', { name: 'End it' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(2))
  expect(changes(sent)[1]).toMatchObject({ method: 'PATCH', path: '/regimens/r1', body: { ended_on: TODAY } })
})

test('removing a regimen asks first', async () => {
  const sent = stub({ regimens: [regimen('r1')] })
  const confirm = vi.fn(() => false)
  vi.stubGlobal('confirm', confirm)
  showPage()
  const running = await screen.findByRole('list', { name: 'What you take now' })
  fireEvent.click(within(running).getByRole('button', { name: 'Remove' }))
  expect(confirm).toHaveBeenCalledOnce()
  expect(changes(sent)).toHaveLength(0)
  confirm.mockReturnValue(true)
  fireEvent.click(within(running).getByRole('button', { name: 'Remove' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(1))
  expect(changes(sent)[0]).toMatchObject({ method: 'DELETE', path: '/regimens/r1' })
})

test('a lab result is shown as typed and one can be added', async () => {
  const sent = stub({
    labs: [{ id: 'l1', at: '2027-02-05T09:00:00Z', name: 'Invented level', value: '4,2', unit: 'u/l', range_text: '3 to 5', file_url: 'https://files.example/l1', file_mime: 'application/pdf' }],
  })
  showPage()
  const results = await screen.findByRole('list', { name: 'Lab results' })
  expect(results).toHaveTextContent('Invented level')
  expect(results).toHaveTextContent('4,2 u/l')
  expect(results).toHaveTextContent('Range as printed: 3 to 5')
  expect(within(results).getByRole('link', { name: 'Open the file' })).toHaveAttribute('href', 'https://files.example/l1')
  const form = screen.getByRole('form', { name: 'Add a lab result' })
  fireEvent.change(within(form).getByLabelText('What was measured'), { target: { value: 'Another level' } })
  fireEvent.change(within(form).getByLabelText('Value'), { target: { value: '<0.5' } })
  fireEvent.click(within(form).getByRole('button', { name: 'Keep this result' }))
  await waitFor(() => expect(changes(sent)).toHaveLength(1))
  expect(changes(sent)[0]).toMatchObject({ path: '/labs', body: { name: 'Another level', value: '<0.5', content_type: null } })
})

// --- A dose told to Ljós (M21-T3) ---

function stubTold(offers: unknown[], slots: unknown[] = []) {
  const sent: Sent[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const url = new URL(request.url)
      const path = url.pathname.replace('/api/v1', '')
      const body = request.method === 'GET' ? null : await request.json()
      sent.push({ method: request.method, path, query: url.searchParams, body })
      const answer = path === '/intake/told' ? { offers } : path === '/intake/today' ? { day: TODAY, slots, as_needed: [] } : { id: 'i-new' }
      return new Response(JSON.stringify(answer), { status: path === '/intake' ? 201 : 200, headers: { 'content-type': 'application/json' } })
    }),
  )
  return sent
}

const OFFER = { regimen_id: 'r1', substance_name: 'Inventol', dose_text: 'one tablet', outcome: 'taken' }

function showOffers(said: string) {
  render(
    <MemoryRouter>
      <DoseOffers said={said} />
    </MemoryRouter>,
  )
}

test('a dose told to Ljós is offered, and written only on the tap', async () => {
  const sent = stubTold([OFFER], [slot('08:00')])
  showOffers('I took my Inventol.')
  const offered = await screen.findByRole('list', { name: 'Log a dose' })
  expect(offered).toHaveTextContent('Log it? Inventol, one tablet: taken')
  expect(sent.map((request) => request.path)).toEqual(['/intake/told'])
  expect(sent[0]?.body).toEqual({ text: 'I took my Inventol.' })

  fireEvent.click(screen.getByRole('button', { name: 'Log Inventol as taken' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Logged: Inventol.')
  const logged = sent.find((request) => request.path === '/intake')
  // It answers the open dose of today.
  expect(logged?.body).toMatchObject({ regimen_id: 'r1', outcome: 'taken', due_at: '2027-03-01T08:00:00Z' })
  expect(screen.queryByRole('list', { name: 'Log a dose' })).not.toBeInTheDocument()
})

test('“No” writes nothing, and a message with no dose shows nothing', async () => {
  const sent = stubTold([{ ...OFFER, outcome: 'skipped' }])
  showOffers('I skipped the Inventol.')
  fireEvent.click(await screen.findByRole('button', { name: 'Do not log Inventol' }))
  await waitFor(() => expect(screen.queryByRole('list', { name: 'Log a dose' })).not.toBeInTheDocument())
  expect(sent.filter((request) => request.path === '/intake')).toHaveLength(0)
  cleanup()

  stubTold([])
  const { container } = render(
    <MemoryRouter>
      <DoseOffers said="An invented line." />
    </MemoryRouter>,
  )
  await new Promise((done) => setTimeout(done, 0))
  expect(container).toBeEmptyDOMElement()
})

// --- For the prescriber (M21-T4) ---

test('the history shows counts as logged, the dose as typed, and no rate', async () => {
  const asked: URLSearchParams[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const url = new URL(request.url)
      asked.push(url.searchParams)
      const body = {
        period_from: url.searchParams.get('period_from'),
        period_to: url.searchParams.get('period_to'),
        regimens: [
          {
            substance_name: 'Inventol',
            substance_kind: 'medication',
            form: 'tablet',
            dose_text: ' ½ tablet ',
            schedule: { kind: 'daily', times: ['08:00'], weekdays: [] },
            started_on: '2027-02-01',
            ended_on: null,
            reason_text: 'An invented reason',
            prescriber: 'Dr Example',
            scheduled: 30,
            taken: 21,
            skipped: 2,
            late: 3,
            nothing_logged: 4,
          },
        ],
        check_ins: [{ at: '2027-03-01T12:00:00Z', mood: 2, energy: 3, sleep_hours: 6.5, sleep_quality: null }],
      }
      return new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
    }),
  )
  const print = vi.fn()
  vi.stubGlobal('print', print)
  const { container } = render(
    <MemoryRouter>
      <ExportPage />
    </MemoryRouter>,
  )
  const rows = await screen.findByRole('list', { name: 'Regimens in this period' })
  expect(asked[0]?.get('period_to')).toBe(TODAY)
  expect(asked[0]?.get('period_from')).toBe(shiftDay(TODAY, -29))
  expect(asked[0]?.get('utc_offset_minutes')).toBe(String(-new Date().getTimezoneOffset()))
  expect(rows).toHaveTextContent('½ tablet')
  expect(rows).toHaveTextContent('Medication, tablet · Every day at 08:00')
  expect(rows).toHaveTextContent('Prescribed by Dr Example')
  expect(within(rows).getByText('Nothing logged').nextElementSibling).toHaveTextContent('4')
  expect(within(rows).getByText('Logged as taken').nextElementSibling).toHaveTextContent('21')
  expect(container.textContent).not.toMatch(/%|missed|adherence|compliance/i)
  const table = screen.getByRole('table')
  expect(within(table).getAllByRole('row')).toHaveLength(2)
  expect(within(table).getByRole('cell', { name: '6.5' })).toBeInTheDocument()

  fireEvent.click(screen.getByRole('button', { name: 'Print or save as PDF' }))
  expect(print).toHaveBeenCalledOnce()

  fireEvent.change(screen.getByLabelText('From'), { target: { value: '2027-01-01' } })
  await waitFor(() => expect(asked.at(-1)?.get('period_from')).toBe('2027-01-01'))
})
