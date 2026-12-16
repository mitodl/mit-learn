"use client"

import React from "react"
import { FeatureFlags } from "@/common/feature_flags"
import { useFeatureFlag } from "@/common/useFeatureFlag"
import HomePageLegacy from "./HomePageLegacy"
import HomePage from "@/app-pages/HomePage/HomePage"

/**
 * The redesigned home page when `home-page-redesign` is on, the legacy one
 * otherwise. The server renders with its own flag value, so the first render
 * matches what it prefetched.
 *
 * Here, not with the new page, so removing the legacy page is deleting this
 * folder and rendering `HomePage` in the route.
 */
const HomePageFlagGate: React.FC<{ heroImageIndex: number }> = ({
  heroImageIndex,
}) => {
  const redesign = useFeatureFlag(FeatureFlags.HomePageRedesign)
  return redesign ? (
    <HomePage />
  ) : (
    <HomePageLegacy heroImageIndex={heroImageIndex} />
  )
}

export default HomePageFlagGate
