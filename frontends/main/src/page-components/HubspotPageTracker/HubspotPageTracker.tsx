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
 * News) show different results per page, while other query params (search
 * filters) don't change which page the visitor is on.
 *
 * The first render is skipped: the HubSpot script sends the initial
 * pageview itself once it loads.
 */
const HubspotPageTracker = () => {
  const pathname = usePathname()
  const page = useAppSearchParams().get("page")
  const path = page ? `${pathname}?page=${encodeURIComponent(page)}` : pathname
  const previousPath = useRef(path)

  useEffect(() => {
    if (previousPath.current === path) return
    previousPath.current = path
    if (!env("NEXT_PUBLIC_HUBSPOT_PORTAL_ID")) return

    // Let Next update document.title for the new route before HubSpot reads it.
    const timeout = setTimeout(() => {
      window._hsq = window._hsq || []
      window._hsq.push(["setPath", path])
      window._hsq.push(["trackPageView"])
    }, 0)
    return () => clearTimeout(timeout)
  }, [path])

  return null
}

export default HubspotPageTracker
export { HubspotPageTracker }
