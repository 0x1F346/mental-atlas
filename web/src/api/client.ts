// The only way the web app talks to the API. Types come from the generated schema.
import createClient, { type Middleware } from 'openapi-fetch'

import { inApp } from '../native/app'
import { keeping } from '../native/keep'
import type { components, paths } from './generated/schema'

export type Schemas = components['schemas']
export type Me = Schemas['Me']
export type Source = Schemas['SourceOut']
export type Transcript = Schemas['TranscriptOut']
export type ModelChoices = Schemas['ModelChoices']
export type Trial = Schemas['TrialOut']
export type Comparison = Schemas['ComparisonOut']
export type Speaker = Schemas['SpeakerOut']
export type Segment = Schemas['SegmentOut']
export type Drawn = Schemas['DrawnOut']
export type SegmentDrawn = Schemas['SegmentDrawn']
export type ReviewWindow = Schemas['ReviewWindow']
export type ReviewConcept = Schemas['ReviewConceptOut']
export type ReviewRelationship = Schemas['ReviewRelationshipOut']
export type ReviewChange = Schemas['ReviewChangeOut']
export type ReviewStatement = Schemas['ReviewStatementOut']
export type ReviewDecision = Schemas['ReviewDecisionOut']
export type ReviewEnd = Schemas['ReviewEndOut']
export type ReviewQuote = Schemas['ReviewQuoteOut']
export type Missed = Schemas['MissedOut']
export type DecisionIn = Schemas['ReviewDecisionIn']
export type ReviewQueueItem = Schemas['ReviewQueueItem']
export type Job = Schemas['JobOut']
export type ItemEdit = Schemas['ItemEditOut']
export type ItemPath = Schemas['ItemPath']
export type ItemReason = NonNullable<Schemas['ItemEditIn']['reason']>
export type DeletedItem = Schemas['DeletedItemOut']
export type Settings = Schemas['SettingsOut']
export type QualityReport = Schemas['QualityReport']
export type QualityCounts = Schemas['QualityCounts']
export type Home = Schemas['HomeOut']
export type Greeting = Schemas['GreetingOut']
export type Noted = Schemas['NotedOut']
export type Pattern = Schemas['PatternOut']
export type PatternDetail = Schemas['PatternDetail']
export type Tension = Schemas['TensionOut']
export type BlindSpot = Schemas['BlindSpotOut']
export type UnsortedGroup = Schemas['UnsortedGroup']
export type UnsortedItem = Schemas['UnsortedItem']
export type NotedStatement = Schemas['NotedStatement']
export type Conversation = Schemas['ConversationDetail']
export type Turn = Schemas['TurnOut']
export type TurnEvent = Schemas['TurnEvent']
export type Plan = Schemas['SafetyPlanOut']
export type PlanSections = Schemas['PlanSections']
export type Contact = Schemas['Contact']
export type CheckIn = Schemas['CheckInOut']
export type CheckInList = Schemas['CheckInList']
export type JournalEntry = Schemas['EntryOut']
export type JournalEntrySummary = Schemas['EntrySummary']
export type JournalPrompt = Schemas['PromptOut']
export type Topics = Schemas['TopicsOut']
export type ExportRecord = Schemas['ExportOut']
export type ExportProfile = Schemas['ProfileOut']
export type Appointment = Schemas['AppointmentOut']
export type Question = Schemas['QuestionOut']
export type Homework = Schemas['HomeworkOut']
export type Substance = Schemas['SubstanceOut']
export type Regimen = Schemas['RegimenOut']
export type IntakeDay = Schemas['TodayOut']
export type LabResult = Schemas['LabOut']
export type DoseOffer = Schemas['DoseOffer']
export type MedicationHistory = Schemas['MedicationExport']
export type SignalSeries = Schemas['SeriesOut']
export type SignalPoint = Schemas['PointOut']
export type SignalImport = Schemas['SignalImportOut']
export type TimelineEntry = Schemas['TimelineEntry']
export type CalendarFeed = Schemas['FeedOut']
export type Practice = Schemas['PracticeOut']
export type CopingTool = Schemas['CopingTool']
export type Journey = Schemas['JourneyOut']
export type JourneyEntry = Schemas['JourneyEntryOut']
export type ChecklistItem = Schemas['ChecklistItem']
export type JourneyEdit = Schemas['JourneyEdit']
export type PracticeSession = Schemas['SessionOut']
export type Experiment = Schemas['ExperimentOut']
export type LibraryItem = Schemas['LibraryItemOut']
export type Highlight = Schemas['HighlightOut']
export type Recommendation = Schemas['RecommendationOut']
export type Watchable = Schemas['Watchable']
export type Watched = Schemas['WatchedOut']
export type Schedule = Schemas['ScheduleOut']
export type Insight = Schemas['InsightOut']
export type InsightParagraph = Schemas['InsightParagraph']
export type SummaryState = Schemas['SummaryState']
export type Brief = Schemas['BriefOut']
export type TherapyFlag = Schemas['FlagOut']
export type TopicPreference = NonNullable<Schemas['TopicIn']['preference']>

let csrfToken: string | null = null

export function setCsrfToken(token: string | null) {
  csrfToken = token
}

const csrf: Middleware = {
  onRequest({ request }) {
    if (csrfToken && !['GET', 'HEAD'].includes(request.method)) {
      request.headers.set('x-csrf-token', csrfToken)
    }
    return request
  },
}

/**
 * Where the API is. A browser is at the same address as the API. The phone app is told the
 * address once, reads it before anything else of the app is loaded, and starts again when it
 * is changed (D-181).
 */
const base = (inApp && keeping().address) || window.location.origin

/** The phone app sends its sign-in itself. No cookie goes with it. */
const appToken: Middleware = {
  onRequest({ request }) {
    const { token } = keeping()
    if (token) request.headers.set('authorization', `Bearer ${token}`)
    return request
  },
}

/** The whole address of a file. The phone app is given one that leads through the API. */
export function fileUrl(url: string): string {
  return new URL(url, base).href
}

export const api = createClient<paths>({
  baseUrl: base,
  credentials: inApp ? 'omit' : 'same-origin',
  fetch: (request) => globalThis.fetch(request),
})
api.use(csrf)
if (inApp) api.use(appToken)

export class ApiFailure extends Error {
  readonly code: string
  readonly sourceId: string | null
  readonly keys: string[]

  constructor(code: string, message: string, sourceId: string | null = null, keys: string[] = []) {
    super(message)
    this.code = code
    this.sourceId = sourceId
    this.keys = keys
  }
}

/** Unwrap an openapi-fetch result, turning the API's error shape into an exception. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.response.ok) return result.data as T
  const body = (result.error as Partial<Schemas['ErrorResponse']> | undefined)?.error
  throw new ApiFailure(
    body?.code ?? 'request_failed',
    body?.message ?? 'The request failed.',
    body?.source_id ?? null,
    body?.keys ?? [],
  )
}

/** Whether an atlas answers at this address, asked before the phone app keeps it (D-181). */
export async function answersAt(address: string): Promise<boolean> {
  try {
    const there = createClient<paths>({ baseUrl: address, credentials: 'omit' })
    const { data } = await there.GET('/api/v1/health', { cache: 'no-store', signal: AbortSignal.timeout(8000) })
    return data?.status === 'ok'
  } catch {
    return false
  }
}
