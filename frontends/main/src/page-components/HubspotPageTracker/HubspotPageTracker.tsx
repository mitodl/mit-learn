"use client"

import { useEffect, useRef } from "react"
import { usePathname } from "next/navigation"
import { useAppSearchParams } from "@/common/useAppSearchParams"
import { env } from "@/env"

/**
 * Reports client-side (App Router) navigations to HubSpot, which only sees
 * full page loads on its own. Per HubSpot's single-page-app guidance, each
 * route change pushes setPath then trackPageView.
 *
 * A page is its pathname plus the `page` param: paginated listings (Articles,
 * News, channel/topic pages and search results) show different results per
 * page, so paging counts as a new pageview. Other query params (search
 * filters, the search query itself) don't change which page the visitor is on.
 *
 * The first render is skipped: the HubSpot script sends the initial
 * pageview itself once it loads.
 */
let lastTrackedTitle = typeof document === "undefined" ? "" : document.title

const TITLE_WAIT_MS = 1000

const HubspotPageTracker = () => {
  const pathname = usePathname()
  const page = useAppSearchParams().get("page")
  const path = page ? `${pathname}?page=${encodeURIComponent(page)}` : pathname
  const previousPath = useRef(path)

  useEffect(() => {
    if (previousPath.current === path) return
    previousPath.current = path
    if (!env("NEXT_PUBLIC_HUBSPOT_PORTAL_ID")) return

    // On navigation Next blanks document.title and sets the new one shortly
    // after the route changes, and HubSpot reads the title when the pageview
    // is pushed. Wait for a new title, capped for pages sharing a title.
    let observer: MutationObserver | null = null
    let fallback: ReturnType<typeof setTimeout> | undefined
    let sent = false
    const titleReady = () =>
      document.title !== "" && document.title !== lastTrackedTitle
    const send = () => {
      if (sent) return
      sent = true
      observer?.disconnect()
      clearTimeout(fallback)
      lastTrackedTitle = document.title
      window._hsq = window._hsq || []
      window._hsq.push(["setPath", path])
      window._hsq.push(["trackPageView"])
    }
    if (titleReady()) {
      send()
      return
    }
    observer = new MutationObserver(() => {
      if (titleReady()) send()
    })
    observer.observe(document.head, {
      subtree: true,
      childList: true,
      characterData: true,
    })
    fallback = setTimeout(send, TITLE_WAIT_MS)
    return () => {
      observer?.disconnect()
      clearTimeout(fallback)
    }
  }, [path])

  return null
}

export default HubspotPageTracker
export { HubspotPageTracker }
