import { useSyncExternalStore } from 'react'

import { api, unwrap, type TherapyFlag } from '../api/client'

/** What can be flagged to bring to therapy. A line of a summary also names which line. */
export interface FlagTarget {
  kind: TherapyFlag['target_kind']
  id: string
  part?: number
}

// One list for the whole app: every flag control shows the same state, and the list
// is asked for once, by the first control that appears.
let flags: TherapyFlag[] | null = null
let loading: Promise<void> | null = null
const listeners = new Set<() => void>()

function set(next: TherapyFlag[] | null) {
  flags = next
  for (const listener of listeners) listener()
}

async function load() {
  try {
    const result = await api.GET('/api/v1/therapy/flags')
    set(Array.isArray(result.data?.flags) ? result.data.flags : [])
  } catch {
    set([])
  } finally {
    loading = null
  }
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  if (flags === null && loading === null) loading = load()
  return () => {
    listeners.delete(listener)
  }
}

/** Every open flag, or null while they are being read. */
export function useFlags(): TherapyFlag[] | null {
  return useSyncExternalStore(subscribe, () => flags)
}

export function flagOn(all: TherapyFlag[] | null, target: FlagTarget): TherapyFlag | undefined {
  return all?.find(
    (flag) => flag.target_kind === target.kind && flag.target_id === target.id && (flag.part ?? null) === (target.part ?? null),
  )
}

export async function addFlag(target: FlagTarget): Promise<void> {
  const made = unwrap(
    await api.PUT('/api/v1/therapy/flags', {
      body: { target_kind: target.kind, target_id: target.id, part: target.part ?? null },
    }),
  )
  set([...(flags ?? []).filter((flag) => flag.id !== made.id), made])
}

export async function removeFlag(id: string): Promise<void> {
  const result = await api.DELETE('/api/v1/therapy/flags/{flag_id}', { params: { path: { flag_id: id } } })
  if (!result.response.ok) throw new Error('Could not take the flag off.')
  set((flags ?? []).filter((flag) => flag.id !== id))
}

/** Read the list again, after something changed it elsewhere. */
export function refreshFlags(): Promise<void> {
  loading = load()
  return loading
}

/** Forget the list. For tests, which each start with their own. */
export function resetFlags() {
  flags = null
  loading = null
}
