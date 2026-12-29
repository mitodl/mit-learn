import { renderHook } from "@testing-library/react"
import { redirectAuthToCurrent } from "./client-utils"
import {
  LOOP_WINDOW_MS,
  MAX_REDIRECTS,
  useRedirectToAuth,
} from "./useRedirectToAuth"

jest.mock("./client-utils", () => ({ redirectAuthToCurrent: jest.fn() }))
const mockedRedirect = jest.mocked(redirectAuthToCurrent)

/** Each call is a page load: sessionStorage carries over, component state doesn't. */
const loadPage = (isAuthenticated: boolean | undefined) => {
  const { result, unmount } = renderHook(() =>
    useRedirectToAuth({ isAuthenticated }),
  )
  const loginFailed = result.current
  unmount()
  return loginFailed
}

const redirectUntilLimit = () => {
  for (let i = 0; i < MAX_REDIRECTS; i++) {
    expect(loadPage(false)).toBe(false)
  }
  expect(mockedRedirect).toHaveBeenCalledTimes(MAX_REDIRECTS)
}

describe("useRedirectToAuth", () => {
  beforeEach(() => {
    sessionStorage.clear()
    jest.useFakeTimers()
  })
  afterEach(() => {
    jest.useRealTimers()
  })

  test("redirects an anonymous user, but not one who is signed in or unknown", () => {
    expect(loadPage(undefined)).toBe(false)
    expect(loadPage(true)).toBe(false)
    expect(mockedRedirect).not.toHaveBeenCalled()

    expect(loadPage(false)).toBe(false)
    expect(mockedRedirect).toHaveBeenCalledTimes(1)
  })

  test("reports a failed login instead of looping, and lets a reload try again", () => {
    redirectUntilLimit()

    expect(loadPage(false)).toBe(true)
    expect(mockedRedirect).toHaveBeenCalledTimes(MAX_REDIRECTS)

    expect(loadPage(false)).toBe(false)
    expect(mockedRedirect).toHaveBeenCalledTimes(MAX_REDIRECTS + 1)
  })

  test("stops reporting a failed login once the user is signed in", () => {
    redirectUntilLimit()
    const { result, rerender } = renderHook(useRedirectToAuth, {
      initialProps: { isAuthenticated: false },
    })
    expect(result.current).toBe(true)

    rerender({ isAuthenticated: true })
    expect(result.current).toBe(false)
  })

  test("redirects again after a login that worked", () => {
    redirectUntilLimit()
    loadPage(true)

    expect(loadPage(false)).toBe(false)
    expect(mockedRedirect).toHaveBeenCalledTimes(MAX_REDIRECTS + 1)
  })

  test("still redirects when storage is blocked", () => {
    const blocked = () => {
      throw new DOMException("Access is denied", "SecurityError")
    }
    const spies = [
      jest.spyOn(Storage.prototype, "getItem").mockImplementation(blocked),
      jest.spyOn(Storage.prototype, "setItem").mockImplementation(blocked),
    ]

    expect(loadPage(false)).toBe(false)
    expect(mockedRedirect).toHaveBeenCalledTimes(1)
    spies.forEach((spy) => spy.mockRestore())
  })

  test.each(["not json", "null", "{}"])(
    "still redirects when storage holds %s",
    (value) => {
      jest.spyOn(Storage.prototype, "getItem").mockReturnValueOnce(value)

      expect(loadPage(false)).toBe(false)
      expect(mockedRedirect).toHaveBeenCalledTimes(1)
    },
  )

  test("redirects again once the loop window has passed", () => {
    redirectUntilLimit()
    jest.advanceTimersByTime(LOOP_WINDOW_MS)

    expect(loadPage(false)).toBe(false)
    expect(mockedRedirect).toHaveBeenCalledTimes(MAX_REDIRECTS + 1)
  })
})
