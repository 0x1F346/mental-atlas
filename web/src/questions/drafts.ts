/** Answers begun and not sent, by question, so that looking at the rune a question is
 * about does not lose them. Kept while the app is open, and nowhere else. */
export const drafts = new Map<string, string>()
