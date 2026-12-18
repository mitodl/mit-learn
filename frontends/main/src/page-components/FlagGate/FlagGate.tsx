"use client"

import React from "react"
import { notFound } from "next/navigation"
import { FeatureFlags } from "@/common/feature_flags"
import { useFeatureFlagsSettled } from "@/common/useFeatureFlagsSettled"
import { useFeatureFlag } from "@/common/useFeatureFlag"

type FlagGateProps = {
  flag: FeatureFlags
  children: React.ReactNode
}

/**
 * A page behind `flag`: nothing until PostHog's flags settle, then the page,
 * or a 404 when the flag is off.
 */
const FlagGate: React.FC<FlagGateProps> = ({ flag, children }) => {
  const enabled = useFeatureFlag(flag)
  const flagsSettled = useFeatureFlagsSettled()

  if (!flagsSettled) return null
  if (!enabled) return notFound()
  return <>{children}</>
}

export default FlagGate
