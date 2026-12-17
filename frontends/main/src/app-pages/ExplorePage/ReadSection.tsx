"use client"

import React from "react"
import { Container, styled } from "ol-components"
import { ResourceSummaryCard } from "@/page-components/SummaryCard/ResourceSummaryCard"
import SectionHeader from "./SectionHeader"
import useExploreResources from "./useExploreResources"
import { DOCUMENT_SLICES } from "./queryParams"

const Section = styled.section(({ theme }) => ({
  backgroundColor: theme.custom.colors.darkGray2,
  padding: "80px 0 96px",
  [theme.breakpoints.down("md")]: {
    padding: "48px 0",
  },
}))

/** The rule between the header and the cards. */
const Divider = styled.hr(({ theme }) => ({
  margin: "40px 0",
  border: "none",
  borderTop: `1px solid ${theme.custom.colors.darkGray1}`,
  [theme.breakpoints.down("md")]: {
    margin: "24px 0",
  },
}))

/** One large reading beside two, as Figma's 680 : 572. */
const Top = styled.div(({ theme }) => ({
  display: "grid",
  gridTemplateColumns: "minmax(0, 680fr) minmax(0, 572fr)",
  gap: "24px",
  [theme.breakpoints.down("md")]: {
    gridTemplateColumns: "minmax(0, 1fr)",
  },
}))

const Side = styled.div({
  display: "grid",
  gridAutoRows: "1fr",
  gap: "24px",
  minWidth: 0,
  "> *": { height: "100%" },
})

const Bottom = styled.ul(({ theme }) => ({
  listStyle: "none",
  margin: "48px 0 0",
  padding: 0,
  display: "grid",
  gridTemplateColumns: "repeat(4, minmax(0, 1fr))",
  gap: "16px",
  "> li > *": { height: "100%" },
  [theme.breakpoints.down("lg")]: {
    gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
  },
  [theme.breakpoints.down("sm")]: {
    gridTemplateColumns: "minmax(0, 1fr)",
    marginTop: "24px",
  },
}))

const BOTTOM_COUNT =
  DOCUMENT_SLICES.readBottom[1] - DOCUMENT_SLICES.readBottom[0]

/**
 * "Read": lecture notes, textbooks, case studies and other readings, as
 * white cards on a dark section.
 */
const ReadSection: React.FC = () => {
  const { read, documentsLoading } = useExploreResources()
  const [first, second, third] = read.top
  if (!documentsLoading && !first) return null
  return (
    <Section aria-labelledby="explore-read-title">
      <Container>
        <SectionHeader
          id="explore-read-title"
          title="Read"
          subtitle="A fresh perspective, a few pages away."
          dark
        />
        <Divider />
        <Top>
          <ResourceSummaryCard
            resource={first}
            isLoading={documentsLoading}
            layout="large"
            headingLevel={3}
            hide={["price"]}
          />
          <Side>
            {[second, third].map((resource, i) =>
              documentsLoading || resource ? (
                <ResourceSummaryCard
                  key={resource?.id ?? i}
                  resource={resource}
                  isLoading={documentsLoading}
                  layout="medium"
                  headingLevel={3}
                  hide={["price", "details"]}
                />
              ) : null,
            )}
          </Side>
        </Top>
        {(documentsLoading || read.bottom.length > 0) && (
          <Bottom>
            {(documentsLoading
              ? Array(BOTTOM_COUNT).fill(null)
              : read.bottom
            ).map((resource, i) => (
              <li key={resource?.id ?? i}>
                <ResourceSummaryCard
                  resource={resource}
                  isLoading={documentsLoading}
                  layout="row-compact"
                  headingLevel={3}
                  hide={["visual", "price", "details"]}
                />
              </li>
            ))}
          </Bottom>
        )}
      </Container>
    </Section>
  )
}

export default ReadSection
