"use client"

import React from "react"
import dynamic from "next/dynamic"
import AiRecommendationBotDrawer from "@/page-components/AiChat/AiRecommendationBotDrawer"
import HeroSection from "./HeroSection"
import OpenEducationStrip from "./OpenEducationStrip"
import TwoWaysSection from "./TwoWaysSection"
import EarnBanner from "./EarnBanner"

const LearningResourceDrawer = dynamic(
  () =>
    import("@/page-components/LearningResourceDrawer/LearningResourceDrawer"),
)

/**
 * The Learn page: free MIT courses, and how to study them. Behind
 * `home-page-redesign`, like the home page it links from.
 */
const LearnPage: React.FC = () => (
  <>
    <LearningResourceDrawer />
    <AiRecommendationBotDrawer />
    <HeroSection />
    <OpenEducationStrip />
    <TwoWaysSection />
    <EarnBanner />
  </>
)

export default LearnPage
