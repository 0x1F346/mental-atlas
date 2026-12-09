/**
 * Where the browser tests run: only ever a scratch stack.
 *
 * The specs sign in as the seed user and then delete journal entries and check-in
 * sources, overwrite the bad-day plan and write invented turns into the open
 * conversation. Against the development stack that would be the owner's own data, so
 * without a scratch stack's address the run is refused. `make e2e` starts one.
 */
export function target(env: Record<string, string | undefined>): string {
  const url = env.E2E_BASE_URL
  if (!url) {
    throw new Error(
      'The browser tests change and delete data, so they run only on a scratch stack. ' +
        'Use `make e2e`, which starts one beside the development stack and leaves that alone.',
    )
  }
  return url
}
