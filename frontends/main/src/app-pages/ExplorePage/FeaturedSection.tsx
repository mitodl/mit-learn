"use client"

import React from "react"
import { Container, styled } from "ol-components"
import { VisuallyHidden } from "@mitodl/smoot-design"
import { ResourceSummaryCard } from "@/page-components/SummaryCard/ResourceSummaryCard"
import EpisodeList from "./EpisodeList"
import useExploreResources from "./useExploreResources"

const Section = styled.section(({ theme }) => ({
  padding: "40px 0 80px",
  [theme.breakpoints.down("md")]: {
    padding: "32px 0 48px",
  },
}))

/** A large video beside a reading and three episodes, as Figma's 680 : 540. */
const Columns = styled.div(({ theme }) => ({
  display: "grid",
  gridTemplateColumns: "minmax(0, 680fr) minmax(0, 540fr)",
  gap: "56px",
  alignItems: "start",
  [theme.breakpoints.down("lg")]: {
    gap: "24px",
  },
  [theme.breakpoints.down("md")]: {
    gridTemplateColumns: "minmax(0, 1fr)",
  },
}))

const Side = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "36px",
  minWidth: 0,
})

/**
 * The newest video, reading and podcast episodes, at the top of the page,
 * just below the banner.
 */
const FeaturedSection: React.FC = () => {
  const { featured, videosLoading, documentsLoading, episodesLoading } =
    useExploreResources()
  return (
    <Section aria-labelledby="explore-featured-title">
      <Container>
        <VisuallyHidden as="h2" id="explore-featured-title">
          Featured
        </VisuallyHidden>
        <Columns>
          <ResourceSummaryCard
            resource={featured.video}
            isLoading={videosLoading}
            layout="large"
            headingLevel={3}
            hide={["price"]}
          />
          <Side>
            <ResourceSummaryCard
              resource={featured.reading}
              isLoading={documentsLoading}
              layout="medium"
              headingLevel={3}
              hide={["price"]}
            />
            <EpisodeList
              episodes={featured.episodes}
              isLoading={episodesLoading}
              count={3}
              variant="box"
            />
          </Side>
        </Columns>
      </Container>
    </Section>
  )
}

export default FeaturedSection
