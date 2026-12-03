"use client"

import { useEffect, useRef } from "react"
import { usePathname } from "next/navigation"
import { env } from "@/env"

declare global {
  interface Window {
    _hsq?: unknown[][]
  }
}

/**
 * Reports client-side (App Router) navigations to HubSpot, which only sees
 * full page loads on its own. Per HubSpot's single-page-app guidance, each
 * route change pushes setPath then trackPageView.
 *
 * The first render is skipped: the HubSpot script sends the initial
 * pageview itself once it loads.
 */
const HubspotPageTracker = () => {
  const pathname = usePathname()
  const previousPathname = useRef(pathname)

  useEffect(() => {
    if (previousPathname.current === pathname) return
    previousPathname.current = pathname
    if (!env("NEXT_PUBLIC_HUBSPOT_PORTAL_ID")) return

    // Let Next update document.title for the new route before HubSpot reads it.
    const timeout = setTimeout(() => {
      window._hsq = window._hsq || []
      window._hsq.push(["setPath", `${pathname}${window.location.search}`])
      window._hsq.push(["trackPageView"])
    }, 0)
    return () => clearTimeout(timeout)
  }, [pathname])

  return null
}

export default HubspotPageTracker
export { HubspotPageTracker }
