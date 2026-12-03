import React from "react"
import { act, render } from "@testing-library/react"
import { HubspotPageTracker } from "./HubspotPageTracker"

let mockPathname = "/a"
jest.mock("next/navigation", () => ({
  usePathname: () => mockPathname,
}))

describe("HubspotPageTracker", () => {
  beforeEach(() => {
    jest.useFakeTimers()
    window._hsq = []
    mockPathname = "/a"
    process.env.NEXT_PUBLIC_HUBSPOT_PORTAL_ID = "12345"
  })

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
    mockPathname = "/b"
    rerender(<HubspotPageTracker />)
    act(() => jest.runAllTimers())
    expect(window._hsq).toEqual([["setPath", "/b"], ["trackPageView"]])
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
