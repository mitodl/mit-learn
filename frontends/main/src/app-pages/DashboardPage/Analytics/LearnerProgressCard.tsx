"use client"

import React from "react"
import { RiArrowRightLine } from "@remixicon/react"
import { Link, Skeleton, styled, Typography } from "ol-components"
import type { ContractLearnersStatus } from "@/common/urls"
import { EmptyTableMessage, TableCard } from "@/components/B2BTable/B2BTable"
import { formatCount } from "./format"
import SectionError from "./SectionError"

/**
 * Learner counts by status for one contract. Contract-scoped only — there's no
 * org-wide equivalent, so `AnalyticsContent` renders this section only when a
 * contract is in view.
 *
 * The tiles count learners, from the same `/learners` request each tile's link
 * opens, so a tile always matches the learner directory it leads to. A
 * learner with modules in several statuses counts under each, as the note
 * under the tiles says. Not enrolled in any course sits in its own card: it
 * counts members with no course at all, while every other tile counts members
 * with at least one course in that state. `/learners` isn't k-anonymity-floored like every other
 * section on this page (waived per mitodl/ol-analytics-api#58), so nothing
 * here uses `SuppressibleValue`. It leaves out learners who haven't consented
 * to share their progress, except under Not enrolled in any course, which
 * counts members with no enrollment at all and so has no outcome to withhold.
 */

/** A tile's count; `inactive` is In progress narrowed to modules with no activity for 30+ days. */
type LearnerCountKey = ContractLearnersStatus | "all" | "inactive"

type Bucket = { label: string; key: LearnerCountKey }

const NOT_ENROLLED: Bucket = {
  label: "Not enrolled in any course",
  key: "not_enrolled_in_any",
}

/** "Completed" links to `passed`, which the learner directory's Status filter
 * folds together with `certified` (`STATUS_FILTER_COMPLETION_STATUS` in
 * `common/urls.ts`). */
const ENROLLED_BUCKETS: Bucket[] = [
  { label: "Not started", key: "not_started" },
  { label: "In progress", key: "in_progress" },
  { label: "Completed", key: "passed" },
  { label: "Inactive 30+ days", key: "inactive" },
]

const ENROLLED_LABEL = "Enrolled in at least one course"

/**
 * A grid so the two cards share a top edge and height while the group's label
 * and note sit outside its card. The column ratio keeps the solo tile about as
 * wide as each of the four beside it.
 */
const Layout = styled.div(({ theme }) => ({
  display: "grid",
  gridTemplateColumns: `1fr ${ENROLLED_BUCKETS.length}fr`,
  gridTemplateAreas: "'. label' 'solo group' '. note'",
  gap: "8px 16px",
  [theme.breakpoints.down("md")]: {
    gridTemplateColumns: "1fr",
    gridTemplateAreas: "'solo' 'label' 'group' 'note'",
  },
}))

const GroupLabel = styled(Typography)(({ theme }) => ({
  ...theme.typography.subtitle4,
  gridArea: "label",
  color: theme.custom.colors.silverGrayDark,
  textTransform: "uppercase",
  letterSpacing: "0.06em",
  [theme.breakpoints.down("md")]: {
    marginTop: "8px",
  },
})) as typeof Typography

const TileRow = styled.div<{ $area: "solo" | "group" }>(({ theme, $area }) => ({
  gridArea: $area,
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
  gridArea: "note",
  marginTop: "8px",
  display: "flex",
  flexWrap: "wrap",
  alignItems: "center",
  justifyContent: "space-between",
  gap: "8px 16px",
})

const Note = styled(Typography)(({ theme }) => ({
  ...theme.typography.body3,
  color: theme.custom.colors.silverGrayDark,
})) as typeof Typography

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

/** Shared by the loaded and loading states so the layout doesn't shift. */
const TileLayout: React.FC<{
  renderTile: (bucket: Bucket) => React.ReactNode
  allLearnersHref?: string
}> = ({ renderTile, allLearnersHref }) => {
  const labelId = React.useId()
  const noteId = React.useId()
  return (
    <Layout>
      <TileRow $area="solo">{renderTile(NOT_ENROLLED)}</TileRow>
      <GroupLabel id={labelId}>{ENROLLED_LABEL}</GroupLabel>
      <TileRow
        $area="group"
        role="group"
        aria-labelledby={labelId}
        aria-describedby={allLearnersHref ? noteId : undefined}
      >
        {ENROLLED_BUCKETS.map(renderTile)}
      </TileRow>
      {allLearnersHref ? (
        <NoteRow>
          <Note id={noteId}>A learner can appear in more than one tile.</Note>
          <ArrowLink href={allLearnersHref} color="red" size="small">
            View all learners <RiArrowRightLine aria-hidden="true" />
          </ArrowLink>
        </NoteRow>
      ) : null}
    </Layout>
  )
}

const LearnerProgressCard: React.FC<{
  /** Learners who shared their progress with at least one enrollment (`all`), or with one in each status; `not_enrolled_in_any` counts members with none. */
  learnerCounts: Record<LearnerCountKey, number>
  isLoading: boolean
  isError?: boolean
  learnersHref: (key: LearnerCountKey) => string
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
      <TileLayout
        renderTile={(bucket) => (
          <TileBox key={bucket.key}>
            <Skeleton width="80px" height="20px" />
            <Skeleton width="48px" height="36px" />
          </TileBox>
        )}
      />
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
    <TileLayout
      renderTile={(bucket) => (
        <Tile
          key={bucket.key}
          label={bucket.label}
          value={learnerCounts[bucket.key]}
          learnersHref={learnersHref(bucket.key)}
        />
      )}
      allLearnersHref={learnersHref("all")}
    />
  )
}

export default LearnerProgressCard
export type { LearnerCountKey }
