"use client"

import React from "react"
import { RiArrowRightLine } from "@remixicon/react"
import { Link, Skeleton, styled, Typography } from "ol-components"
import type { ContractLearnersView } from "@/common/urls"
import { EmptyTableMessage, TableCard } from "@/components/B2BTable/B2BTable"
import { formatCount } from "./format"
import SectionError from "./SectionError"

/**
 * Learner counts across every course for one contract. Contract-scoped only —
 * there's no org-wide equivalent, so `AnalyticsContent` renders this section
 * only when a contract is in view.
 *
 * The tiles count learners, from the same `/learners` request each tile's link
 * opens, so a tile always matches the learner directory it leads to. No
 * learner can be in two tiles. `/learners` isn't k-anonymity-floored like
 * every other section on this page (waived per mitodl/ol-analytics-api#58), so
 * nothing here uses `SuppressibleValue`. It leaves out learners who haven't
 * consented to share their progress, except under Not enrolled in any course,
 * which counts members with no enrollment at all and so has no outcome to
 * withhold.
 */

const BUCKETS = [
  { label: "Not enrolled in any course", view: "not_enrolled_in_any" },
  { label: "Completed all courses", view: "completed_in_all" },
  { label: "Not active in any course", view: "inactive_in_all" },
] as const satisfies readonly {
  label: string
  view: ContractLearnersView
}[]

const Root = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "16px",
})

const TileRow = styled.div(({ theme }) => ({
  display: "flex",
  border: `1px solid ${theme.custom.colors.lightGray2}`,
  borderRadius: "8px",
  overflow: "hidden",
  [theme.breakpoints.down("md")]: {
    flexDirection: "column",
  },
}))

const TileBox = styled.div(({ theme }) => ({
  flex: 1,
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "8px",
  padding: "20px 24px",
  backgroundColor: theme.custom.colors.white,
  borderLeft: `1px solid ${theme.custom.colors.lightGray2}`,
  transition: "background-color 150ms ease",
  "&:first-of-type": {
    borderLeft: "none",
  },
  [theme.breakpoints.down("md")]: {
    borderLeft: "none",
    borderTop: `1px solid ${theme.custom.colors.lightGray2}`,
    "&:first-of-type": {
      borderTop: "none",
    },
  },
  "&:hover, &:focus-within": {
    backgroundColor: theme.custom.colors.lightGray1,
    "& a": {
      opacity: 1,
    },
  },
}))

const ArrowLink = styled(Link)({
  display: "inline-flex",
  alignItems: "center",
  gap: "4px",
  "& svg": {
    width: "14px",
    height: "14px",
  },
})

const TileLink = styled(ArrowLink)({
  transition: "opacity 150ms ease",
  // Hidden until hover/focus only on pointers that can actually hover — on a
  // touch device this stays visible, since there is no hover state to reveal
  // it and no other way to discover the tile's only control.
  "@media (hover: hover)": {
    opacity: 0,
  },
})

const TileLabel = styled(Typography)(({ theme }) => ({
  ...theme.typography.subtitle1,
  color: theme.custom.colors.silverGrayDark,
})) as typeof Typography

const TileValue = styled(Typography)(({ theme }) => ({
  ...theme.typography.h3,
  color: theme.custom.colors.darkGray2,
  fontVariantNumeric: "tabular-nums",
})) as typeof Typography

const NoteRow = styled.div({
  display: "flex",
  flexWrap: "wrap",
  alignItems: "center",
  justifyContent: "space-between",
  gap: "8px 16px",
})

const DEFINITIONS = [
  { term: "Completed:", definition: "Passed every course that has started" },
  {
    term: "Not active:",
    definition:
      "No activity for 30+ days in every course they've started but not finished",
  },
]

/** Laid out like the Learners page grid's legend. */
const Definitions = styled.dl(({ theme }) => ({
  display: "flex",
  flexWrap: "wrap",
  gap: "8px 20px",
  margin: 0,
  ...theme.typography.body3,
  color: theme.custom.colors.silverGrayDark,
  "& div": { display: "flex", gap: "6px" },
  "& dt": {
    fontWeight: theme.typography.fontWeightMedium,
    color: theme.custom.colors.darkGray2,
  },
  "& dd": { margin: 0 },
}))

const Tile: React.FC<{
  label: string
  value: number
  learnersHref: string
}> = ({ label, value, learnersHref }) => (
  <TileBox role="group" aria-label={label}>
    <TileLabel>{label}</TileLabel>
    <TileValue>{formatCount(value)}</TileValue>
    <TileLink
      href={learnersHref}
      color="red"
      size="small"
      aria-label={`View learners (${label})`}
    >
      View learners <RiArrowRightLine aria-hidden="true" />
    </TileLink>
  </TileBox>
)

const LearnerProgressCard: React.FC<{
  /** Learners who shared their progress with at least one enrollment (`all`), or in each view; `not_enrolled_in_any` counts members with none. */
  learnerCounts: Record<ContractLearnersView | "all", number>
  isLoading: boolean
  isError?: boolean
  learnersHref: (view?: ContractLearnersView) => string
}> = ({ learnerCounts, isLoading, isError, learnersHref }) => {
  if (isError) {
    return (
      <TableCard>
        <SectionError />
      </TableCard>
    )
  }

  if (isLoading) {
    return (
      <TileRow>
        {BUCKETS.map((bucket) => (
          <TileBox key={bucket.view}>
            <Skeleton width="80px" height="20px" />
            <Skeleton width="48px" height="36px" />
          </TileBox>
        ))}
      </TileRow>
    )
  }

  if (!learnerCounts.all && !learnerCounts.not_enrolled_in_any) {
    return (
      <TableCard>
        <EmptyTableMessage>No learner activity recorded yet.</EmptyTableMessage>
      </TableCard>
    )
  }

  return (
    <Root>
      <TileRow>
        {BUCKETS.map((bucket) => (
          <Tile
            key={bucket.view}
            label={bucket.label}
            value={learnerCounts[bucket.view]}
            learnersHref={learnersHref(bucket.view)}
          />
        ))}
      </TileRow>
      <NoteRow>
        <Definitions>
          {DEFINITIONS.map(({ term, definition }) => (
            <div key={term}>
              <dt>{term}</dt>
              <dd>{definition}</dd>
            </div>
          ))}
        </Definitions>
        <ArrowLink href={learnersHref()} color="red" size="small">
          View all learners <RiArrowRightLine aria-hidden="true" />
        </ArrowLink>
      </NoteRow>
    </Root>
  )
}

export default LearnerProgressCard
