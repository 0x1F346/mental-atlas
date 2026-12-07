import { api, unwrap, type Contact, type Plan, type PlanSections } from '../api/client'

/** The plan with every section present, however little was stored. */
export interface FullPlan {
  what_helps: string[]
  what_to_avoid: string[]
  people: Contact[]
  professionals: Contact[]
  crisis_lines: Contact[]
}

export const CONTACT_SECTIONS = [
  { key: 'people', title: 'People I can reach', add: 'Add a person' },
  { key: 'professionals', title: 'Professionals', add: 'Add a professional' },
  { key: 'crisis_lines', title: 'Crisis and emergency lines', add: 'Add a line' },
] as const

export function fill(sections: PlanSections | undefined): FullPlan {
  return {
    what_helps: sections?.what_helps ?? [],
    what_to_avoid: sections?.what_to_avoid ?? [],
    people: sections?.people ?? [],
    professionals: sections?.professionals ?? [],
    crisis_lines: sections?.crisis_lines ?? [],
  }
}

export function isEmpty(plan: FullPlan): boolean {
  return Object.values(plan).every((section) => section.length === 0)
}

export async function readPlan(): Promise<Plan> {
  return unwrap(await api.GET('/api/v1/safety-plan'))
}
