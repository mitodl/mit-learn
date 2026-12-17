"use client"

import React from "react"
import { Container, styled } from "ol-components"
import { SEARCH_VIDEOS } from "@/common/urls"
import { ResourceSummaryCard } from "@/page-components/SummaryCard/ResourceSummaryCard"
import SectionHeader from "./SectionHeader"
import useExploreResources from "./useExploreResources"
import { VIDEO_SLICES } from "./queryParams"

const Section = styled.section(({ theme }) => ({
  backgroundColor: theme.custom.colors.lightGray1,
  padding: "96px 0",
  [theme.breakpoints.down("md")]: {
    padding: "48px 0",
  },
}))

const Cards = styled.ul(({ theme }) => ({
  listStyle: "none",
  margin: "24px 0 0",
  padding: 0,
  display: "grid",
  gridTemplateColumns: "repeat(4, minmax(0, 1fr))",
  gap: "24px",
  // Cards in a row stretch to the tallest, so their details line up.
  "> li > *": { height: "100%" },
  [theme.breakpoints.down("lg")]: {
    gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
  },
  [theme.breakpoints.down("sm")]: {
    gridTemplateColumns: "minmax(0, 1fr)",
    gap: "16px",
  },
}))

const WATCH_COUNT = VIDEO_SLICES.watch[1] - VIDEO_SLICES.watch[0]

/** "Watch": four videos after the featured one. */
const WatchSection: React.FC = () => {
  const { watch, videosLoading } = useExploreResources()
  if (!videosLoading && watch.length === 0) return null
  return (
    <Section aria-labelledby="explore-watch-title">
      <Container>
        <SectionHeader
          id="explore-watch-title"
          title="Watch"
          subtitle="Lectures, demonstrations, and short videos from MIT."
          cta={{ label: "Browse videos", href: SEARCH_VIDEOS }}
        />
        <Cards>
          {(videosLoading ? Array(WATCH_COUNT).fill(null) : watch).map(
            (resource, i) => (
              <li key={resource?.id ?? i}>
                <ResourceSummaryCard
                  resource={resource}
                  isLoading={videosLoading}
                  layout="medium"
                  headingLevel={3}
                  hide={["price", "details"]}
                />
              </li>
            ),
          )}
        </Cards>
      </Container>
    </Section>
  )
}

export default WatchSection
