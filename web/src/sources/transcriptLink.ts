/** The address of a line in its transcript, and of one quote in that line when it is known. */
export function transcriptLink(sourceId: string, segmentId: string, statementId?: string | null): string {
  return `/sources/${sourceId}${statementId ? `?quote=${statementId}` : ''}#segment-${segmentId}`
}
