"use client"

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react"
import { createPortal } from "react-dom"
import {
  keepPreviousData,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query"
import Image from "next/image"
import { RiInformationLine } from "@remixicon/react"
import {
  Container,
  MuiCheckbox,
  SearchInput,
  SimpleSelectField,
  Skeleton,
  Stack,
  styled,
  Tooltip,
  Typography,
} from "ol-components"
import { Alert, Button, VisuallyHidden } from "@mitodl/smoot-design"
import {
  analyticsContractQueries,
  type LearnerWithEnrollments,
} from "api/analytics-hooks/organizations"
import { managerOrganizationQueries } from "api/mitxonline-hooks/organizations"
import { isAnalyticsConfigured } from "api/runtime"
import {
  AriaDisabledButtonWrapper,
  InfoTrigger,
} from "@/components/B2BTable/B2BTable"
import { matchOrganizationBySlug } from "@/common/utils"
import {
  ForbiddenError,
  isAnalyticsNotLoaded,
  isForbiddenResponse,
} from "@/common/errors"
import { FeatureFlags } from "@/common/feature_flags"
import { useFeatureFlagsSettled } from "@/common/useFeatureFlagsSettled"
import { useFeatureFlag } from "@/common/useFeatureFlag"
import graduateLogo from "@/public/images/dashboard/graduate.png"
import ContractManagerNav from "@/components/ContractManagerNav/ContractManagerNav"
import {
  FACET_MENU_PROPS,
  facetLabel,
  MenuBox,
  MenuRow,
} from "@/components/FacetMenu/FacetMenu"
import SectionHeader, {
  SectionFreshness,
} from "../DashboardPage/Analytics/SectionHeader"
import { ErrorContent } from "../ErrorPage/ErrorPageTemplate"
import {
  buildGridCsv,
  gridColumns,
  gridLearnersQuery,
  ProgressGrid,
} from "./ProgressGrid"
import { ALL_MODULES, STATUS_FILTER_COMPLETION_STATUS } from "@/common/urls"
import {
  ALL,
  MAX_GRID_MODULES,
  SEARCH_MAX_LENGTH,
  useLearnerFilters,
} from "./useLearnerFilters"

/**
 * The B2B learner directory: one row per contract member, one column per
 * course the learner dashboard shows for the contract.
 *
 * Routed outside `/dashboard` (see `CONTRACT_LEARNERS_VIEW`) so it gets no
 * sidebar and can use the full width this table needs.
 */

const Page = styled(Container)(({ theme }) => ({
  maxWidth: "1400px",
  padding: "40px 24px",
  [theme.breakpoints.down("md")]: {
    padding: "24px 16px",
  },
}))

const HeaderSection = styled.div(({ theme }) => ({
  display: "flex",
  alignItems: "center",
  justifyContent: "space-between",
  gap: "24px",
  [theme.breakpoints.down("md")]: {
    flexDirection: "column",
    alignItems: "stretch",
  },
}))

const OrgDetailsContainer = styled.div({
  display: "flex",
  alignItems: "center",
  gap: "24px",
})

const ImageContainer = styled.div(({ theme }) => ({
  display: "flex",
  width: "60px",
  height: "60px",
  padding: "8px",
  alignItems: "center",
  justifyContent: "center",
  flexShrink: 0,
  borderRadius: "8px",
  backgroundColor: theme.custom.colors.white,
  border: `1px solid ${theme.custom.colors.lightGray2}`,
  overflow: "hidden",
  "> img": {
    width: "100%",
    height: "auto",
  },
}))

const OrgName = styled(Typography)(({ theme }) => ({
  ...theme.typography.h3,
  color: theme.custom.colors.darkGray2,
})) as typeof Typography

const PageSubtitle = styled(Typography)(({ theme }) => ({
  ...theme.typography.subtitle1,
  color: theme.custom.colors.silverGrayDark,
})) as typeof Typography

const ExportWrapper = styled(AriaDisabledButtonWrapper)(({ theme }) => ({
  flexShrink: 0,
  [theme.breakpoints.down("md")]: {
    "> button": { width: "100%" },
  },
}))

const ResultsSection = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "16px",
})

const AsOfRow = styled.div(({ theme }) => ({
  display: "flex",
  justifyContent: "flex-end",
  [theme.breakpoints.down("md")]: {
    justifyContent: "flex-start",
  },
}))

const ControlsRow = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "16px",
})

const ControlsRight = styled.div(({ theme }) => ({
  display: "flex",
  alignItems: "flex-end",
  gap: "12px",
  flexWrap: "wrap",
  [theme.breakpoints.down("md")]: {
    flexDirection: "column",
    alignItems: "stretch",
    width: "100%",
  },
}))

const StyledSearchInput = styled(SearchInput)(({ theme }) => ({
  minWidth: "280px",
  [theme.breakpoints.down("md")]: { minWidth: "auto", width: "100%" },
}))

const FilterField = styled(SimpleSelectField)(({ theme }) => ({
  "& .MuiSelect-root": {
    width: "280px",
  },
  "& .MuiInputBase-root.MuiInputBase-readOnly": {
    backgroundColor: theme.custom.colors.lightGray1,
    color: theme.custom.colors.silverGrayDark,
    "&:hover:not(.Mui-focused)": {
      borderColor: theme.custom.colors.silverGrayLight,
    },
    ".MuiSelect-select": { cursor: "default" },
  },
  [theme.breakpoints.down("md")]: {
    width: "100%",
    "& .MuiSelect-root": {
      width: "100%",
    },
  },
}))

const SelectedValue = styled.span({
  overflow: "hidden",
  textOverflow: "ellipsis",
  whiteSpace: "nowrap",
})

const STATUS_OPTIONS: { value: string; label: string }[] = [
  { value: ALL, label: "All learners" },
  { value: "not_enrolled_in_any", label: "Not enrolled in any course" },
  { value: "not_enrolled", label: "Not enrolled" },
  { value: "not_started", label: "Not started" },
  { value: "in_progress", label: "In progress" },
  { value: "passed", label: "Completed" },
]
const NOT_ENROLLED_STATUSES = ["not_enrolled", "not_enrolled_in_any"]
const STATUS_HINT_ID = "learner-status-hint"
/** The keys MUI's select opens on. */
const OPEN_KEYS = [" ", "ArrowUp", "ArrowDown", "Enter"]
/** The value stands in for help text, which would sit below the field and shift the grid when it went away. */
const STATUS_UNAVAILABLE = {
  loading: {
    value: "Loading…",
    hint: "Status needs this contract's courses, which are loading.",
  },
  noModule: {
    value: "Select a course first",
    hint: "Select a course to filter by status.",
  },
  modulesFailed: {
    value: "Unavailable",
    hint: "Status needs this contract's courses, which couldn't load.",
  },
}

/**
 * Unavailable is `readOnly` plus `aria-disabled` rather than `disabled`, which
 * would drop the field from the tab order and leave a keyboard or screen
 * reader user no way to reach the reason. MUI skips `preventDefault` while
 * `readOnly`, so the keys that would open it are stopped here to keep them
 * from scrolling the page.
 */
const StatusSelect: React.FC<{
  value: string
  options: { value: string; label: string }[]
  onChange: (value: string) => void
  unavailable?: keyof typeof STATUS_UNAVAILABLE
}> = ({ value, options, onChange, unavailable }) => (
  <>
    <FilterField
      label="Status"
      size="medium"
      value={value}
      options={options}
      readOnly={!!unavailable}
      SelectDisplayProps={
        unavailable
          ? {
              "aria-disabled": "true",
              "aria-busy": unavailable === "loading" ? "true" : undefined,
              "aria-describedby": STATUS_HINT_ID,
              onKeyDown: (event) => {
                if (OPEN_KEYS.includes(event.key)) event.preventDefault()
              },
            }
          : undefined
      }
      renderValue={(selected) => (
        <SelectedValue>
          {unavailable
            ? STATUS_UNAVAILABLE[unavailable].value
            : options.find((option) => option.value === selected)?.label}
        </SelectedValue>
      )}
      onChange={(event) => onChange(String(event.target.value))}
    />
    {unavailable ? (
      <VisuallyHidden id={STATUS_HINT_ID}>
        {STATUS_UNAVAILABLE[unavailable].hint}
      </VisuallyHidden>
    ) : null}
  </>
)

/**
 * The control is full-width on small screens and 280px on desktop, so the menu
 * takes the control's width as its minimum rather than the facet menu's fixed
 * 270px. Select sets that minimum inline from the control.
 */
const MODULES_MENU_PROPS = {
  ...FACET_MENU_PROPS,
  PaperProps: {
    sx: {
      ...FACET_MENU_PROPS.PaperProps.sx,
      width: "auto",
      maxWidth: "calc(100vw - 32px)",
    },
  },
  /** Courses past the limit stay reachable by keyboard, so a screen reader user still hears them. */
  MenuListProps: { disabledItemsFocusable: true },
}

const MODULES_LIMIT_HINT_ID = "learner-modules-limit-hint"
const modulesLimitText = (total: number) =>
  `Select up to ${MAX_GRID_MODULES} courses, or use Select all to include all ${total}.`
/** Every course is stored as one value, so only a partial selection is held to the API's cap. */
const pastModulesCap = (count: number, total: number) =>
  count > MAX_GRID_MODULES && count < total

const ModulesFilter = styled.div({ position: "relative" })

/** In the label's row but outside the label, whose text names the combobox. */
const LimitInfo = styled.span(({ theme }) => ({
  position: "absolute",
  top: 0,
  right: 0,
  display: "inline-flex",
  alignItems: "center",
  height: theme.typography.subtitle2.lineHeight,
}))

const LimitInfoTrigger = styled(InfoTrigger)(({ theme }) => ({
  color: theme.custom.colors.darkGray2,
}))

/**
 * The count is said in the field's label, which is what names the combobox,
 * so the badge drawn inside it stays hidden. The limit is explained in a
 * tooltip rather than help text, which would make this field taller than the
 * others in the row; the icon's hidden text is also the field's description,
 * so a screen reader hears it on the field. An unchecked course that would
 * pass the cap is unavailable and described by the limit. A checked one stays
 * available, so unchecking it after Select all is refused with a reason: the
 * tooltip opens, since the click otherwise leaves the menu unchanged.
 *
 * `announcement` is read from a status region inside the menu's paper, beside
 * the listbox rather than in it. The open menu sets `aria-hidden` on the rest
 * of the page, so a region there goes unheard by NVDA and JAWS.
 */
const ModulesSelect: React.FC<{
  options: { value: string; label: string }[]
  value: string[]
  onChange: (value: string[]) => void
  error: boolean
  limitRefused: boolean
  announcement: string
  onMenuClose: () => void
}> = ({
  options,
  value,
  onChange,
  error,
  limitRefused,
  announcement,
  onMenuClose,
}) => {
  const [limitHovered, setLimitHovered] = useState(false)
  const [menuPaper, setMenuPaper] = useState<HTMLDivElement | null>(null)
  const everySelected = options.length > 0 && value.length === options.length
  const overLimit = options.length > MAX_GRID_MODULES
  return (
    <ModulesFilter>
      <FilterField
        label={
          <>
            Courses
            {value.length > 0 ? (
              <VisuallyHidden>, {value.length} selected</VisuallyHidden>
            ) : null}
          </>
        }
        size="medium"
        multiple
        value={everySelected ? [ALL_MODULES, ...value] : value}
        error={error}
        errorText="Couldn't load courses. Reload to try again."
        SelectDisplayProps={
          overLimit ? { "aria-describedby": MODULES_LIMIT_HINT_ID } : undefined
        }
        MenuProps={{
          ...MODULES_MENU_PROPS,
          PaperProps: { ...MODULES_MENU_PROPS.PaperProps, ref: setMenuPaper },
        }}
        onClose={onMenuClose}
        options={[
          ...(options.length > 0
            ? [
                {
                  value: ALL_MODULES,
                  label: (
                    <MenuRow>
                      <MenuBox checked={everySelected} aria-hidden />
                      Select all
                    </MenuRow>
                  ),
                },
              ]
            : []),
          ...options.map((option) => {
            const checked = value.includes(option.value)
            const unavailable =
              !checked && pastModulesCap(value.length + 1, options.length)
            return {
              value: option.value,
              disabled: unavailable,
              "aria-describedby": unavailable
                ? MODULES_LIMIT_HINT_ID
                : undefined,
              label: (
                <MenuRow>
                  <MenuBox checked={checked} aria-hidden />
                  {option.label}
                </MenuRow>
              ),
            }
          }),
        ]}
        renderValue={(selected) => {
          const ids = (selected as string[]).filter((id) => id !== ALL_MODULES)
          if (ids.length === 0)
            return <SelectedValue>All courses</SelectedValue>
          if (ids.length === 1) {
            return (
              <SelectedValue>
                {options.find((option) => option.value === ids[0])?.label}
              </SelectedValue>
            )
          }
          return facetLabel("Selected", ids)
        }}
        onChange={(event) => {
          const raw = event.target.value
          const next =
            typeof raw === "string" ? raw.split(",") : (raw as string[])
          const wantsAll = next.includes(ALL_MODULES)
          if (wantsAll && !everySelected) {
            onChange(options.map((option) => option.value))
          } else if (!wantsAll && everySelected) {
            onChange([])
          } else {
            onChange(next.filter((id) => id !== ALL_MODULES))
          }
        }}
      />
      {overLimit ? (
        <LimitInfo>
          <Tooltip
            title={modulesLimitText(options.length)}
            open={limitHovered || limitRefused}
            onOpen={() => setLimitHovered(true)}
            onClose={() => setLimitHovered(false)}
          >
            <LimitInfoTrigger
              // eslint-disable-next-line styled-components-a11y/no-noninteractive-tabindex
              tabIndex={0}
            >
              <RiInformationLine aria-hidden="true" />
              <VisuallyHidden id={MODULES_LIMIT_HINT_ID}>
                {modulesLimitText(options.length)}
              </VisuallyHidden>
            </LimitInfoTrigger>
          </Tooltip>
        </LimitInfo>
      ) : null}
      {menuPaper
        ? createPortal(
            <VisuallyHidden role="status" aria-atomic="true">
              {announcement}
            </VisuallyHidden>,
            menuPaper,
          )
        : null}
    </ModulesFilter>
  )
}

const CheckboxField = styled.div(({ theme }) => ({
  display: "flex",
  alignItems: "center",
  minHeight: "40px",
  [theme.breakpoints.down("md")]: {
    minHeight: "auto",
  },
}))

const CheckboxLabel = styled("label", {
  shouldForwardProp: (prop) => prop !== "$unavailable",
})<{ $unavailable: boolean }>(({ $unavailable, theme }) => ({
  display: "flex",
  alignItems: "center",
  cursor: $unavailable ? "default" : "pointer",
  ...theme.typography.body2,
  color: $unavailable
    ? theme.custom.colors.silverGrayLight
    : theme.custom.colors.silverGrayDark,
  ".MuiCheckbox-root": {
    padding: "0 4px 0 0",
    color: "inherit",
  },
  /** MUI hides the focused input and its root isn't focusable, so the outline goes on the box drawn in its place. */
  ".MuiCheckbox-root:has(input:focus-visible) svg": {
    outline: `2px solid ${theme.custom.colors.darkGray2}`,
    borderRadius: "2px",
  },
}))

const NEEDS_ATTENTION_LABEL = "Not started or inactive 30+ days"
const NEEDS_ATTENTION_HINT_ID = "learner-needs-attention-hint"
const NEEDS_ATTENTION_REASON =
  "Learners who haven't enrolled have no activity to flag."

/**
 * Unavailable is `aria-disabled` rather than `disabled`, as in `StatusSelect`,
 * so a keyboard or screen reader user can still reach the reason, which the
 * tooltip shows on hover and focus. MUI's checkbox stands in for
 * smoot-design's, which can't carry `aria-disabled`. `describeChild` keeps
 * the tooltip from renaming the checkbox.
 */
const NeedsAttentionCheckbox: React.FC<{
  checked: boolean
  onChange: (checked: boolean) => void
  unavailable: boolean
}> = ({ checked, onChange, unavailable }) => (
  <CheckboxField>
    <Tooltip describeChild title={unavailable ? NEEDS_ATTENTION_REASON : ""}>
      <CheckboxLabel $unavailable={unavailable}>
        <MuiCheckbox
          size="small"
          disableRipple
          checked={checked}
          onChange={(event) => {
            if (!unavailable) onChange(event.target.checked)
          }}
          inputProps={
            unavailable
              ? {
                  "aria-disabled": "true",
                  "aria-describedby": NEEDS_ATTENTION_HINT_ID,
                }
              : undefined
          }
        />
        {NEEDS_ATTENTION_LABEL}
      </CheckboxLabel>
    </Tooltip>
    {unavailable ? (
      <VisuallyHidden id={NEEDS_ATTENTION_HINT_ID}>
        {NEEDS_ATTENTION_REASON}
      </VisuallyHidden>
    ) : null}
  </CheckboxField>
)

const ErrorRow = styled.div({
  display: "flex",
  alignItems: "center",
  justifyContent: "space-between",
  flexWrap: "wrap",
  gap: "16px",
})

/** The `/learners` endpoint's maximum page size, in learners. */
const CSV_EXPORT_PAGE_SIZE = 100
/** Pages fetched at a time. The analytics API builds each page in memory and shares a small database pool, so this stays low. */
const CSV_EXPORT_CONCURRENCY = 2
const UNAVAILABLE_MESSAGE_ID = "learner-analytics-unavailable-message"
const NOT_LOADED_MESSAGE_ID = "learner-analytics-not-loaded-message"
const NO_LEARNERS_MESSAGE_ID = "learner-analytics-no-learners-message"
const NO_COURSES_MESSAGE_ID = "learner-analytics-no-courses-message"
const MODULES_FAILED_MESSAGE_ID = "learner-export-modules-failed-message"

type ContractLearnersPageProps = {
  orgSlug: string
  contractSlug: string
}

const ContractLearnersPageInternal: React.FC<ContractLearnersPageProps> = ({
  orgSlug,
  contractSlug,
}) => {
  const {
    page,
    setPage,
    searchQuery,
    setSearchQuery,
    clearSearch,
    debouncedSearch,
    statusFilter,
    setStatusFilter,
    needsAttentionOnly,
    setNeedsAttentionOnly,
    gridModules,
    setGridModules,
    clearAll,
  } = useLearnerFilters()
  const [isExporting, setIsExporting] = useState(false)
  const [statusAnnouncement, setStatusAnnouncement] = useState("")
  const [modulesAnnouncement, setModulesAnnouncement] = useState("")
  const refusalTimer = useRef<ReturnType<typeof setTimeout>>(undefined)
  const [limitRefused, setLimitRefused] = useState(false)
  const [actionResult, setActionResult] = useState<{
    message: string
    severity: "success" | "error"
  } | null>(null)
  const queryClient = useQueryClient()

  const controlsRef = useRef<HTMLDivElement>(null)
  const handleClearAll = () => {
    setStatusAnnouncement("")
    clearAll()
    controlsRef.current?.querySelector("input")?.focus()
  }

  const {
    data: managerOrgs,
    isLoading: isLoadingOrgs,
    error: orgsError,
  } = useQuery({
    ...managerOrganizationQueries.managerOrganizationsList(),
    throwOnError: false,
  })

  const org = managerOrgs?.find(matchOrganizationBySlug(orgSlug))
  const contract = org?.contracts.find((item) => item.slug === contractSlug)
  const orgUuid = org?.sso_organization_id ?? null
  const contractId = contract?.id ?? null
  const canQuery = isAnalyticsConfigured() && !!orgUuid && !!contractId

  const coursesQuery = useQuery({
    ...analyticsContractQueries.courses(orgUuid ?? "", contractId ?? 0, {
      limit: 1000,
    }),
    enabled: canQuery,
  })

  const courseOptions = useMemo(
    () =>
      (coursesQuery.data?.data ?? []).map((course) => ({
        value: course.course_readable_id,
        label: course.course_title,
      })),
    [coursesQuery.data],
  )
  /** Kept while loading or on error, so its error text can show. */
  const showModuleFilter = !coursesQuery.data || courseOptions.length > 1
  /**
   * Every module asks for the same learners as no module filter, so only a
   * partial selection is held to the API's cap; that keeps a dashboard link on
   * a contract with more modules than the API accepts from being cut short.
   */
  const activeGridModules = useMemo(() => {
    if (!showModuleFilter) return []
    const everyModule = gridModules.includes(ALL_MODULES)
    const selected = courseOptions
      .filter((option) => everyModule || gridModules.includes(option.value))
      .map((option) => option.value)
    return selected.length < courseOptions.length
      ? selected.slice(0, MAX_GRID_MODULES)
      : selected
  }, [showModuleFilter, gridModules, courseOptions])

  /** Status is per module, so it needs one selected, unless the contract has only one. */
  const statusAvailable = !showModuleFilter || activeGridModules.length > 0
  /** Not enrolled in any needs every module: with one it matches Not enrolled, and the dashboard tile it opens from counts every module. */
  const everyModuleSelected =
    courseOptions.length > 1 &&
    activeGridModules.length === courseOptions.length
  const statusOptions = everyModuleSelected
    ? STATUS_OPTIONS
    : STATUS_OPTIONS.filter((option) => option.value !== "not_enrolled_in_any")
  /** On a one-module contract the two match the same learners, so the dashboard tile's link lands on Not enrolled. */
  const requestedStatus =
    statusFilter === "not_enrolled_in_any" && courseOptions.length === 1
      ? "not_enrolled"
      : statusFilter
  const statusApplies =
    statusAvailable &&
    (requestedStatus !== "not_enrolled_in_any" || everyModuleSelected)
  const activeStatus = statusApplies ? requestedStatus : ALL
  const completionStatus =
    activeStatus === ALL
      ? undefined
      : STATUS_FILTER_COMPLETION_STATUS[activeStatus]

  useEffect(() => {
    if (coursesQuery.isSuccess && statusFilter !== activeStatus) {
      setStatusFilter(activeStatus)
    }
  }, [coursesQuery.isSuccess, statusFilter, activeStatus, setStatusFilter])

  /** The API never matches either Not enrolled status with needs attention: there's no enrollment to judge. */
  const needsAttentionAvailable = !NOT_ENROLLED_STATUSES.includes(activeStatus)
  const activeNeedsAttention = needsAttentionAvailable && needsAttentionOnly

  useEffect(() => {
    if (!needsAttentionAvailable && needsAttentionOnly) {
      setNeedsAttentionOnly(false)
    }
  }, [needsAttentionAvailable, needsAttentionOnly, setNeedsAttentionOnly])

  const handleStatusChange = (value: string) => {
    setStatusAnnouncement(
      NOT_ENROLLED_STATUSES.includes(value) && needsAttentionOnly
        ? `${NEEDS_ATTENTION_LABEL} filter cleared.`
        : "",
    )
    setStatusFilter(value)
  }

  /**
   * Every module is stored as `ALL_MODULES`, so the URL's 50-module cap can't
   * drop one; a partial selection past the cap is refused instead, such as
   * unchecking one course after Select all. A repeated message isn't read
   * again unless the region is emptied first, so the refusal is emptied and
   * refilled on a later tick; a second refusal in a row is read again.
   * The page's announcement is emptied so it can't repeat stale text once the
   * menu closes. With no status or needs attention, the change only picks
   * columns, so the grid has no new results to announce and the page stays.
   */
  const handleModulesChange = (values: string[]) => {
    clearTimeout(refusalTimer.current)
    setStatusAnnouncement("")
    if (pastModulesCap(values.length, courseOptions.length)) {
      setModulesAnnouncement("")
      refusalTimer.current = setTimeout(
        () => setModulesAnnouncement(modulesLimitText(courseOptions.length)),
        100,
      )
      setLimitRefused(true)
      return
    }
    setLimitRefused(false)
    const statusCleared =
      activeStatus !== ALL &&
      (!values.length ||
        (activeStatus === "not_enrolled_in_any" &&
          values.length < courseOptions.length))
    const shown = values.length
      ? `Showing ${values.length} of ${courseOptions.length} courses.`
      : `No courses selected. Showing all ${courseOptions.length} courses.`
    setModulesAnnouncement(
      `${statusCleared ? "Status filter cleared. " : ""}${shown}`,
    )
    setGridModules(
      values.length > 0 && values.length === courseOptions.length
        ? [ALL_MODULES]
        : values,
      { keepPage: !completionStatus && !activeNeedsAttention },
    )
  }

  const coursesSettled = coursesQuery.isSuccess || coursesQuery.isError
  /** Whether modules and status in the URL apply depends on the contract's modules. */
  const filtersResolved =
    (gridModules.length === 0 && statusFilter === ALL) || coursesSettled

  /**
   * Modules narrow learners only through a status or needs attention: with
   * neither, every learner has a status in every module, Not enrolled
   * included, so the selection only picks the columns.
   */
  const requestModules = useMemo(
    () =>
      (completionStatus || activeNeedsAttention) &&
      activeGridModules.length < courseOptions.length
        ? activeGridModules
        : [],
    [completionStatus, activeNeedsAttention, activeGridModules, courseOptions],
  )

  const gridFilters = useMemo(
    () => ({
      ...(debouncedSearch ? { search: debouncedSearch } : {}),
      ...(completionStatus ? { completion_status: completionStatus } : {}),
      /** Only ever sent as `true`: no control here asks for the learners who are fine. */
      ...(activeNeedsAttention ? { needs_attention: true } : {}),
      ...(requestModules.length ? { course_readable_id: requestModules } : {}),
    }),
    [debouncedSearch, completionStatus, activeNeedsAttention, requestModules],
  )
  const gridQuery = useQuery({
    ...gridLearnersQuery(orgUuid ?? "", contractId ?? 0, gridFilters, page),
    enabled: canQuery && filtersResolved,
    placeholderData: keepPreviousData,
  })

  /** Read for the contract's learner count and freshness date. */
  const learnerTotalQuery = useQuery({
    ...analyticsContractQueries.learners(orgUuid ?? "", contractId ?? 0, {
      limit: 1,
      offset: 0,
    }),
    enabled: canQuery,
  })
  const totalLearners = learnerTotalQuery.data?.total_count ?? null
  const noLearners = totalLearners === 0

  /**
   * Only 400/401/403 responses throw to an error boundary (see
   * `makeBrowserQueryClient`); a 5xx or network failure just settles into
   * `isError` with `data` left undefined. The grid shows its own query's
   * failure; this covers the page's.
   */
  const hasLoadError = learnerTotalQuery.isError
  /**
   * The contract exists in MITx Online but the warehouse has not loaded it
   * yet. Not an error a retry can fix, so it gets its own message.
   */
  const notLoaded = [gridQuery, learnerTotalQuery, coursesQuery].some((query) =>
    isAnalyticsNotLoaded(query.error),
  )

  const courses = coursesQuery.data?.data
  const columns = useMemo(
    () => courses && gridColumns(courses, activeGridModules),
    [courses, activeGridModules],
  )
  const coursesFailed = coursesQuery.isError && !courses
  /** `/courses` lists only courses in the contract's programs, as the learner Overview does. */
  const noCourses = courses?.length === 0
  const exportUnavailable =
    !canQuery ||
    notLoaded ||
    noLearners ||
    noCourses ||
    !filtersResolved ||
    !columns

  const handleExport = useCallback(async () => {
    if (isExporting || exportUnavailable || !orgUuid || !contractId) return
    setIsExporting(true)
    try {
      const fetchPage = (pageNumber: number) =>
        queryClient.fetchQuery(
          gridLearnersQuery(
            orgUuid,
            contractId,
            gridFilters,
            pageNumber,
            CSV_EXPORT_PAGE_SIZE,
          ),
        )
      const first = await fetchPage(1)
      const learners: LearnerWithEnrollments[] = [...first.data]
      const pageCount = Math.ceil(first.total_count / CSV_EXPORT_PAGE_SIZE)
      for (let next = 2; next <= pageCount; next += CSV_EXPORT_CONCURRENCY) {
        const batch = await Promise.all(
          Array.from(
            { length: Math.min(CSV_EXPORT_CONCURRENCY, pageCount - next + 1) },
            (_, index) => fetchPage(next + index),
          ),
        )
        learners.push(...batch.flatMap((response) => response.data))
      }
      const csv = buildGridCsv(learners, columns)
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" })
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement("a")
      anchor.href = url
      anchor.download = `learners-${contractSlug}.csv`
      document.body.appendChild(anchor)
      anchor.click()
      document.body.removeChild(anchor)
      URL.revokeObjectURL(url)
      setActionResult({
        message: "CSV download started.",
        severity: "success",
      })
    } catch {
      setActionResult({
        message: "Could not export learners. Please try again.",
        severity: "error",
      })
    } finally {
      setIsExporting(false)
    }
  }, [
    isExporting,
    exportUnavailable,
    orgUuid,
    contractId,
    contractSlug,
    queryClient,
    gridFilters,
    columns,
  ])

  if (isLoadingOrgs) {
    return (
      <Page>
        <Stack gap="24px">
          <Skeleton width="280px" height="48px" />
          <Skeleton width="100%" height="88px" />
          <Skeleton width="100%" height="400px" />
        </Stack>
      </Page>
    )
  }

  if (orgsError) {
    return (
      <Page>
        <ErrorContent
          title={
            isForbiddenResponse(orgsError)
              ? "Access denied"
              : "Something went wrong"
          }
          timSays={isForbiddenResponse(orgsError) ? "403" : "Oops!"}
        />
      </Page>
    )
  }

  if (!org) {
    return (
      <Page>
        <ErrorContent title="Access denied" timSays="403" />
      </Page>
    )
  }

  if (!contract) {
    return (
      <Page>
        <ErrorContent title="Contract not found" timSays="404" />
      </Page>
    )
  }

  const hasModuleFilter = activeGridModules.length > 0

  const hasActiveFilters =
    !!searchQuery ||
    activeStatus !== ALL ||
    hasModuleFilter ||
    activeNeedsAttention

  const emptyMessage = debouncedSearch
    ? "No learners match your search."
    : activeStatus !== ALL || hasModuleFilter || activeNeedsAttention
      ? "No learners match this filter."
      : "No learners found."

  return (
    <Page>
      <Stack gap="24px">
        <HeaderSection>
          <OrgDetailsContainer>
            <ImageContainer>
              <Image
                width={60}
                height={60}
                src={org.logo ?? graduateLogo}
                alt=""
              />
            </ImageContainer>
            <div>
              <OrgName component="h1">{org.name}</OrgName>
              <PageSubtitle component="p">
                Learners · {contract.name}
              </PageSubtitle>
            </div>
          </OrgDetailsContainer>
          <ExportWrapper>
            <Button
              variant="bordered"
              aria-disabled={isExporting || exportUnavailable}
              aria-describedby={
                !canQuery
                  ? UNAVAILABLE_MESSAGE_ID
                  : notLoaded
                    ? NOT_LOADED_MESSAGE_ID
                    : noLearners
                      ? NO_LEARNERS_MESSAGE_ID
                      : noCourses
                        ? NO_COURSES_MESSAGE_ID
                        : coursesFailed
                          ? MODULES_FAILED_MESSAGE_ID
                          : undefined
              }
              aria-busy={
                isExporting ||
                (canQuery &&
                  !notLoaded &&
                  (!filtersResolved || coursesQuery.isPending))
              }
              onClick={handleExport}
            >
              {isExporting ? "Exporting…" : "Export learners"}
            </Button>
            {coursesFailed ? (
              <VisuallyHidden id={MODULES_FAILED_MESSAGE_ID}>
                Export needs this contract&apos;s courses, which couldn&apos;t
                load.
              </VisuallyHidden>
            ) : null}
          </ExportWrapper>
        </HeaderSection>

        <ContractManagerNav
          orgSlug={orgSlug}
          contractSlug={contractSlug}
          current="learners"
        />

        {!canQuery ? (
          <Typography id={UNAVAILABLE_MESSAGE_ID} variant="body1">
            Learner analytics is not available in this environment.
          </Typography>
        ) : notLoaded ? (
          <Typography id={NOT_LOADED_MESSAGE_ID} variant="body1">
            Learner data for {contract.name} will be available once it has been
            loaded. Please check back later.
          </Typography>
        ) : hasLoadError ? (
          <Alert severity="error">
            <ErrorRow>
              <span>Something went wrong loading learner data.</span>
              <Button
                size="small"
                variant="bordered"
                onClick={() => learnerTotalQuery.refetch()}
              >
                Try again
              </Button>
            </ErrorRow>
          </Alert>
        ) : noLearners ? (
          <Typography id={NO_LEARNERS_MESSAGE_ID} variant="body1">
            No learners to show for {contract.name} yet.
          </Typography>
        ) : noCourses ? (
          <Typography id={NO_COURSES_MESSAGE_ID} variant="body1">
            No courses to show for {contract.name}. Progress appears here for
            the courses in its programs.
          </Typography>
        ) : (
          <ResultsSection>
            <AsOfRow>
              <SectionFreshness
                asOf={learnerTotalQuery.data?.as_of}
                isLoading={learnerTotalQuery.isPending}
                isError={learnerTotalQuery.isError}
              />
            </AsOfRow>
            <ControlsRow>
              <SectionHeader
                component="h2"
                title="Learner results"
                description={
                  gridQuery.isError || learnerTotalQuery.isError
                    ? undefined
                    : gridQuery.data && totalLearners !== null
                      ? `${gridQuery.data.total_count} of ${totalLearners} learners`
                      : "Loading…"
                }
                asOfPlacement="external"
              />
              <ControlsRight ref={controlsRef}>
                <StyledSearchInput
                  placeholder="Search name or email"
                  value={searchQuery}
                  size="medium"
                  onChange={(event) =>
                    setSearchQuery(
                      event.target.value.slice(0, SEARCH_MAX_LENGTH),
                    )
                  }
                  onClear={clearSearch}
                  onSubmit={() => {}}
                />
                {showModuleFilter ? (
                  <ModulesSelect
                    options={courseOptions}
                    value={activeGridModules}
                    onChange={handleModulesChange}
                    error={coursesFailed}
                    limitRefused={limitRefused}
                    announcement={modulesAnnouncement}
                    onMenuClose={() => {
                      clearTimeout(refusalTimer.current)
                      setLimitRefused(false)
                      setModulesAnnouncement("")
                    }}
                  />
                ) : null}
                <StatusSelect
                  value={activeStatus}
                  options={statusOptions}
                  onChange={handleStatusChange}
                  unavailable={
                    statusAvailable
                      ? undefined
                      : coursesQuery.isPending
                        ? "loading"
                        : coursesFailed
                          ? "modulesFailed"
                          : "noModule"
                  }
                />
                <VisuallyHidden role="status" aria-atomic="true">
                  {statusAnnouncement}
                </VisuallyHidden>
                <NeedsAttentionCheckbox
                  checked={activeNeedsAttention}
                  onChange={(checked) => {
                    setStatusAnnouncement("")
                    setNeedsAttentionOnly(checked)
                  }}
                  unavailable={!needsAttentionAvailable}
                />
                <Button
                  variant="tertiary"
                  size="medium"
                  onClick={handleClearAll}
                  style={{
                    visibility: hasActiveFilters ? "visible" : "hidden",
                  }}
                >
                  Clear filters
                </Button>
              </ControlsRight>
            </ControlsRow>

            {actionResult ? (
              <Alert
                severity={actionResult.severity}
                closable
                onClose={() => setActionResult(null)}
              >
                {actionResult.message}
              </Alert>
            ) : null}

            <ProgressGrid
              filters={gridFilters}
              query={gridQuery}
              columns={columns}
              coursesFailed={coursesFailed}
              coursesFetching={coursesQuery.isFetching}
              onRetryCourses={() => coursesQuery.refetch()}
              page={page}
              onPageChange={setPage}
              emptyMessage={emptyMessage}
            />
          </ResultsSection>
        )}
      </Stack>
    </Page>
  )
}

const ContractLearnersPage: React.FC<ContractLearnersPageProps> = (props) => {
  const flagsSettled = useFeatureFlagsSettled()
  const enabled = useFeatureFlag(FeatureFlags.B2BLearnerAnalytics)

  if (!flagsSettled) {
    return (
      <Page>
        <Stack gap="24px">
          <Skeleton width="280px" height="48px" />
          <Skeleton width="100%" height="400px" />
        </Stack>
      </Page>
    )
  }
  if (!enabled) throw new ForbiddenError("Not enabled.")

  return <ContractLearnersPageInternal {...props} />
}

export default ContractLearnersPage
export type { ContractLearnersPageProps }
