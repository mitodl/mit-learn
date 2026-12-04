"use client"

import React from "react"
import { FeatureFlags } from "@/common/feature_flags"
import { useFeatureFlag } from "@/common/useFeatureFlag"
import HomePage from "./HomePage"
import HomePageRedesign from "@/app-pages/HomePageRedesign/HomePageRedesign"

/**
 * The redesigned home page when `home-page-redesign` is on, the current one
 * otherwise. The server renders with its own flag value, so the first render
 * matches what it prefetched.
 *
 * Once the redesign ships, this and the old `HomePage` go away.
 */
const HomePageFlagGate: React.FC<{ heroImageIndex: number }> = ({
  heroImageIndex,
}) => {
  const redesign = useFeatureFlag(FeatureFlags.HomePageRedesign)
  return redesign ? (
    <HomePageRedesign />
  ) : (
    <HomePage heroImageIndex={heroImageIndex} />
  )
}

export default HomePageFlagGate
