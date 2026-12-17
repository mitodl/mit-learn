"use client"

import React from "react"
import dynamic from "next/dynamic"
import { styled } from "ol-components"
import AiRecommendationBotDrawer from "@/page-components/AiChat/AiRecommendationBotDrawer"
import ExploreBanner from "./ExploreBanner"
import FeaturedSection from "./FeaturedSection"
import WatchSection from "./WatchSection"
import ListenSection from "./ListenSection"
import ReadSection from "./ReadSection"
import PlaySection from "./PlaySection"
import BottomBanners from "./BottomBanners"

/** White, over the site's gray; Watch and Read set their own backgrounds. */
const Page = styled.div(({ theme }) => ({
  backgroundColor: theme.custom.colors.white,
}))

const LearningResourceDrawer = dynamic(
  () =>
    import("@/page-components/LearningResourceDrawer/LearningResourceDrawer"),
)

/**
 * The Explore page: MIT's free learning materials (videos, podcasts and
 * readings) and its games.
 */
const ExplorePage: React.FC = () => (
  <Page>
    <LearningResourceDrawer />
    {/* The banner's AskTIM link opens it. */}
    <AiRecommendationBotDrawer />
    <ExploreBanner />
    <FeaturedSection />
    <WatchSection />
    <ListenSection />
    <ReadSection />
    <PlaySection />
    <BottomBanners />
  </Page>
)

export default ExplorePage
