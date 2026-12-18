import { useEffect, useState } from "react"
import { redirectAuthToCurrent } from "./client-utils"
import type { LoginUrlOpts } from "./urls"

const REDIRECTS_KEY = "auth-redirects"
/**
 * A login the gateway answers from its existing session returns in a second or
 * two. Someone typing a password takes longer than this, or comes back signed in.
 */
const LOOP_WINDOW_MS = 30 * 1000
/**
 * More than one, because `ReloadOnUserChange` can reload the page before a
 * redirect leaves it, and that redirect is still counted.
 */
const MAX_REDIRECTS = 2

/**
 * Times of the redirects still inside the loop window. Empty if storage is
 * blocked: those users can still log in, without the loop check.
 */
const getRecentRedirects = (): number[] => {
  try {
    const times: number[] = JSON.parse(
      sessionStorage.getItem(REDIRECTS_KEY) ?? "[]",
    )
    return times.filter((time) => Date.now() - time < LOOP_WINDOW_MS)
  } catch {
    return []
  }
}

const saveRedirects = (times: number[]) => {
  try {
    sessionStorage.setItem(REDIRECTS_KEY, JSON.stringify(times))
  } catch {
    // Storage is blocked or full.
  }
}

type RedirectToAuthOpts = Pick<LoginUrlOpts, "skipOnboarding"> & {
  /** Whether the user is signed in, or undefined while that isn't known. */
  isAuthenticated: boolean | undefined
}

/**
 * Send an anonymous user to log in and come back to the current page.
 *
 * Returns true if they keep coming back from doing that and are still anonymous,
 * e.g. because the gateway has a session for a user the backend refuses.
 * Redirecting again would loop, so the caller should show an error.
 */
const useRedirectToAuth = ({
  isAuthenticated,
  skipOnboarding,
}: RedirectToAuthOpts) => {
  const [loginFailed, setLoginFailed] = useState(false)

  useEffect(() => {
    if (isAuthenticated === undefined) return
    if (isAuthenticated) {
      saveRedirects([])
      return
    }
    const redirects = getRecentRedirects()
    if (redirects.length >= MAX_REDIRECTS) {
      // Cleared so that reloading the page tries again.
      saveRedirects([])
      setLoginFailed(true)
      return
    }
    saveRedirects([...redirects, Date.now()])
    redirectAuthToCurrent({ skipOnboarding })
  }, [isAuthenticated, skipOnboarding])

  // They may have logged in from another tab since.
  return loginFailed && !isAuthenticated
}

export { useRedirectToAuth, LOOP_WINDOW_MS, MAX_REDIRECTS }
