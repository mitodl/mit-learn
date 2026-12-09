import { useCallback, useEffect, useMemo, useState } from "react"
import { useAppSearchParams } from "@/common/useAppSearchParams"
import {
  CONTRACT_LEARNERS_VIEWS,
  LEARNERS_PAGE_STATUSES,
  type ContractLearnersView,
  type LearnersPageStatus,
} from "@/common/urls"

const ALL = "all" as const
const SEARCH_DEBOUNCE_MS = 300
/** Past this, a page number is a typo or a hand-edited link, and its offset would overflow what the API accepts. */
const MAX_PAGE = 10_000
/** Matches the API's cap on `search`; truncated rather than sent as-is, since a long paste would otherwise 422 and read as "Something went wrong loading learner data" — 422 isn't in the error-boundary set. */
const SEARCH_MAX_LENGTH = 254
/** The `/learners` endpoint rejects more `course_readable_id` values than this. */
const MAX_GRID_MODULES = 50

const isStatus = (value: string | null): value is LearnersPageStatus =>
  (LEARNERS_PAGE_STATUSES as readonly (string | null)[]).includes(value)
const isView = (value: string | null): value is ContractLearnersView =>
  (CONTRACT_LEARNERS_VIEWS as readonly (string | null)[]).includes(value)

/**
 * The learner directory's filters and page. Page, Overall status view, status and
 * modules live in the URL; the search text deliberately does not,
 * because it is a learner's name or email and the URL is recorded by PostHog
 * and Sentry. The module filter is multi-select, so it is a repeated `modules`
 * param. Every URL change is one `history.replaceState`, which Next feeds into
 * `useSearchParams` without a server round trip (the app is `force-dynamic`,
 * so `router.replace` would re-render the route on every filter change). A
 * changed filter or search lands on page 1, unless it leaves the rows as they
 * were.
 */
const useLearnerFilters = () => {
  const params = useAppSearchParams()

  const update = useCallback(
    (updates: Record<string, string | string[] | null>) => {
      const next = new URLSearchParams(window.location.search)
      for (const [key, value] of Object.entries(updates)) {
        next.delete(key)
        for (const item of [value ?? []].flat()) {
          if (item) next.append(key, item)
        }
      }
      const query = next.toString()
      window.history.replaceState(
        null,
        "",
        `${window.location.pathname}${query ? `?${query}` : ""}${window.location.hash}`,
      )
    },
    [],
  )

  const statusParam = params.get("status")
  const statusFilter = isStatus(statusParam) ? statusParam : ALL
  const showParam = params.get("show")
  const showView = isView(showParam) ? showParam : ALL
  const gridModulesKey = [...new Set(params.getAll("modules"))].join("\n")
  const gridModules = useMemo(
    () => (gridModulesKey ? gridModulesKey.split("\n") : []),
    [gridModulesKey],
  )
  const parsedPage = parseInt(params.get("page") ?? "", 10)
  const page =
    Number.isSafeInteger(parsedPage) && parsedPage > 0 && parsedPage <= MAX_PAGE
      ? parsedPage
      : 1

  const [searchQuery, setSearchQuery] = useState("")
  const [debouncedSearch, setDebouncedSearch] = useState("")

  useEffect(() => {
    if (searchQuery === debouncedSearch) return
    const id = setTimeout(() => {
      setDebouncedSearch(searchQuery.slice(0, SEARCH_MAX_LENGTH))
      update({ page: null })
    }, SEARCH_DEBOUNCE_MS)
    return () => clearTimeout(id)
  }, [searchQuery, debouncedSearch, update])

  const setStatusFilter = useCallback(
    (value: string) =>
      update({ status: value === ALL ? null : value, page: null }),
    [update],
  )
  const setShowView = useCallback(
    (value: string) =>
      update({ show: value === ALL ? null : value, page: null }),
    [update],
  )

  return {
    page,
    setPage: (next: number) => update({ page: next > 1 ? String(next) : null }),
    searchQuery,
    setSearchQuery,
    clearSearch: () => {
      setSearchQuery("")
      setDebouncedSearch("")
      update({ page: null })
    },
    debouncedSearch,
    statusFilter,
    setStatusFilter,
    showView,
    setShowView,
    gridModules,
    /** The Learners page refuses a partial selection past the API's cap; the slice keeps any other caller to it. */
    setGridModules: (values: string[], { keepPage = false } = {}) =>
      update({
        modules: values.slice(0, MAX_GRID_MODULES),
        ...(keepPage ? {} : { page: null }),
      }),
    clearAll: () => {
      setSearchQuery("")
      setDebouncedSearch("")
      update({
        show: null,
        status: null,
        modules: null,
        page: null,
      })
    },
  }
}

export { ALL, MAX_GRID_MODULES, SEARCH_MAX_LENGTH, useLearnerFilters }
