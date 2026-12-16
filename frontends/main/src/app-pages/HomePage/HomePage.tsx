"use client"

import React from "react"
import dynamic from "next/dynamic"
import AiRecommendationBotDrawer from "@/page-components/AiChat/AiRecommendationBotDrawer"
import PersonalizeSection from "./PersonalizeSection"
import BrowseTopicsSection from "./BrowseTopicsSection"
import TestimonialsSection from "./TestimonialsSection"
import HeroBanner from "./HeroBanner"
import OcwBanner from "./OcwBanner"
import StoriesEventsSection from "./StoriesEventsSection"

const LearningResourceDrawer = dynamic(
  () =>
    import("@/page-components/LearningResourceDrawer/LearningResourceDrawer"),
)

const VideoShortsSection = dynamic(() => import("./VideoShortsSection"))

/**
 * The home page, behind `home-page-redesign` until it replaces
 * `HomePageLegacy`. The sections the legacy page also renders live here and
 * take a prop for what this page changes.
 */
const HomePage: React.FC = () => (
  <>
    <LearningResourceDrawer />
    {/* The hero's AskTIM link opens it. */}
    <AiRecommendationBotDrawer />
    <HeroBanner />
    <OcwBanner />
    <PersonalizeSection redesign />
    <VideoShortsSection />
    <BrowseTopicsSection plain />
    <TestimonialsSection dark />
    <StoriesEventsSection />
  </>
)

export default HomePage
