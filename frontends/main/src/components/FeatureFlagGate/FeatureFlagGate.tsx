"use client"

import React from "react"
import { notFound } from "next/navigation"
import type { FeatureFlags } from "@/common/feature_flags"
import { useFeatureFlagsSettled } from "@/common/useFeatureFlagsSettled"
import { useFeatureFlag } from "@/common/useFeatureFlag"

/**
 * Renders nothing until feature flags settle, then its children if `flag` is
 * on and Learn's not-found content if it's off. It waits because once a page
 * throws `notFound()`, Next keeps showing the 404 even if the flag turns on.
 */
const FeatureFlagGate: React.FC<{
  flag: FeatureFlags
  children: React.ReactNode
}> = ({ flag, children }) => {
  const enabled = useFeatureFlag(flag)
  const flagsSettled = useFeatureFlagsSettled()

  if (!flagsSettled) return null
  if (!enabled) return notFound()
  return <>{children}</>
}

export default FeatureFlagGate
