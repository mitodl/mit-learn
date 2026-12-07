import React from "react"
import { act, render } from "@testing-library/react"
import { HubspotPageTracker } from "./HubspotPageTracker"

let mockPathname = "/a"
let mockSearch = ""
jest.mock("next/navigation", () => ({
  usePathname: () => mockPathname,
  useSearchParams: () => new URLSearchParams(mockSearch),
}))

describe("HubspotPageTracker", () => {
  beforeEach(() => {
    jest.useFakeTimers()
    window._hsq = []
    mockPathname = "/a"
    mockSearch = ""
    process.env.NEXT_PUBLIC_HUBSPOT_PORTAL_ID = "12345"
  })

  const changeTitle = (title: string) => {
    document.title = title
    // flush MutationObserver callbacks
    return act(async () => {})
  }

  afterEach(() => {
    jest.useRealTimers()
    delete window._hsq
    delete process.env.NEXT_PUBLIC_HUBSPOT_PORTAL_ID
  })

  test("does not track the initial load", () => {
    render(<HubspotPageTracker />)
    act(() => jest.runAllTimers())
    expect(window._hsq).toEqual([])
  })

  test("sets the path and tracks a pageview on route change", () => {
    const { rerender } = render(<HubspotPageTracker />)
    document.title = "A"
    mockPathname = "/b"
    rerender(<HubspotPageTracker />)
    act(() => jest.runAllTimers())
    expect(window._hsq).toEqual([["setPath", "/b"], ["trackPageView"]])
  })

  test("waits for the new document title before tracking", async () => {
    const { rerender } = render(<HubspotPageTracker />)
    document.title = ""
    mockPathname = "/c"
    rerender(<HubspotPageTracker />)
    expect(window._hsq).toEqual([])
    await changeTitle("C title")
    expect(window._hsq).toEqual([["setPath", "/c"], ["trackPageView"]])
  })

  test("tracks after a timeout when the title does not change", () => {
    const { rerender } = render(<HubspotPageTracker />)
    mockSearch = "page=2"
    document.title = ""
    rerender(<HubspotPageTracker />)
    expect(window._hsq).toEqual([])
    act(() => jest.advanceTimersByTime(1000))
    expect(window._hsq).toEqual([["setPath", "/a?page=2"], ["trackPageView"]])
  })

  test("tracks a page param change on the same path", () => {
    const { rerender } = render(<HubspotPageTracker />)
    mockSearch = "page=2"
    document.title = "Page 2"
    rerender(<HubspotPageTracker />)
    act(() => jest.runAllTimers())
    expect(window._hsq).toEqual([["setPath", "/a?page=2"], ["trackPageView"]])
  })

  test("ignores other query param changes", () => {
    const { rerender } = render(<HubspotPageTracker />)
    mockSearch = "q=physics"
    rerender(<HubspotPageTracker />)
    act(() => jest.runAllTimers())
    expect(window._hsq).toEqual([])
  })

  test("does nothing without a portal id", () => {
    delete process.env.NEXT_PUBLIC_HUBSPOT_PORTAL_ID
    const { rerender } = render(<HubspotPageTracker />)
    mockPathname = "/b"
    rerender(<HubspotPageTracker />)
    act(() => jest.runAllTimers())
    expect(window._hsq).toEqual([])
  })
})
