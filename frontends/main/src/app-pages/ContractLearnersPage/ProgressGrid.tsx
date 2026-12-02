"use client"

import React, { useEffect, useMemo, useRef, useState } from "react"
import type { UseQueryResult } from "@tanstack/react-query"
import {
  RiAwardLine,
  RiCheckLine,
  RiErrorWarningLine,
  RiProgress4Line,
  RiQuestionLine,
  RiSubtractLine,
  RiUserLine,
} from "@remixicon/react"
import {
  alpha,
  Pagination,
  Skeleton,
  styled,
  Tooltip,
  Typography,
} from "ol-components"
import { Alert, Button, VisuallyHidden } from "@mitodl/smoot-design"
import { formatDate, initials } from "ol-utilities"
import {
  analyticsContractQueries,
  type Course,
  type LearnerEnrollment,
  type LearnersParams,
  type LearnersResponse,
  type LearnerWithEnrollments,
} from "api/analytics-hooks/organizations"
import {
  buildCsvRow,
  EmptyTableMessage,
  TableBody,
  TableCard,
  TableFooter,
  TableFootnote,
} from "@/components/B2BTable/B2BTable"
import { LearnerSummaryPanel } from "./LearnerSummaryPanel"
import {
  contentProgressPercent,
  DISPLAY_STATUS_LABEL,
  getDisplayStatus,
  type DisplayStatus,
} from "./statusDisplay"
import { ContentProgress } from "./ContentProgress"

const PAGE_SIZE = 25

type GridFilters = Omit<LearnersParams, "limit" | "offset">

/** The page owns this query and passes its result in as `query`. */
const gridLearnersQuery = (
  orgUuid: string,
  contractId: number,
  filters: GridFilters,
  page: number,
  pageSize = PAGE_SIZE,
) =>
  analyticsContractQueries.learners(orgUuid, contractId, {
    ...filters,
    limit: pageSize,
    offset: (page - 1) * pageSize,
  })

/** Every course, or only the selected ones. */
const gridColumns = (courses: Course[], courseIds: string[]) =>
  courseIds.length
    ? courses.filter((course) => courseIds.includes(course.course_readable_id))
    : courses

const LEARNER_COLUMN_WIDTH = 280
const MODULE_COLUMN_WIDTH = 160
/** Columns grow into spare width up to this, so a contract with few modules doesn't leave the card mostly empty. */
const MODULE_COLUMN_MAX_WIDTH = 360
/** From this cell width, a cell lays out in one line and shows its status label. */
const WIDE_CELL = "@container (min-width: 300px)"

type MarkTone = "green" | "blue" | "gray"

const STATUS_SYMBOL: Record<
  DisplayStatus,
  { Icon: React.ElementType; tone: MarkTone }
> = {
  completed: { Icon: RiCheckLine, tone: "green" },
  certificate: { Icon: RiAwardLine, tone: "green" },
  "in-progress": { Icon: RiProgress4Line, tone: "blue" },
  "not-started": { Icon: RiSubtractLine, tone: "gray" },
  unknown: { Icon: RiQuestionLine, tone: "gray" },
}

const INACTIVE_LABEL = "Inactive 30+ days"

/** The API also flags every Not started module; only inactivity gets a mark. */
const isInactive = (enrollment: LearnerEnrollment, status: DisplayStatus) =>
  !!enrollment.needs_attention && status !== "not-started"

const LEGEND_STATUSES: DisplayStatus[] = [
  "completed",
  "certificate",
  "in-progress",
  "not-started",
  "unknown",
]

const Avatar = styled.div(({ theme }) => ({
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  width: "32px",
  height: "32px",
  flexShrink: 0,
  borderRadius: "4px",
  backgroundColor: theme.custom.colors.lightGray2,
  color: theme.custom.colors.darkGray2,
  ...theme.typography.subtitle3,
}))

const ScrollRegion = styled.div({
  position: "relative",
  overflowX: "auto",
})

const Grid = styled.div({
  display: "flex",
  flexDirection: "column",
})

const GridRow = styled.div(({ theme }) => ({
  display: "flex",
  alignItems: "stretch",
  borderBottom: `1px solid ${theme.custom.colors.silverGrayLight}`,
  "&:last-child": { borderBottom: "none" },
}))

const HeaderRow = styled(GridRow)(({ theme }) => ({
  borderBottom: `1px solid ${theme.custom.colors.silverGrayDark}`,
  alignItems: "flex-end",
}))

const cellStyles = {
  padding: "14px 8px",
  boxSizing: "border-box",
  flex: "none",
} as const

const LearnerCell = styled("div", {
  shouldForwardProp: (prop) => prop !== "$scrolled",
})<{ $scrolled: boolean }>(({ $scrolled, theme }) => ({
  ...cellStyles,
  width: `${LEARNER_COLUMN_WIDTH}px`,
  position: "sticky",
  left: 0,
  zIndex: 1,
  display: "flex",
  alignItems: "center",
  gap: "12px",
  backgroundColor: theme.custom.colors.white,
  borderRight: `1px solid ${theme.custom.colors.lightGray2}`,
  boxShadow: $scrolled
    ? `4px 0 6px -3px ${alpha(theme.custom.colors.darkGray2, 0.18)}`
    : "none",
}))

const ModuleCell = styled.div(({ theme }) => ({
  ...cellStyles,
  paddingLeft: "20px",
  flex: `1 0 ${MODULE_COLUMN_WIDTH}px`,
  maxWidth: `${MODULE_COLUMN_MAX_WIDTH}px`,
  containerType: "inline-size",
  ...theme.typography.body2,
  color: theme.custom.colors.black,
}))

const HeaderLearnerCell = styled(LearnerCell)(({ theme }) => ({
  alignSelf: "stretch",
  alignItems: "flex-end",
  ...theme.typography.subtitle2,
  color: theme.custom.colors.black,
}))

const HeaderModuleCell = styled(ModuleCell)(({ theme }) => ({
  padding: 0,
  paddingLeft: "20px",
  ...theme.typography.subtitle2,
  display: "-webkit-box",
  WebkitBoxOrient: "vertical",
  WebkitLineClamp: 3,
  overflow: "hidden",
}))

const LearnerName = styled(Typography)(({ theme }) => ({
  ...theme.typography.subtitle2,
  color: theme.custom.colors.black,
  overflow: "hidden",
  textOverflow: "ellipsis",
})) as typeof Typography

const LearnerEmail = styled(Typography)(({ theme }) => ({
  ...theme.typography.body3,
  color: theme.custom.colors.darkGray2,
  overflow: "hidden",
  textOverflow: "ellipsis",
})) as typeof Typography

const LastActive = styled(Typography)(({ theme }) => ({
  ...theme.typography.body3,
  color: theme.custom.colors.silverGrayDark,
  marginTop: "4px",
})) as typeof Typography

/**
 * The learner's most recent activity in the `courseIds` columns: the API
 * returns a learner's other courses too, and their dates would read against
 * columns the filter hid. Null when never active. Dates are `YYYY-MM-DD`, so
 * they compare as strings.
 */
const latestActivity = (learner: LearnerWithEnrollments, courseIds: string[]) =>
  learner.enrollments
    .filter((enrollment) => courseIds.includes(enrollment.course_readable_id))
    .reduce<string | null>(
      (max, enrollment) =>
        enrollment.last_active_on && (!max || enrollment.last_active_on > max)
          ? enrollment.last_active_on
          : max,
      null,
    )

const lastActiveText = (
  learner: LearnerWithEnrollments,
  courseIds: string[],
) => {
  const latest = latestActivity(learner, courseIds)
  return latest ? `Last active ${formatDate(latest)}` : "No activity"
}

const buildGridCsv = (
  learners: LearnerWithEnrollments[],
  columns: Course[],
) => {
  const courseIds = columns.map((course) => course.course_readable_id)
  const header = buildCsvRow([
    "Name",
    "Email",
    "Last activity",
    ...columns.flatMap((course) => [
      `${course.course_title} status`,
      `${course.course_title} progress`,
    ]),
  ])
  const body = learners.map((learner) =>
    buildCsvRow([
      learner.full_name,
      learner.email,
      latestActivity(learner, courseIds),
      ...columns.flatMap((course) => {
        const enrollment = learner.enrollments.find(
          (item) => item.course_readable_id === course.course_readable_id,
        )
        if (!enrollment) return ["Not enrolled", ""]
        const status = getDisplayStatus(enrollment)
        const label = DISPLAY_STATUS_LABEL[status]
        const progress = contentProgressPercent(enrollment, status)
        return [
          isInactive(enrollment, status)
            ? `${label} (inactive 30+ days)`
            : label,
          progress === null ? "" : `${progress}%`,
        ]
      }),
    ]),
  )
  return [header, ...body].join("\n")
}

const LearnerText = styled.span({
  minWidth: 0,
  overflow: "hidden",
})

const LearnerButton = styled.button(({ theme }) => ({
  display: "block",
  maxWidth: "100%",
  padding: 0,
  border: "none",
  background: "none",
  font: "inherit",
  textAlign: "left",
  cursor: "pointer",
  color: "inherit",
  "&:hover > *:first-of-type": { textDecoration: "underline" },
  "&:focus-visible": {
    outline: `2px solid ${theme.custom.colors.darkGray2}`,
    outlineOffset: "-2px",
  },
}))

const AttentionMark = styled.span(({ theme }) => ({
  display: "inline-flex",
  verticalAlign: "middle",
  marginLeft: "6px",
  color: theme.custom.colors.darkGray2,
}))

const StatusMark = styled.span<{ $tone: MarkTone }>(({ $tone, theme }) => ({
  display: "inline-flex",
  verticalAlign: "middle",
  color:
    $tone === "green"
      ? theme.custom.colors.darkGreen
      : $tone === "blue"
        ? theme.custom.colors.darkBlue
        : theme.custom.colors.silverGrayDark,
}))

const Legend = styled.ul(({ theme }) => ({
  display: "flex",
  flexWrap: "wrap",
  gap: "8px 20px",
  margin: "0 0 16px",
  padding: 0,
  listStyle: "none",
  ...theme.typography.body3,
  color: theme.custom.colors.darkGray2,
  "& li": { display: "inline-flex", alignItems: "center", gap: "6px" },
}))

const StatusLine = styled.div({
  display: "flex",
  alignItems: "center",
  minHeight: "20px",
})

const CellContent = styled.div({
  [WIDE_CELL]: {
    display: "flex",
    alignItems: "center",
    flexWrap: "wrap",
    gap: "4px 16px",
  },
})

const CellProgress = styled(ContentProgress)({
  marginTop: "6px",
  maxWidth: "none",
  [WIDE_CELL]: { marginTop: 0, width: "140px", flex: "none" },
})

/** Screen-reader-only in a narrow cell; the same element shows beside the icon in a wide one, so it is never read twice. */
const StatusLabel = styled.span(({ theme }) => ({
  position: "absolute",
  width: "1px",
  height: "1px",
  margin: "-1px",
  padding: 0,
  overflow: "hidden",
  clip: "rect(0 0 0 0)",
  whiteSpace: "nowrap",
  border: 0,
  [WIDE_CELL]: {
    position: "static",
    width: "auto",
    height: "auto",
    margin: "0 0 0 6px",
    overflow: "visible",
    clip: "auto",
    ...theme.typography.body2,
    color: theme.custom.colors.black,
  },
}))

const Muted = styled.span(({ theme }) => ({
  color: theme.custom.colors.silverGrayDark,
}))

type ProgressGridProps = {
  filters: GridFilters
  /** The page's `gridLearnersQuery`, which it also reads for its "N of M" line. */
  query: UseQueryResult<LearnersResponse>
  /** One column per course: the page's courses, narrowed to the selected modules. */
  columns: Course[] | undefined
  coursesFailed: boolean
  coursesFetching: boolean
  onRetryCourses: () => void
  page: number
  onPageChange: (page: number) => void
  emptyMessage: string
}

const GridLearnerCell: React.FC<{
  learner: LearnerWithEnrollments
  lastActive: string
  scrolled: boolean
  onOpenSummary: () => void
}> = ({ learner, lastActive, scrolled, onOpenSummary }) => (
  <LearnerCell role="rowheader" $scrolled={scrolled}>
    <Avatar aria-hidden="true">
      {learner.full_name ? (
        initials(learner.full_name)
      ) : (
        <RiUserLine size={16} />
      )}
    </Avatar>
    <LearnerText>
      <LearnerButton
        type="button"
        aria-haspopup="dialog"
        onClick={onOpenSummary}
      >
        {learner.full_name && (
          <LearnerName component="span" display="block">
            {learner.full_name}
          </LearnerName>
        )}
        {learner.email && (
          <LearnerEmail component="span" display="block">
            {learner.email}
          </LearnerEmail>
        )}
        {!learner.full_name && !learner.email ? "View learner" : null}
      </LearnerButton>
      <LastActive component="div">{lastActive}</LastActive>
    </LearnerText>
  </LearnerCell>
)

/** The cell's symbol, with its label for assistive tech and on hover. */
const StatusSymbol: React.FC<{ status: DisplayStatus }> = ({ status }) => {
  const { Icon, tone } = STATUS_SYMBOL[status]
  const label = DISPLAY_STATUS_LABEL[status]
  return (
    <Tooltip title={label}>
      <StatusMark $tone={tone}>
        <Icon aria-hidden="true" size={20} />
        <StatusLabel>{label}</StatusLabel>
      </StatusMark>
    </Tooltip>
  )
}

/** The title is clamped to three lines; only then is it focusable and given a tooltip with the full name. */
const ModuleHeader: React.FC<{ title: string }> = ({ title }) => {
  const ref = useRef<HTMLDivElement>(null)
  const [truncated, setTruncated] = useState(false)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const measure = () => setTruncated(el.scrollHeight > el.clientHeight)
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(el)
    return () => observer.disconnect()
  }, [title])
  return (
    <Tooltip title={truncated ? title : ""}>
      <HeaderModuleCell
        ref={ref}
        role="columnheader"
        tabIndex={truncated ? 0 : undefined}
      >
        {title}
      </HeaderModuleCell>
    </Tooltip>
  )
}

const ProgressGrid: React.FC<ProgressGridProps> = ({
  filters,
  query,
  columns,
  coursesFailed,
  coursesFetching,
  onRetryCourses,
  page,
  onPageChange,
  emptyMessage,
}) => {
  const courseIds = useMemo(
    () => (columns ?? []).map((course) => course.course_readable_id),
    [columns],
  )

  const learners = useMemo(
    () =>
      (query.data?.data ?? []).map((learner) => ({
        learner: {
          ...learner,
          full_name: learner.full_name?.trim() || null,
        },
        enrollments: new Map(
          learner.enrollments.map((enrollment) => [
            enrollment.course_readable_id,
            enrollment,
          ]),
        ),
        lastActive: lastActiveText(learner, courseIds),
      })),
    [query.data, courseIds],
  )
  const totalPages = Math.ceil((query.data?.total_count ?? 0) / PAGE_SIZE)
  const isStale = query.isPlaceholderData || query.isFetching
  const isBusy = query.isLoading || isStale

  useEffect(() => {
    if (!isBusy && totalPages > 0 && page > totalPages) {
      onPageChange(totalPages)
    }
  }, [isBusy, page, totalPages, onPageChange])

  const [scrolled, setScrolled] = useState(false)
  const [summaryLearner, setSummaryLearner] =
    useState<LearnerWithEnrollments | null>(null)
  const [summaryOpen, setSummaryOpen] = useState(false)
  useEffect(() => {
    if (
      !summaryOpen ||
      !summaryLearner ||
      query.isPlaceholderData ||
      !query.data
    ) {
      return
    }
    const currentLearner = learners.find(
      ({ learner }) => learner.learner_id === summaryLearner.learner_id,
    )?.learner
    if (!currentLearner) {
      setSummaryOpen(false)
    } else if (currentLearner !== summaryLearner) {
      setSummaryLearner(currentLearner)
    }
  }, [
    learners,
    query.data,
    query.isPlaceholderData,
    summaryLearner,
    summaryOpen,
  ])
  const [announcement, setAnnouncement] = useState("")
  const lastFilters = useRef<string | null>(null)
  useEffect(() => {
    if (isBusy || !query.data) return
    const key = JSON.stringify(filters)
    const total = query.data.total_count
    const pageText = `Page ${page} of ${Math.max(totalPages, 1)}`
    setAnnouncement(
      lastFilters.current !== null && lastFilters.current !== key
        ? `${total} ${total === 1 ? "learner" : "learners"}. ${pageText}`
        : `Showing ${pageText.toLowerCase()}`,
    )
    lastFilters.current = key
  }, [isBusy, query.data, filters, page, totalPages])

  const hasError = query.isError || coursesFailed
  const isRetrying = query.isFetching || coursesFetching
  /** Placeholder rows are the last filter's, so with none there's nothing to say about this one yet. */
  const awaitingRows =
    query.isPending || (query.isPlaceholderData && learners.length === 0)
  const isEmpty = !awaitingRows && !!columns && learners.length === 0

  /** The scroll region comes back at its left edge, with no scroll event to say so. */
  useEffect(() => {
    if (isEmpty || hasError) setScrolled(false)
  }, [isEmpty, hasError])

  const regionRef = useRef<HTMLDivElement>(null)
  const restoreFocus = useRef(false)
  useEffect(() => {
    if (!restoreFocus.current || isRetrying) return
    restoreFocus.current = false
    if (!hasError) regionRef.current?.focus()
  }, [hasError, isRetrying])
  const liveMessage = awaitingRows
    ? "Loading learners"
    : hasError
      ? isRetrying
        ? "Loading learners"
        : "Something went wrong loading learner data."
      : learners.length === 0
        ? emptyMessage
        : announcement

  const liveRegion = (
    <VisuallyHidden role="status" aria-atomic="true">
      {liveMessage}
    </VisuallyHidden>
  )

  if (hasError) {
    return (
      <>
        {liveRegion}
        <Alert severity="error">
          Something went wrong loading learner data.{" "}
          <Button
            size="small"
            variant="bordered"
            aria-busy={isRetrying}
            onClick={() => {
              if (isRetrying) return
              restoreFocus.current = true
              if (query.isError) query.refetch()
              if (coursesFailed) onRetryCourses()
            }}
          >
            {isRetrying ? "Retrying…" : "Try again"}
          </Button>
        </Alert>
      </>
    )
  }

  const width = LEARNER_COLUMN_WIDTH + courseIds.length * MODULE_COLUMN_WIDTH

  return (
    <>
      {liveRegion}

      <TableCard>
        {isEmpty ? (
          <TableBody
            $stale={isStale}
            ref={regionRef}
            tabIndex={-1}
            aria-busy={isBusy}
          >
            <EmptyTableMessage component="p">{emptyMessage}</EmptyTableMessage>
          </TableBody>
        ) : (
          <>
            <Legend aria-label="Legend">
              {LEGEND_STATUSES.map((status) => (
                <li key={status}>
                  <StatusMark $tone={STATUS_SYMBOL[status].tone}>
                    {React.createElement(STATUS_SYMBOL[status].Icon, {
                      "aria-hidden": true,
                      size: 18,
                    })}
                  </StatusMark>
                  {DISPLAY_STATUS_LABEL[status]}
                </li>
              ))}
              <li>
                <Muted>N/A</Muted>
                Not enrolled
              </li>
              <li>
                <AttentionMark style={{ margin: 0 }}>
                  <RiErrorWarningLine aria-hidden="true" size={18} />
                </AttentionMark>
                {INACTIVE_LABEL}
              </li>
              <li>Percent shows content completed, not grade</li>
            </Legend>
            <ScrollRegion
              ref={regionRef}
              role="region"
              aria-label="Learner progress by course, scrolls horizontally"
              // eslint-disable-next-line styled-components-a11y/no-noninteractive-tabindex
              tabIndex={0}
              onScroll={(event) =>
                setScrolled(event.currentTarget.scrollLeft > 0)
              }
            >
              <Grid
                role="table"
                aria-label="Learner progress by course"
                aria-busy={isBusy}
                style={{ minWidth: width }}
              >
                <div role="rowgroup">
                  <HeaderRow role="row">
                    <HeaderLearnerCell role="columnheader" $scrolled={scrolled}>
                      Learner
                    </HeaderLearnerCell>
                    {columns?.map((course) => (
                      <ModuleHeader
                        key={course.course_readable_id}
                        title={course.course_title}
                      />
                    ))}
                  </HeaderRow>
                </div>
                <TableBody $stale={isStale} role="rowgroup">
                  {awaitingRows || !columns
                    ? [1, 2, 3].map((key) => (
                        <GridRow key={key} role="row">
                          <div role="cell" style={{ width: "100%" }}>
                            <Skeleton width="100%" height="48px" />
                          </div>
                        </GridRow>
                      ))
                    : learners.map(({ learner, enrollments, lastActive }) => (
                        <GridRow key={learner.learner_id} role="row">
                          <GridLearnerCell
                            learner={learner}
                            lastActive={lastActive}
                            scrolled={scrolled}
                            onOpenSummary={() => {
                              setSummaryLearner(learner)
                              setSummaryOpen(true)
                            }}
                          />
                          {columns.map((course) => {
                            const enrollment = enrollments.get(
                              course.course_readable_id,
                            )
                            if (!enrollment) {
                              return (
                                <ModuleCell
                                  key={course.course_readable_id}
                                  role="cell"
                                >
                                  <StatusLine>
                                    <Muted>
                                      N/A
                                      <VisuallyHidden>
                                        , not enrolled
                                      </VisuallyHidden>
                                    </Muted>
                                  </StatusLine>
                                </ModuleCell>
                              )
                            }
                            const status = getDisplayStatus(enrollment)
                            const progress = contentProgressPercent(
                              enrollment,
                              status,
                            )
                            return (
                              <ModuleCell
                                key={course.course_readable_id}
                                role="cell"
                              >
                                <CellContent>
                                  <StatusLine>
                                    <StatusSymbol status={status} />
                                    {isInactive(enrollment, status) ? (
                                      <Tooltip title={INACTIVE_LABEL}>
                                        <AttentionMark
                                          // eslint-disable-next-line styled-components-a11y/no-noninteractive-tabindex
                                          tabIndex={0}
                                        >
                                          <RiErrorWarningLine
                                            aria-hidden="true"
                                            size={16}
                                          />
                                          <VisuallyHidden>
                                            , {INACTIVE_LABEL}
                                          </VisuallyHidden>
                                        </AttentionMark>
                                      </Tooltip>
                                    ) : null}
                                  </StatusLine>
                                  {progress === null ? null : (
                                    <CellProgress percent={progress} />
                                  )}
                                </CellContent>
                              </ModuleCell>
                            )
                          })}
                        </GridRow>
                      ))}
                </TableBody>
              </Grid>
            </ScrollRegion>
          </>
        )}
        <TableFooter>
          <TableFootnote component="p">
            {learners.length > 0
              ? `Page ${page} of ${Math.max(totalPages, 1)}`
              : ""}
          </TableFootnote>
          {totalPages > 1 ? (
            <Pagination
              count={totalPages}
              page={page}
              shape="rounded"
              size="small"
              onChange={(_event, value) => onPageChange(value)}
            />
          ) : null}
        </TableFooter>
      </TableCard>
      <LearnerSummaryPanel
        learner={summaryLearner}
        courses={columns ?? []}
        open={summaryOpen}
        onClose={() => setSummaryOpen(false)}
      />
    </>
  )
}

export { buildGridCsv, gridColumns, gridLearnersQuery, ProgressGrid }
