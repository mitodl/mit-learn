"use client"

import React from "react"
import dynamic from "next/dynamic"
import PersonalizeSection from "@/app-pages/HomePage/PersonalizeSection"
import BrowseTopicsSection from "@/app-pages/HomePage/BrowseTopicsSection"
import TestimonialsSection from "@/app-pages/HomePage/TestimonialsSection"
import HeroBanner from "./HeroBanner"
import OcwBanner from "./OcwBanner"
import StoriesEventsSection from "./StoriesEventsSection"

const LearningResourceDrawer = dynamic(
  () =>
    import("@/page-components/LearningResourceDrawer/LearningResourceDrawer"),
)

const VideoShortsSection = dynamic(
  () => import("@/app-pages/HomePage/VideoShortsSection"),
)

/**
 * The redesigned home page, behind `home-page-redesign`. The sections it
 * shares with the current page take a prop for what the redesign changes;
 * the rest are its own, in this folder.
 */
const HomePageRedesign: React.FC = () => (
  <>
    <LearningResourceDrawer />
    <HeroBanner />
    <OcwBanner />
    <PersonalizeSection redesign />
    <VideoShortsSection />
    <BrowseTopicsSection plain />
    <TestimonialsSection dark />
    <StoriesEventsSection />
  </>
)

export default HomePageRedesign
