import React from "react"
import { renderWithProviders, screen, user, within } from "@/test-utils"
import { act, fireEvent, waitFor } from "@testing-library/react"
import { makeRequest, setMockResponse } from "api/test-utils"
import {
  factories as mitxFactories,
  urls as mitxUrls,
} from "api/mitxonline-test-utils"
import {
  factories as analyticsFactories,
  urls as analyticsUrls,
} from "api/analytics-test-utils"
import { useFeatureFlag } from "@/common/useFeatureFlag"
import { allowConsoleErrors } from "ol-test-utilities"
import { ForbiddenError } from "@/common/errors"
import { useFeatureFlagsSettled } from "@/common/useFeatureFlagsSettled"
import {
  ALL_MODULES,
  contractAnalyticsView,
  contractLearnersView,
} from "@/common/urls"
import ContractLearnersPage from "./ContractLearnersPage"

jest.mock("@/common/useFeatureFlag")

jest.mock("@/common/analytics/posthog", () => ({
  capturePostHog: jest.fn(),
  initPostHog: jest.fn(),
}))

jest.mock("@/common/useFeatureFlagsSettled")
const mockedUseFeatureFlagsSettled = jest.mocked(useFeatureFlagsSettled)
const mockedUseFeatureFlag = jest.mocked(useFeatureFlag)

const ORG_UUID = "11111111-2222-3333-4444-555555555555"
const GRID_PAGE_SIZE = 25
const EXPORT_PAGE_SIZE = 100
const M5 = "course-v1:MITx+M5"
const M6 = "course-v1:MITx+M6"
const SHOW_UNAVAILABLE = "Select all courses to use this filter."
const STATUS_UNAVAILABLE_FOR_VIEW =
  "Set Overall status to All learners to use Status."

/** managerOrganizationsList reads `res.data.results`, so a bare array is not enough. */
const paginate = (orgs: unknown[]) => ({
  count: orgs.length,
  next: null,
  previous: null,
  results: orgs,
})

/** `closest` returns Element; testing-library's `within` wants an HTMLElement. */
const rowOf = (el: HTMLElement): HTMLElement =>
  el.closest<HTMLElement>('[role="row"]')!

const setup = () => {
  const contract = mitxFactories.contracts.contract()
  const org = mitxFactories.organizations.organization({
    contracts: [contract],
    sso_organization_id: ORG_UUID,
  })
  return { org, contract, orgSlug: org.slug.replace(/^org-/, "") }
}

/**
 * A managed org with no analytics org ID, so the page renders its chrome
 * without firing any analytics request.
 */
const setupUnqueryable = () => {
  const contract = mitxFactories.contracts.contract()
  const org = mitxFactories.organizations.organization({
    contracts: [contract],
    sso_organization_id: null,
  })
  setMockResponse.get(
    mitxUrls.organization.managerOrganizationsList(),
    paginate([org]),
  )
  return { org, contract, orgSlug: org.slug.replace(/^org-/, "") }
}

/**
 * The grid's columns and the Modules filter's options. Every queryable render
 * fires this; an unmocked request throws rather than resolving empty.
 */
const mockCourses = (
  contractId: number,
  runs = [
    analyticsFactories.course({
      course_readable_id: M5,
      course_title: "Module 5",
    }),
    analyticsFactories.course({
      course_readable_id: M6,
      course_title: "Module 6",
    }),
  ],
) => {
  setMockResponse.get(
    analyticsUrls.contracts.courses(ORG_UUID, contractId, { limit: 1000 }),
    analyticsFactories.envelope(runs),
  )
}

const mockGridPage = (
  contractId: number,
  offset: number,
  rows: ReturnType<typeof analyticsFactories.learnerRow>[],
  envelopeOverrides: Record<string, unknown> = {},
  extraParams: Record<string, unknown> = {},
  members: ReturnType<typeof analyticsFactories.learnersFromRows> = [],
) => {
  setMockResponse.get(
    analyticsUrls.contracts.learners(ORG_UUID, contractId, {
      limit: GRID_PAGE_SIZE,
      offset,
      ...extraParams,
    }),
    analyticsFactories.learnersEnvelope(
      [...analyticsFactories.learnersFromRows(rows), ...members],
      envelopeOverrides,
    ),
  )
}

/** A contract member with no enrollments, as `/learners` lists them. */
const memberNamed = (name: string) => ({
  learner_id: name,
  email: null,
  full_name: name,
  enrollments: [],
})

/**
 * Mocks everything but the grid's own pages, which each test adds after this
 * returns: no request fires until the org list resolves.
 */
const learnerTotalUrl = (contractId: number) =>
  analyticsUrls.contracts.learners(ORG_UUID, contractId, {
    limit: 1,
    offset: 0,
  })

const renderGrid = (url = "/", runs?: Parameters<typeof mockCourses>[1]) => {
  const { org, contract, orgSlug } = setup()
  const contractId = contract.id
  setMockResponse.get(
    mitxUrls.organization.managerOrganizationsList(),
    paginate([org]),
  )
  mockCourses(contractId, runs)
  setMockResponse.get(
    learnerTotalUrl(contractId),
    analyticsFactories.learnersEnvelope([], { total_count: 28 }),
  )
  const { location, queryClient } = renderWithProviders(
    <ContractLearnersPage orgSlug={orgSlug} contractSlug={contract.slug} />,
    { url },
  )
  return { contractId, orgSlug, contract, location, queryClient }
}

const learnerNamed = (name: string) =>
  analyticsFactories.learnerRow({
    full_name: name,
    course_readable_id: M5,
  })

const gridTable = () =>
  screen.getByRole("table", { name: "Learner progress by course" })

const pickStatus = async (label: string) => {
  await user.click(await screen.findByRole("combobox", { name: /^status/i }))
  await user.click(within(await screen.findByRole("listbox")).getByText(label))
}

const statusField = () => screen.getByRole("combobox", { name: /^status/i })

const showField = () =>
  screen.getByRole("combobox", { name: /^overall status/i })

const pickShow = async (label: string) => {
  await user.click(
    await screen.findByRole("combobox", { name: /^overall status/i }),
  )
  await user.click(within(await screen.findByRole("listbox")).getByText(label))
}

/**
 * Finds an option in an open menu by its text. `getByRole("option", { name })`
 * takes several ms per option in jsdom, which on a menu of 50+ courses is
 * enough to push a test past jest's timeout in CI; it's cheap on small menus.
 */
const optionByText = (listbox: HTMLElement, text: string) => {
  const option = within(listbox)
    .getByText(text)
    .closest<HTMLElement>('[role="option"]')
  if (!option) throw new Error(`"${text}" is not inside an option`)
  return option
}

/** Returns what the open menu announced; the rest of the page is aria-hidden while it's open. */
const toggleModule = async (name: string) => {
  await user.click(screen.getByRole("combobox", { name: /courses/i }))
  await user.click(
    within(await screen.findByRole("listbox")).getByRole("option", { name }),
  )
  const announcement = screen.getByRole("status").textContent
  await user.keyboard("{Escape}")
  return announcement
}

/** For a change that reloads the grid, whose count the open menu adds to its announcement. */
const toggleModuleUntil = async (name: string, announcement: string) => {
  await user.click(screen.getByRole("combobox", { name: /courses/i }))
  await user.click(
    within(await screen.findByRole("listbox")).getByRole("option", { name }),
  )
  await waitFor(() =>
    expect(screen.getByRole("status").textContent).toBe(announcement),
  )
  await user.keyboard("{Escape}")
}

/** A contract with one module has no Modules filter, so Status applies to that module. */
const oneModule = () => [
  analyticsFactories.course({
    course_readable_id: M5,
    course_title: "Module 5",
  }),
]

describe("ContractLearnersPage", () => {
  beforeEach(() => {
    mockedUseFeatureFlagsSettled.mockReturnValue(true)
    mockedUseFeatureFlag.mockReturnValue(true)
    setMockResponse.get(
      mitxUrls.userMe.get(),
      mitxFactories.user.user({ email: "manager@test.com" }),
    )
  })

  describe("access", () => {
    test("throws ForbiddenError when the learner analytics flag is off", () => {
      mockedUseFeatureFlag.mockReturnValue(false)
      allowConsoleErrors()

      expect(() =>
        renderWithProviders(
          <ContractLearnersPage orgSlug="acme" contractSlug="c1" />,
        ),
      ).toThrow(ForbiddenError)
    })

    test("opens with the learner analytics flag on, with the contract nav marking Learners current", async () => {
      const { contract, orgSlug } = setupUnqueryable()

      renderWithProviders(
        <ContractLearnersPage orgSlug={orgSlug} contractSlug={contract.slug} />,
      )

      const nav = await screen.findByRole("navigation", { name: "Contract" })
      expect(
        within(nav).getByRole("link", { name: "Learners" }),
      ).toHaveAttribute("aria-current", "page")
      expect(
        within(nav).getByRole("link", { name: "Analytics" }),
      ).toHaveAttribute("href", contractAnalyticsView(orgSlug, contract.slug))
    })

    test("denies access when the org is not one the user manages", async () => {
      setMockResponse.get(
        mitxUrls.organization.managerOrganizationsList(),
        paginate([]),
      )

      renderWithProviders(
        <ContractLearnersPage orgSlug="acme" contractSlug="c1" />,
      )

      await screen.findByText("Access denied")
    })

    test("404s when the contract slug does not resolve", async () => {
      const { org, orgSlug } = setup()
      setMockResponse.get(
        mitxUrls.organization.managerOrganizationsList(),
        paginate([org]),
      )

      renderWithProviders(
        <ContractLearnersPage orgSlug={orgSlug} contractSlug="nope" />,
      )

      await screen.findByText("Contract not found")
    })

    /**
     * No analytics endpoint is mocked, so a click that ignored `canQuery`
     * would hit an unmocked endpoint and report a misleading failure.
     */
    test("disables Export and skips the request when the org has no analytics org ID", async () => {
      const { contract, orgSlug } = setupUnqueryable()

      renderWithProviders(
        <ContractLearnersPage orgSlug={orgSlug} contractSlug={contract.slug} />,
      )

      const unavailableMessage = await screen.findByText(
        "Learner analytics is not available in this environment.",
      )
      const exportButton = screen.getByRole("button", {
        name: "Export learners",
      })
      expect(exportButton).toHaveAttribute("aria-disabled", "true")
      expect(exportButton).toHaveAttribute(
        "aria-describedby",
        unavailableMessage.id,
      )

      await user.click(exportButton)
      expect(
        screen.queryByText("Could not export learners. Please try again."),
      ).not.toBeInTheDocument()
    })
  })

  describe("page-level states", () => {
    test("shows an error state instead of the grid when the contract's learner count fails", async () => {
      const { contractId } = renderGrid()
      setMockResponse.get(
        learnerTotalUrl(contractId),
        "Internal Server Error",
        { code: 500 },
      )
      mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")])

      await screen.findByText("Something went wrong loading learner data.")
      expect(
        screen.getByRole("button", { name: "Try again" }),
      ).toBeInTheDocument()
      expect(
        screen.queryByRole("table", { name: "Learner progress by course" }),
      ).not.toBeInTheDocument()
      expect(screen.queryByText("No learners found.")).not.toBeInTheDocument()
    })

    test("says there are no learners to show in place of the grid when none are listed", async () => {
      const { contractId, contract } = renderGrid()
      setMockResponse.get(
        learnerTotalUrl(contractId),
        analyticsFactories.learnersEnvelope([], { total_count: 0 }),
      )
      mockGridPage(contractId, 0, [])

      const message = await screen.findByText(
        `No learners to show for ${contract.name} yet.`,
      )
      expect(
        screen.queryByRole("table", { name: "Learner progress by course" }),
      ).not.toBeInTheDocument()
      expect(
        screen.queryByRole("combobox", { name: /^status/i }),
      ).not.toBeInTheDocument()
      expect(screen.queryByText(/\d+ of \d+ learners/)).not.toBeInTheDocument()
      const exportButton = screen.getByRole("button", {
        name: "Export learners",
      })
      expect(exportButton).toHaveAttribute("aria-disabled", "true")
      expect(exportButton).toHaveAttribute("aria-describedby", message.id)
    })

    test("says there are no courses in place of the grid when none of the contract's courses is in a program", async () => {
      const { contractId, contract } = renderGrid("/", [])
      mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")])

      const message = await screen.findByText(
        `No courses to show for ${contract.name}. Progress appears here for the courses in its programs.`,
      )
      expect(
        screen.queryByRole("table", { name: "Learner progress by course" }),
      ).not.toBeInTheDocument()
      expect(
        screen.queryByRole("combobox", { name: /^status/i }),
      ).not.toBeInTheDocument()
      const exportButton = screen.getByRole("button", {
        name: "Export learners",
      })
      expect(exportButton).toHaveAttribute("aria-disabled", "true")
      expect(exportButton).toHaveAttribute("aria-describedby", message.id)
    })

    test("says the data is on its way when the warehouse has not loaded the contract", async () => {
      const { contractId, contract } = renderGrid()
      const notLoaded = [
        {
          detail: {
            code: "contract_not_loaded",
            message: "No analytics data has been loaded for contract yet",
          },
        },
        { code: 404 },
      ] as const
      for (const url of [
        analyticsUrls.contracts.learners(ORG_UUID, contractId, {
          limit: GRID_PAGE_SIZE,
          offset: 0,
        }),
        learnerTotalUrl(contractId),
        analyticsUrls.contracts.courses(ORG_UUID, contractId, {
          limit: 1000,
        }),
      ]) {
        setMockResponse.get(url, ...notLoaded)
      }

      const message = await screen.findByText(
        `Learner data for ${contract.name} will be available once it has been loaded. Please check back later.`,
      )
      expect(
        screen.queryByText("Something went wrong loading learner data."),
      ).not.toBeInTheDocument()
      const exportButton = screen.getByRole("button", {
        name: "Export learners",
      })
      expect(exportButton).toHaveAttribute("aria-disabled", "true")
      expect(exportButton).toHaveAttribute("aria-describedby", message.id)
    })
  })

  describe("the grid", () => {
    test("shows one row per learner with a column per module", async () => {
      const { contractId } = renderGrid()
      mockGridPage(contractId, 0, [
        analyticsFactories.learnerRow({
          learner_id: "a",
          email: "ada@example.com",
          full_name: "Ada Lovelace",
          course_readable_id: M5,
          completion_status: "passed",
        }),
        analyticsFactories.learnerRow({
          learner_id: "a",
          email: "ada@example.com",
          full_name: "Ada Lovelace",
          course_readable_id: M6,
          completion_status: "in_progress",
        }),
        analyticsFactories.learnerRow({
          learner_id: "b",
          email: "bob@example.com",
          full_name: "Bob Barker",
          course_readable_id: M5,
          completion_status: "not_started",
        }),
      ])

      const table = await screen.findByRole("table", {
        name: "Learner progress by course",
      })
      expect(
        await within(table).findByRole("columnheader", { name: "Module 5" }),
      ).toBeInTheDocument()
      expect(
        within(table).getByRole("columnheader", { name: "Module 6" }),
      ).toBeInTheDocument()

      const ada = rowOf(await within(table).findByText("Ada Lovelace"))
      expect(within(ada).getByText("Completed")).toBeInTheDocument()
      expect(within(ada).getByText("In progress")).toBeInTheDocument()

      const bob = rowOf(within(table).getByText("Bob Barker"))
      expect(within(bob).getByText("Not started")).toBeInTheDocument()
      expect(within(bob).getByText("N/A")).toBeInTheDocument()
      expect(within(bob).getByText("No activity")).toBeInTheDocument()
      expect(within(table).getAllByRole("row")).toHaveLength(3)
    })

    test("makes a module header focusable once a resize clamps its title", async () => {
      const resizeCallbacks = new Map<Element, () => void>()
      const OriginalResizeObserver = window.ResizeObserver
      window.ResizeObserver = class {
        constructor(private callback: () => void) {}
        observe(el: Element) {
          resizeCallbacks.set(el, this.callback)
        }
        unobserve() {}
        disconnect() {}
      } as unknown as typeof ResizeObserver
      try {
        const { contractId } = renderGrid()
        mockGridPage(contractId, 0, [
          analyticsFactories.learnerRow({ course_readable_id: M5 }),
        ])
        const header = await screen.findByRole("columnheader", {
          name: "Module 5",
        })
        expect(header).not.toHaveAttribute("tabindex")

        Object.defineProperty(header, "scrollHeight", { value: 90 })
        Object.defineProperty(header, "clientHeight", { value: 60 })
        act(() => resizeCallbacks.get(header)?.())

        expect(header).toHaveAttribute("tabindex", "0")
      } finally {
        window.ResizeObserver = OriginalResizeObserver
      }
    })

    test("marks inactive modules and shows the learner's latest activity", async () => {
      const { contractId } = renderGrid()
      mockGridPage(contractId, 0, [
        analyticsFactories.learnerRow({
          learner_id: "a",
          email: "ada@example.com",
          full_name: "Ada Lovelace",
          course_readable_id: M5,
          completion_status: "in_progress",
          last_active_on: "2026-09-30",
          needs_attention: true,
          is_inactive: true,
        }),
        analyticsFactories.learnerRow({
          learner_id: "a",
          email: "ada@example.com",
          full_name: "Ada Lovelace",
          course_readable_id: M6,
          completion_status: "not_started",
          last_active_on: "2026-08-01",
          needs_attention: true,
        }),
      ])

      const ada = rowOf(await screen.findByText("Ada Lovelace"))
      expect(
        within(ada).getByText("Last active Sep 30, 2026"),
      ).toBeInTheDocument()
      expect(within(ada).getAllByText(/, Not active 30\+ days/)).toHaveLength(1)
      expect(within(ada).queryByText(/, Not started/)).not.toBeInTheDocument()
    })

    test("shows content progress under started modules only", async () => {
      const { contractId } = renderGrid()
      const ada = {
        learner_id: "a",
        email: "ada@example.com",
        full_name: "Ada Lovelace",
      }
      mockGridPage(contractId, 0, [
        analyticsFactories.learnerRow({
          ...ada,
          course_readable_id: M5,
          completion_status: "in_progress",
          content_progress: 0.45,
        }),
        analyticsFactories.learnerRow({
          ...ada,
          course_readable_id: M6,
          completion_status: "not_started",
          content_progress: 0.1,
        }),
      ])

      const row = rowOf(await screen.findByText("Ada Lovelace"))
      expect(within(row).getByText(/^45%/)).toHaveTextContent("45% complete")
      expect(within(row).queryByText(/^10%/)).not.toBeInTheDocument()
      expect(
        within(screen.getByRole("list", { name: "Legend" })).getByText(
          "Percent shows content completed, not grade",
        ),
      ).toBeInTheDocument()
    })

    test("shadows the pinned learner column only once the grid has scrolled", async () => {
      const { contractId } = renderGrid()
      mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")])

      const learnerCell = (await screen.findByText("Ada Lovelace")).closest(
        '[role="rowheader"]',
      )!
      expect(learnerCell).toHaveStyle({ boxShadow: "none" })

      const region = screen.getByRole("region", {
        name: /Learner progress by course/,
      })
      fireEvent.scroll(region, { target: { scrollLeft: 40 } })
      expect(learnerCell).not.toHaveStyle({ boxShadow: "none" })

      fireEvent.scroll(region, { target: { scrollLeft: 0 } })
      expect(learnerCell).toHaveStyle({ boxShadow: "none" })
    })

    test("drops the pinned column's shadow when the grid returns after no matches", async () => {
      const { contractId } = renderGrid("/", oneModule())
      mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")])
      mockGridPage(
        contractId,
        0,
        [],
        {},
        { completion_status: ["not_started"] },
      )

      const scrolledCell = (await screen.findByText("Ada Lovelace")).closest(
        '[role="rowheader"]',
      )!
      fireEvent.scroll(
        screen.getByRole("region", { name: /Learner progress by course/ }),
        { target: { scrollLeft: 40 } },
      )
      expect(scrolledCell).not.toHaveStyle({ boxShadow: "none" })
      await pickStatus("Not started")
      await screen.findByText("No learners match this filter.", {
        ignore: "[role=status]",
      })
      await pickStatus("All learners")

      const learnerCell = (await screen.findByText("Ada Lovelace")).closest(
        '[role="rowheader"]',
      )!
      expect(learnerCell).toHaveStyle({ boxShadow: "none" })
    })

    test("says how many of the contract's learners match", async () => {
      const { contractId } = renderGrid()
      mockGridPage(contractId, 0, [
        analyticsFactories.learnerRow({
          learner_id: "a",
          full_name: "Ada",
        }),
        analyticsFactories.learnerRow({
          learner_id: "b",
          full_name: "Bob",
        }),
      ])

      expect(await screen.findByText("2 of 28 learners")).toBeInTheDocument()
    })

    test("drops the learner count, rather than loading forever, when the grid fails", async () => {
      const { contractId } = renderGrid()
      setMockResponse.get(
        analyticsUrls.contracts.learners(ORG_UUID, contractId, {
          limit: GRID_PAGE_SIZE,
          offset: 0,
        }),
        "Internal Server Error",
        { code: 500 },
      )

      expect(await screen.findByRole("alert")).toHaveTextContent(
        "Something went wrong loading learner data.",
      )
      expect(screen.queryByText("Loading…")).not.toBeInTheDocument()
      expect(screen.queryByText(/\d+ of \d+ learners/)).not.toBeInTheDocument()
    })

    /** `/learners` lists every member when no status is asked for; it already leaves out learners it can't share. */
    test("lists members with no enrollments, Not enrolled in every module, without asking for a status", async () => {
      const { contractId } = renderGrid()
      mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")], {}, {}, [
        memberNamed("Bob Barker"),
      ])

      const bob = rowOf(await screen.findByText("Bob Barker"))
      expect(within(bob).getAllByText("N/A")).toHaveLength(2)
      expect(within(bob).getAllByText(", not enrolled")).toHaveLength(2)
      await screen.findByText("2 of 28 learners")

      const learnerRequests = makeRequest.mock.calls
        .map(([{ url }]) => new URL(url, "http://localhost"))
        .filter(({ pathname }) => pathname.split("/").includes("learners"))
      expect(learnerRequests.length).toBeGreaterThan(0)
      expect(
        learnerRequests.some(({ searchParams }) =>
          searchParams.has("completion_status"),
        ),
      ).toBe(false)
      expect(
        makeRequest.mock.calls.some(([{ url }]) =>
          url.includes("learner-progress"),
        ),
      ).toBe(false)
    })

    test("puts each learner's entry under its course, whichever run it shows", async () => {
      const { contractId } = renderGrid()
      mockGridPage(contractId, 0, [
        analyticsFactories.learnerRow({
          learner_id: "a",
          full_name: "Ada Lovelace",
          course_readable_id: M5,
          courserun_readable_id: "course-v1:MITx+M5+2025_C695",
          completion_status: "certified",
        }),
        analyticsFactories.learnerRow({
          learner_id: "b",
          full_name: "Bob Barker",
          course_readable_id: M5,
          courserun_readable_id: "course-v1:MITx+M5+2026",
          completion_status: "in_progress",
        }),
      ])

      const ada = rowOf(await screen.findByText("Ada Lovelace"))
      const bob = rowOf(screen.getByText("Bob Barker"))
      expect(
        within(gridTable())
          .getAllByRole("columnheader")
          .map((header) => header.textContent),
      ).toEqual(["Learner", "Module 5", "Module 6"])
      expect(within(ada).getAllByRole("cell")[0]).toHaveTextContent(
        "Certificate",
      )
      expect(within(bob).getAllByRole("cell")[0]).toHaveTextContent(
        "In progress",
      )
    })

    test("requests the next page of learners by offset", async () => {
      const { contractId } = renderGrid()
      mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")], {
        total_count: 30,
      })
      mockGridPage(contractId, GRID_PAGE_SIZE, [learnerNamed("Zed Zimmer")], {
        total_count: 30,
      })

      expect(await screen.findByText("Ada Lovelace")).toBeInTheDocument()

      const pagination = within(
        gridTable().closest("div[role=region]")!.parentElement!,
      )
      await user.click(pagination.getByRole("button", { name: /page 2/i }))

      expect(await screen.findByText("Zed Zimmer")).toBeInTheDocument()
      expect(screen.queryByText("Ada Lovelace")).not.toBeInTheDocument()
    })
  })

  describe("the learner summary panel", () => {
    const ada = (
      overrides: Parameters<typeof analyticsFactories.learnerRow>[0],
    ) =>
      analyticsFactories.learnerRow({
        learner_id: "a",
        email: "ada@example.com",
        full_name: "Ada Lovelace",
        ...overrides,
      })

    /** A `<dt>`'s value is its `<dd>` sibling; the column-reverse layout is visual only. */
    const statValue = (container: HTMLElement, label: string) =>
      within(container).getByText(label, { selector: "dt" })
        .nextElementSibling as HTMLElement

    const openSummary = async () => {
      await user.click(
        await screen.findByRole("button", { name: /Ada Lovelace/ }),
      )
      return screen.findByRole("dialog", { name: "Ada Lovelace" })
    }

    test("sums a consented learner's activity and shows each module's counts", async () => {
      const { contractId } = renderGrid()
      mockGridPage(contractId, 0, [
        ada({
          course_readable_id: M5,
          completion_status: "passed",
          content_progress: 1,
          last_active_on: "2026-09-12",
          days_active: 3,
          videos_watched: 10,
          problems_attempted: 0,
          chatbot_interactions: 2,
        }),
        ada({
          course_readable_id: M6,
          completion_status: "in_progress",
          content_progress: 0.4,
          last_active_on: "2026-09-30",
          is_inactive: true,
          days_active: 5,
          videos_watched: 7,
          problems_attempted: 0,
          chatbot_interactions: 1,
        }),
      ])

      const dialog = await openSummary()

      const progress = within(dialog).getByRole("region", { name: "Progress" })
      expect(statValue(progress, "Completed")).toHaveTextContent("1 of 2")
      expect(statValue(progress, "Not enrolled")).toHaveTextContent("0")
      expect(statValue(progress, "Last activity")).toHaveTextContent(
        "Sep 30, 2026",
      )

      const activity = within(dialog).getByRole("region", {
        name: "Activity across courses",
      })
      expect(
        within(activity).queryByText("Days active", { selector: "dt" }),
      ).not.toBeInTheDocument()
      expect(statValue(activity, "Videos watched")).toHaveTextContent("17")
      expect(statValue(activity, "Problems attempted")).toHaveTextContent("0")
      expect(statValue(activity, "Chatbot interactions")).toHaveTextContent("3")

      const modules = within(
        within(dialog).getByRole("region", { name: "Courses" }),
      ).getAllByRole("listitem")
      expect(modules[0]).toHaveTextContent("Completed 100%")
      expect(modules[0]).not.toHaveTextContent("not active")
      expect(modules[1]).toHaveTextContent(
        "In progress 40%, not active 30+ days, last active Sep 30, 2026",
      )
      expect(statValue(modules[1], "Days active")).toHaveTextContent("5")
      expect(statValue(modules[1], "Videos watched")).toHaveTextContent("7")
      expect(
        within(dialog).getByText(/Activity is counted once per day/),
      ).toBeInTheDocument()
    })

    test("counts Completed over the selected modules only", async () => {
      const { contractId } = renderGrid(`/?modules=${encodeURIComponent(M6)}`)
      mockGridPage(contractId, 0, [
        ada({ course_readable_id: M5, completion_status: "passed" }),
        ada({ course_readable_id: M6, completion_status: "in_progress" }),
      ])

      const dialog = await openSummary()

      const progress = within(dialog).getByRole("region", { name: "Progress" })
      expect(statValue(progress, "Completed")).toHaveTextContent("0 of 1")
      expect(
        within(
          within(dialog).getByRole("region", { name: "Courses" }),
        ).getAllByRole("listitem"),
      ).toHaveLength(1)
    })

    test("shows refetched counts while the panel stays open", async () => {
      const { contractId, queryClient } = renderGrid()
      mockGridPage(contractId, 0, [
        ada({ course_readable_id: M5, videos_watched: 4 }),
      ])

      const dialog = await openSummary()
      const activity = within(dialog).getByRole("region", {
        name: "Activity across courses",
      })
      expect(statValue(activity, "Videos watched")).toHaveTextContent("4")

      mockGridPage(contractId, 0, [
        ada({ course_readable_id: M5, videos_watched: 9 }),
      ])
      await act(async () => {
        await queryClient.refetchQueries()
      })

      await waitFor(() => {
        expect(statValue(activity, "Videos watched")).toHaveTextContent("9")
      })
      expect(screen.getByRole("dialog", { name: "Ada Lovelace" })).toBe(dialog)
    })

    test("closes on Escape and returns focus to the learner", async () => {
      const { contractId } = renderGrid()
      mockGridPage(contractId, 0, [ada({ course_readable_id: M5 })])

      await openSummary()
      await user.keyboard("{Escape}")

      await waitFor(() => {
        expect(screen.queryByRole("dialog")).not.toBeInTheDocument()
      })
      expect(screen.getByRole("button", { name: /Ada Lovelace/ })).toHaveFocus()
    })
  })

  describe("the Modules filter", () => {
    test("lists courses in the order the API sends them, not alphabetically", async () => {
      const { contractId } = renderGrid("/", [
        analyticsFactories.course({
          course_readable_id: M6,
          course_title: "Introduction",
        }),
        analyticsFactories.course({
          course_readable_id: M5,
          course_title: "Applications",
        }),
      ])
      mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")])

      await screen.findByText("Ada Lovelace")
      await user.click(screen.getByRole("combobox", { name: /courses/i }))
      expect(
        within(await screen.findByRole("listbox"))
          .getAllByRole("option")
          .map((option) => option.textContent),
      ).toEqual(["Select all", "Introduction", "Applications"])
    })

    /** Picking courses one at a time stops at the API's 50, so past it only Select all reaches every course. */
    test("selects every course in one step with Select all, past the API's 50-course cap", async () => {
      const runs = Array.from({ length: 52 }, (_, index) =>
        analyticsFactories.course({
          course_readable_id: `course-v1:MITx+M${index}`,
          course_title: `Course ${index}`,
        }),
      )
      const { contractId, location } = renderGrid("/", runs)
      mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")])

      await screen.findByText("Ada Lovelace")
      await user.click(screen.getByRole("combobox", { name: /courses/i }))
      const selectAll = optionByText(
        await screen.findByRole("listbox"),
        "Select all",
      )
      expect(selectAll).toHaveAttribute("aria-selected", "false")
      await user.click(selectAll)
      expect(screen.getByRole("status")).toHaveTextContent(
        "Showing 52 of 52 courses.",
      )
      await user.keyboard("{Escape}")

      expect(location.current.searchParams.getAll("modules")).toEqual([
        ALL_MODULES,
      ])
      expect(
        screen.getByRole("combobox", { name: /courses\s*, 52 selected/i }),
      ).toBeInTheDocument()
      await user.click(showField())
      expect(
        within(await screen.findByRole("listbox")).getByRole("option", {
          name: "Completed all courses",
        }),
      ).not.toHaveAttribute("aria-disabled")
    })

    test("clears every course when Select all is chosen again", async () => {
      const { contractId, location } = renderGrid(`/?modules=${ALL_MODULES}`)
      mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")])

      await screen.findByText("Ada Lovelace")
      await user.click(screen.getByRole("combobox", { name: /courses/i }))
      const selectAll = within(await screen.findByRole("listbox")).getByRole(
        "option",
        { name: "Select all" },
      )
      expect(selectAll).toHaveAttribute("aria-selected", "true")
      await user.click(selectAll)
      expect(screen.getByRole("status")).toHaveTextContent(
        "No courses selected. Showing all 2 courses.",
      )
      await user.click(selectAll)
      expect(screen.getByRole("status")).toHaveTextContent(
        "Showing 2 of 2 courses.",
      )
      await user.click(selectAll)
      expect(screen.getByRole("status")).toHaveTextContent(
        "No courses selected. Showing all 2 courses.",
      )
      await user.keyboard("{Escape}")

      expect(location.current.searchParams.getAll("modules")).toEqual([])
      expect(statusField()).toHaveTextContent("Select a course first")
    })

    test("toggles the focused course with Space, but not with the Space that opens it", async () => {
      const { contractId, location } = renderGrid()
      mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")])

      await screen.findByText("Ada Lovelace")
      act(() => screen.getByRole("combobox", { name: /courses/i }).focus())
      await user.keyboard(" ")
      const listbox = await screen.findByRole("listbox")
      for (const option of within(listbox).getAllByRole("option")) {
        expect(option).toHaveAttribute("aria-selected", "false")
      }

      await user.keyboard("{ArrowDown}")
      const course = within(listbox).getByRole("option", { name: "Module 5" })
      expect(course).toHaveFocus()
      await user.keyboard(" ")
      expect(course).toHaveAttribute("aria-selected", "true")
      expect(screen.getByRole("status")).toHaveTextContent(
        "Showing 1 of 2 courses.",
      )
      await user.keyboard(" ")
      expect(course).toHaveAttribute("aria-selected", "false")
      expect(screen.getByRole("status")).toHaveTextContent(
        "No courses selected. Showing all 2 courses.",
      )
      await user.keyboard("{ArrowUp} ")
      expect(screen.getByRole("status")).toHaveTextContent(
        "Showing 2 of 2 courses.",
      )
      await user.keyboard("{Escape}")

      expect(location.current.searchParams.getAll("modules")).toEqual([
        ALL_MODULES,
      ])
    })

    test("leaves a Space typed into a typeahead search to the search", async () => {
      const { contractId } = renderGrid()
      mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")])

      await screen.findByText("Ada Lovelace")
      await user.click(screen.getByRole("combobox", { name: /courses/i }))
      const listbox = await screen.findByRole("listbox")
      await user.keyboard("module 6")

      expect(
        within(listbox).getByRole("option", { name: "Module 6" }),
      ).toHaveFocus()
      for (const option of within(listbox).getAllByRole("option")) {
        expect(option).toHaveAttribute("aria-selected", "false")
      }
      expect(screen.getByRole("status")).toBeEmptyDOMElement()
    })

    test("lets typeahead find the next course right after Space toggles one", async () => {
      const { contractId } = renderGrid()
      mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")])

      await screen.findByText("Ada Lovelace")
      await user.click(screen.getByRole("combobox", { name: /courses/i }))
      const listbox = await screen.findByRole("listbox")
      await user.keyboard("{ArrowDown} module 6")

      expect(
        within(listbox).getByRole("option", { name: "Module 5" }),
      ).toHaveAttribute("aria-selected", "true")
      const next = within(listbox).getByRole("option", { name: "Module 6" })
      expect(next).toHaveFocus()
      expect(next).toHaveAttribute("aria-selected", "false")
    })

    describe("past the API's 50-course cap", () => {
      const LIMIT_TEXT =
        "Select up to 50 courses, or use Select all to include all 52."
      const runs = Array.from({ length: 52 }, (_, index) =>
        analyticsFactories.course({
          course_readable_id: `course-v1:MITx+M${index}`,
          course_title: `Course ${String(index).padStart(2, "0")}`,
        }),
      )
      const ids = runs.map(({ course_readable_id: id }) => id)

      /** Unchecking one course after Select all would leave 51, which the URL would cut to 50. */
      test("keeps every course when one is unchecked after Select all", async () => {
        const { contractId, location } = renderGrid(
          `/?modules=${ALL_MODULES}`,
          runs,
        )
        mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")])

        await screen.findByText("Ada Lovelace")
        expect(
          screen.getByRole("combobox", { name: /courses/i }),
        ).toHaveAccessibleDescription(LIMIT_TEXT)
        await user.click(screen.getByRole("combobox", { name: /courses/i }))
        const listbox = await screen.findByRole("listbox")
        await user.click(optionByText(listbox, "Course 01"))
        expect(await screen.findByRole("tooltip")).toHaveTextContent(LIMIT_TEXT)
        await waitFor(() =>
          expect(screen.getByRole("status")).toHaveTextContent(LIMIT_TEXT),
        )

        /** Records each text the region holds, whatever the timing of the refill. */
        const region = screen.getByRole("status")
        const texts: string[] = []
        const observer = new MutationObserver(() =>
          texts.push(region.textContent ?? ""),
        )
        observer.observe(region, {
          childList: true,
          subtree: true,
          characterData: true,
        })
        await user.click(optionByText(listbox, "Course 02"))
        await waitFor(() => expect(texts).toContain(LIMIT_TEXT))
        observer.disconnect()
        expect(texts.slice(0, 2)).toEqual(["", LIMIT_TEXT])
        await user.keyboard("{Escape}")
        await waitFor(() =>
          expect(screen.queryByRole("tooltip")).not.toBeInTheDocument(),
        )

        expect(location.current.searchParams.getAll("modules")).toEqual([
          ALL_MODULES,
        ])
        expect(
          screen.getByRole("combobox", { name: /courses\s*, 52 selected/i }),
        ).toBeInTheDocument()
      })

      test("explains the limit in a tooltip on an info icon", async () => {
        const { contractId } = renderGrid("/", runs)
        mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")])

        await screen.findByText("Ada Lovelace")
        const info = screen.getByLabelText(LIMIT_TEXT)
        await user.hover(info)
        expect(await screen.findByRole("tooltip")).toHaveTextContent(LIMIT_TEXT)
        await user.unhover(info)
        await user.click(screen.getByRole("combobox", { name: /courses/i }))
        await user.keyboard("{Escape}")
        await user.tab()
        expect(info).toHaveFocus()
      })

      test("has no limit info on a contract with 50 courses or fewer", async () => {
        const { contractId } = renderGrid("/", runs.slice(0, 50))
        mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")])

        await screen.findByText("Ada Lovelace")
        expect(
          screen.queryByLabelText(/Select up to 50 courses/),
        ).not.toBeInTheDocument()
        expect(
          screen.getByRole("combobox", { name: /courses/i }),
        ).not.toHaveAccessibleDescription()
      })

      test("makes unchecked courses unavailable once 50 are selected", async () => {
        const modules = ids
          .slice(0, 50)
          .map((id) => `modules=${encodeURIComponent(id)}`)
          .join("&")
        const { contractId } = renderGrid(`/?${modules}`, runs)
        mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")])

        await screen.findByText("Ada Lovelace")
        await user.click(screen.getByRole("combobox", { name: /courses/i }))
        const listbox = await screen.findByRole("listbox")
        const optionOf = (text: string) => optionByText(listbox, text)
        expect(optionOf("Course 50")).toHaveAttribute("aria-disabled", "true")
        expect(optionOf("Course 50")).toHaveAccessibleDescription(LIMIT_TEXT)
        expect(optionOf("Course 49")).not.toHaveAttribute("aria-disabled")
        expect(optionOf("Course 49")).not.toHaveAccessibleDescription()
        expect(optionOf("Select all")).not.toHaveAttribute("aria-disabled")

        await user.keyboard("{End}")
        expect(optionOf("Course 51")).toHaveFocus()
        await user.keyboard(" ")
        expect(optionOf("Course 51")).toHaveAttribute("aria-selected", "false")
        expect(screen.getByRole("status")).toBeEmptyDOMElement()
      })
    })

    /** With no status, every learner has a status in every module, so a module selection can't leave anyone out. */
    test("narrows the columns, and keeps every learner, when no status is selected", async () => {
      const { contractId, location } = renderGrid()
      mockGridPage(contractId, 0, [
        analyticsFactories.learnerRow({
          learner_id: "a",
          full_name: "Ada Lovelace",
          course_readable_id: M5,
        }),
      ])

      await screen.findByText("Ada Lovelace")

      await user.click(screen.getByRole("combobox", { name: /courses/i }))
      const option = within(await screen.findByRole("listbox")).getByRole(
        "option",
        { name: "Module 6" },
      )
      await user.click(option)
      expect(option).toHaveAttribute("aria-selected", "true")
      await user.keyboard("{Escape}")

      expect(location.current.searchParams.getAll("modules")).toEqual([M6])
      const ada = rowOf(screen.getByText("Ada Lovelace"))
      expect(within(ada).getByText("N/A")).toBeInTheDocument()
      const table = gridTable()
      expect(
        within(table).getByRole("columnheader", { name: "Module 6" }),
      ).toBeInTheDocument()
      expect(
        within(table).queryByRole("columnheader", { name: "Module 5" }),
      ).not.toBeInTheDocument()
      expect(
        screen.getByRole("combobox", { name: /courses/i }),
      ).toHaveAccessibleName(/^Courses\s*, 1 selected$/)
      expect(
        screen.getByRole("combobox", { name: /courses/i }),
      ).toHaveTextContent("Module 6")

      await user.click(screen.getByRole("combobox", { name: /courses/i }))
      await user.click(
        within(await screen.findByRole("listbox")).getByRole("option", {
          name: "Module 5",
        }),
      )
      await user.keyboard("{Escape}")

      const combobox = screen.getByRole("combobox", { name: /courses/i })
      expect(combobox).toHaveAccessibleName(/^Courses\s*, 2 selected$/)
      expect(combobox).toHaveTextContent("Selected2")
    })

    /** Links saved while the columns were runs carry run ids, which match no course. */
    test("drops module ids in the URL that aren't courses on the contract, such as run ids", async () => {
      const { contractId } = renderGrid(
        `/?modules=${encodeURIComponent(M5)}&modules=${encodeURIComponent(`${M6}+2026`)}&status=in_progress`,
      )
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Ada Lovelace")],
        {},
        { completion_status: ["in_progress"], course_readable_id: [M5] },
      )

      expect(await screen.findByText("Ada Lovelace")).toBeInTheDocument()
      expect(
        within(gridTable()).queryByRole("columnheader", { name: "Module 6" }),
      ).not.toBeInTheDocument()
    })

    test("dates the learner's last activity from the selected modules only", async () => {
      const { contractId } = renderGrid(`/?modules=${encodeURIComponent(M6)}`)
      const ada = { learner_id: "a", full_name: "Ada Lovelace" }
      mockGridPage(contractId, 0, [
        analyticsFactories.learnerRow({
          ...ada,
          course_readable_id: M5,
          completion_status: "in_progress",
          last_active_on: "2026-09-30",
        }),
        analyticsFactories.learnerRow({
          ...ada,
          course_readable_id: M6,
          completion_status: "in_progress",
          last_active_on: "2026-08-01",
        }),
      ])

      const row = rowOf(await screen.findByText("Ada Lovelace"))
      expect(
        within(row).getByText("Last active Aug 1, 2026"),
      ).toBeInTheDocument()
    })

    test("is hidden, and ignores modules in the URL, when the contract has one module", async () => {
      const { contractId } = renderGrid(`/?modules=${encodeURIComponent(M5)}`, [
        analyticsFactories.course({
          course_readable_id: M5,
          course_title: "Module 5",
        }),
      ])
      mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")])

      await screen.findByText("Ada Lovelace")
      expect(
        screen.queryByRole("combobox", { name: /courses/i }),
      ).not.toBeInTheDocument()
    })

    /**
     * The grid shows its own retry alert for the same failure; this pins the
     * field's message to the field for a screen reader user.
     */
    test("marks the field when its options fail to load", async () => {
      const { contractId } = renderGrid()
      setMockResponse.get(
        analyticsUrls.contracts.courses(ORG_UUID, contractId, {
          limit: 1000,
        }),
        "Internal Server Error",
        { code: 500 },
      )
      mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")])

      const message = await screen.findByText(
        "Couldn't load courses. Reload to try again.",
      )
      expect(
        screen.getByRole("combobox", { name: /courses/i }),
      ).toHaveAttribute("aria-describedby", expect.stringContaining(message.id))
    })
  })

  describe("the Status filter", () => {
    test("follows Modules in the DOM, so tab and reading order match the screen", async () => {
      const { contractId } = renderGrid()
      mockGridPage(contractId, 0, [learnerNamed("Everyone")])

      await screen.findByText("Everyone")
      const modules = screen.getByRole("combobox", { name: /courses/i })
      expect(
        modules.compareDocumentPosition(statusField()) &
          Node.DOCUMENT_POSITION_FOLLOWING,
      ).toBeTruthy()
    })

    test("is unavailable but still reachable, and says why, until a module is selected", async () => {
      const { contractId, location } = renderGrid()
      mockGridPage(contractId, 0, [learnerNamed("Everyone")])
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Completed In Module 6")],
        {},
        {
          completion_status: ["passed", "certified"],
          course_readable_id: [M6],
        },
      )

      await screen.findByText("Everyone")
      const status = statusField()
      expect(status).toHaveAttribute("aria-disabled", "true")
      expect(status).toHaveAttribute("tabindex", "0")
      expect(status).toHaveTextContent("Select a course first")
      expect(status).toHaveAccessibleDescription(
        "Select a course to filter by status.",
      )

      await user.click(status)
      expect(status).toHaveFocus()
      expect(screen.queryByRole("listbox")).not.toBeInTheDocument()
      for (const key of ["{ArrowDown}", "{Enter}", " "]) {
        await user.keyboard(key)
        expect(screen.queryByRole("listbox")).not.toBeInTheDocument()
      }
      /** `false` means the default was prevented, so the key doesn't scroll the page. */
      for (const key of [" ", "ArrowUp", "ArrowDown", "Enter"]) {
        expect(fireEvent.keyDown(status, { key })).toBe(false)
      }

      await toggleModule("Module 6")
      await waitFor(() =>
        expect(statusField()).not.toHaveAttribute("aria-disabled"),
      )
      expect(statusField()).toHaveTextContent("All learners")
      expect(statusField()).not.toHaveAccessibleDescription()

      await pickStatus("Completed")
      await screen.findByText("Completed In Module 6")
      expect(location.current.search).toBe(
        `?modules=${encodeURIComponent(M6)}&status=passed`,
      )
    })

    test("stays unavailable while the modules load", async () => {
      const runs =
        Promise.withResolvers<ReturnType<typeof analyticsFactories.envelope>>()
      const { contractId } = renderGrid()
      setMockResponse.get(
        analyticsUrls.contracts.courses(ORG_UUID, contractId, {
          limit: 1000,
        }),
        runs.promise,
      )
      mockGridPage(contractId, 0, [learnerNamed("Everyone")])

      const status = await screen.findByRole("combobox", { name: /^status/i })
      expect(status).toHaveAttribute("aria-disabled", "true")
      expect(status).toHaveAttribute("aria-busy", "true")
      expect(status).toHaveTextContent("Loading…")
      expect(status).toHaveAccessibleDescription(
        "Status needs this contract's courses, which are loading.",
      )

      await act(async () => {
        runs.resolve(analyticsFactories.envelope(oneModule()))
      })
      await waitFor(() =>
        expect(statusField()).not.toHaveAttribute("aria-disabled"),
      )
      expect(statusField()).not.toHaveAttribute("aria-busy")
    })

    test("says why it's unavailable when the modules fail to load", async () => {
      const { contractId } = renderGrid()
      setMockResponse.get(
        analyticsUrls.contracts.courses(ORG_UUID, contractId, {
          limit: 1000,
        }),
        "Internal Server Error",
        { code: 500 },
      )
      mockGridPage(contractId, 0, [learnerNamed("Everyone")])

      await screen.findByText("Couldn't load courses. Reload to try again.")
      expect(statusField()).toHaveAttribute("aria-disabled", "true")
      expect(statusField()).toHaveTextContent("Unavailable")
      expect(statusField()).toHaveAccessibleDescription(
        "Status needs this contract's courses, which couldn't load.",
      )
    })

    test("resets to All learners when the last module is cleared, and says so", async () => {
      const { contractId, location } = renderGrid(
        `/?modules=${encodeURIComponent(M6)}&status=passed`,
      )
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Completed In Module 6")],
        {},
        {
          completion_status: ["passed", "certified"],
          course_readable_id: [M6],
        },
      )
      mockGridPage(contractId, 0, [learnerNamed("Everyone")])

      await screen.findByText("Completed In Module 6")
      expect(statusField()).toHaveTextContent("Completed")

      await toggleModuleUntil(
        "Module 6",
        "Status filter cleared. No courses selected. Showing all 2 courses. 1 learner.",
      )
      await screen.findByText("Everyone")
      expect(location.current.search).toBe("")
      expect(statusField()).toHaveAttribute("aria-disabled", "true")

      expect(await toggleModule("Module 6")).toBe("Showing 1 of 2 courses.")
    })

    test("adds the reloaded grid's learner count to the open menu's announcement", async () => {
      const { contractId } = renderGrid(
        `/?modules=${encodeURIComponent(M6)}&status=passed`,
      )
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Completed In Module 6")],
        {},
        {
          completion_status: ["passed", "certified"],
          course_readable_id: [M6],
        },
      )
      const everyModule =
        Promise.withResolvers<
          ReturnType<typeof analyticsFactories.learnersEnvelope>
        >()
      setMockResponse.get(
        analyticsUrls.contracts.learners(ORG_UUID, contractId, {
          limit: GRID_PAGE_SIZE,
          offset: 0,
          completion_status: ["passed", "certified"],
        }),
        everyModule.promise,
      )

      await screen.findByText("Completed In Module 6")
      await user.click(screen.getByRole("combobox", { name: /courses/i }))
      await user.click(
        within(await screen.findByRole("listbox")).getByRole("option", {
          name: "Module 5",
        }),
      )
      expect(screen.getByRole("status")).toHaveTextContent(
        /^Showing 2 of 2 courses\.$/,
      )

      await act(async () => {
        everyModule.resolve(
          analyticsFactories.learnersEnvelope(
            analyticsFactories.learnersFromRows([
              learnerNamed("Completed A"),
              learnerNamed("Completed B"),
            ]),
          ),
        )
      })
      await waitFor(() =>
        expect(screen.getByRole("status")).toHaveTextContent(
          /^Showing 2 of 2 courses\. 2 learners\.$/,
        ),
      )
    })

    test("reads the count in a reopened menu when the reload lands after reopening", async () => {
      const { contractId } = renderGrid(
        `/?modules=${encodeURIComponent(M6)}&status=passed`,
      )
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Completed In Module 6")],
        {},
        {
          completion_status: ["passed", "certified"],
          course_readable_id: [M6],
        },
      )
      const everyModule =
        Promise.withResolvers<
          ReturnType<typeof analyticsFactories.learnersEnvelope>
        >()
      setMockResponse.get(
        analyticsUrls.contracts.learners(ORG_UUID, contractId, {
          limit: GRID_PAGE_SIZE,
          offset: 0,
          completion_status: ["passed", "certified"],
        }),
        everyModule.promise,
      )

      await screen.findByText("Completed In Module 6")
      await toggleModule("Module 5")
      await user.click(screen.getByRole("combobox", { name: /courses/i }))
      await screen.findByRole("listbox")
      expect(screen.getByRole("status")).toBeEmptyDOMElement()

      await act(async () => {
        everyModule.resolve(
          analyticsFactories.learnersEnvelope(
            analyticsFactories.learnersFromRows([
              learnerNamed("Completed A"),
              learnerNamed("Completed B"),
            ]),
          ),
        )
      })
      await waitFor(() =>
        expect(screen.getByRole("status").textContent).toBe("2 learners."),
      )
    })

    test("reads the count when a Courses change beats the grid's first load", async () => {
      const { contractId } = renderGrid(
        `/?modules=${encodeURIComponent(M6)}&status=passed`,
      )
      const firstLoad =
        Promise.withResolvers<
          ReturnType<typeof analyticsFactories.learnersEnvelope>
        >()
      setMockResponse.get(
        analyticsUrls.contracts.learners(ORG_UUID, contractId, {
          limit: GRID_PAGE_SIZE,
          offset: 0,
          completion_status: ["passed", "certified"],
          course_readable_id: [M6],
        }),
        firstLoad.promise,
      )
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Completed A"), learnerNamed("Completed B")],
        {},
        { completion_status: ["passed", "certified"] },
      )

      await user.click(
        await screen.findByRole("combobox", { name: /courses/i }),
      )
      await user.click(
        await within(await screen.findByRole("listbox")).findByRole("option", {
          name: "Module 5",
        }),
      )
      await waitFor(() =>
        expect(screen.getByRole("status").textContent).toBe(
          "Showing 2 of 2 courses. 2 learners.",
        ),
      )
    })

    test("reads the grid's empty message when the reload finds no learners", async () => {
      const { contractId } = renderGrid(
        `/?modules=${encodeURIComponent(M6)}&status=passed`,
      )
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Completed In Module 6")],
        {},
        {
          completion_status: ["passed", "certified"],
          course_readable_id: [M6],
        },
      )
      mockGridPage(
        contractId,
        0,
        [],
        {},
        { completion_status: ["passed", "certified"] },
      )

      await screen.findByText("Completed In Module 6")
      await toggleModuleUntil(
        "Module 5",
        "Showing 2 of 2 courses. No learners match this filter.",
      )
    })

    /** With no status, the rows don't change, so the grid has nothing new to announce. */
    test("announces a module change and keeps the page when it only picks columns", async () => {
      const { contractId, location } = renderGrid("/?page=2")
      mockGridPage(contractId, GRID_PAGE_SIZE, [learnerNamed("Second Page")], {
        total_count: 30,
      })

      await screen.findByText("Second Page")
      expect(await toggleModule("Module 6")).toBe("Showing 1 of 2 courses.")

      expect(location.current.searchParams.get("page")).toBe("2")
      expect(location.current.searchParams.getAll("modules")).toEqual([M6])
      expect(screen.getByText("Second Page")).toBeInTheDocument()

      await user.click(screen.getByRole("combobox", { name: /courses/i }))
      expect(screen.getByRole("status")).toBeEmptyDOMElement()
    })

    test("sends the page back to 1 when a module change narrows the learners", async () => {
      const { contractId, location } = renderGrid(
        `/?page=2&modules=${ALL_MODULES}&status=not_started`,
      )
      mockGridPage(
        contractId,
        GRID_PAGE_SIZE,
        [learnerNamed("Second Page")],
        { total_count: 30 },
        { completion_status: ["not_started"] },
      )
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Not Started In Module 5")],
        {},
        { completion_status: ["not_started"], course_readable_id: [M5] },
      )

      await screen.findByText("Second Page")
      await toggleModule("Module 6")

      await screen.findByText("Not Started In Module 5")
      expect(location.current.searchParams.get("page")).toBeNull()
    })

    /** An old link or bookmark, from before Status needed a module. */
    test("drops a status a link carries without a module", async () => {
      const { contractId, location } = renderGrid("/?status=passed")
      mockGridPage(contractId, 0, [learnerNamed("Everyone")])

      await screen.findByText("Everyone")
      await waitFor(() => expect(location.current.search).toBe(""))
      expect(statusField()).toHaveTextContent("Select a course first")
    })

    test("applies with no module selected when the contract has one module", async () => {
      const { contractId, location } = renderGrid(
        "/?status=passed",
        oneModule(),
      )
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Completed Learner")],
        {},
        { completion_status: ["passed", "certified"] },
      )

      await screen.findByText("Completed Learner")
      expect(statusField()).not.toHaveAttribute("aria-disabled")
      expect(statusField()).not.toHaveAccessibleDescription()
      expect(statusField()).toHaveTextContent("Completed")
      expect(location.current.search).toBe("?status=passed")
      const gridStatuses = makeRequest.mock.calls
        .map(([{ url }]) => new URL(url, "http://localhost"))
        .filter(
          ({ pathname, searchParams }) =>
            pathname.split("/").includes("learners") &&
            searchParams.get("limit") === String(GRID_PAGE_SIZE),
        )
        .map(({ searchParams }) => searchParams.getAll("completion_status"))
      expect(gridStatuses).toEqual([["passed", "certified"]])
    })

    test("offers no Certificate or Consent withheld option, and Completed matches passed and certified", async () => {
      const { contractId } = renderGrid("/", oneModule())
      mockGridPage(contractId, 0, [learnerNamed("Everyone")])
      mockGridPage(
        contractId,
        0,
        [
          analyticsFactories.learnerRow({
            learner_id: "p",
            full_name: "Passed",
            completion_status: "passed",
          }),
          analyticsFactories.learnerRow({
            learner_id: "c",
            full_name: "Certified",
            completion_status: "certified",
          }),
        ],
        {},
        { completion_status: ["passed", "certified"] },
      )

      await screen.findByText("Everyone")

      await user.click(
        await screen.findByRole("combobox", { name: /^status/i }),
      )
      const listbox = await screen.findByRole("listbox")
      expect(
        within(listbox)
          .getAllByRole("option")
          .map((option) => option.textContent),
      ).toEqual([
        "All learners",
        "Not enrolled",
        "Not started",
        "In progress",
        "In progress, not active 30+ days",
        "Completed",
      ])
      await user.click(within(listbox).getByText("Completed"))

      await screen.findByText("Passed")
      await screen.findByText("Certified")
    })

    test("Not enrolled asks for members missing an enrollment in a selected module", async () => {
      const { contractId, location } = renderGrid(
        `/?modules=${encodeURIComponent(M6)}`,
      )
      mockGridPage(contractId, 0, [learnerNamed("Everyone")])
      mockGridPage(
        contractId,
        0,
        [],
        {},
        { completion_status: ["not_enrolled"], course_readable_id: [M6] },
        [memberNamed("Bob Barker")],
      )

      await screen.findByText("Everyone")
      await pickStatus("Not enrolled")

      const bob = rowOf(await screen.findByText("Bob Barker"))
      expect(within(bob).getByText("N/A")).toBeInTheDocument()
      expect(location.current.searchParams.get("status")).toBe("not_enrolled")
    })

    test("In progress, not active 30+ days asks for in-progress courses with no activity for 30+ days", async () => {
      const { contractId, location } = renderGrid("/", oneModule())
      mockGridPage(contractId, 0, [learnerNamed("Everyone")])
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Quiet Learner")],
        {},
        { completion_status: ["in_progress_inactive"] },
      )

      await screen.findByText("Everyone")
      await pickStatus("In progress, not active 30+ days")

      await screen.findByText("Quiet Learner")
      expect(location.current.search).toBe("?status=in_progress_inactive")
      expect(
        makeRequest.mock.calls.some(([{ url }]) =>
          url.includes("needs_attention"),
        ),
      ).toBe(false)
    })

    /**
     * Not "No learners found." — that would read as if the contract has no
     * learners at all. The text also appears in the role="status" echo, which
     * the query ignores.
     */
    test("a status filter with no matches shows only a message that reads as a filter", async () => {
      const { contractId } = renderGrid("/", oneModule())
      mockGridPage(contractId, 0, [learnerNamed("Everyone")])
      mockGridPage(
        contractId,
        0,
        [],
        {},
        { completion_status: ["not_started"] },
      )

      await screen.findByText("Everyone")
      await pickStatus("Not started")

      await screen.findByText("No learners match this filter.", {
        ignore: "[role=status]",
      })
      expect(
        screen.queryByRole("table", { name: "Learner progress by course" }),
      ).not.toBeInTheDocument()
      expect(
        screen.queryByRole("list", { name: "Legend" }),
      ).not.toBeInTheDocument()
    })

    /** The last filter's empty result is still on screen, but its message no longer applies. */
    test("says it's loading, not that the contract is empty, while a cleared filter loads", async () => {
      const everyone =
        Promise.withResolvers<
          ReturnType<typeof analyticsFactories.learnersEnvelope>
        >()
      const { contractId } = renderGrid("/?status=not_started", oneModule())
      mockGridPage(
        contractId,
        0,
        [],
        {},
        { completion_status: ["not_started"] },
      )
      setMockResponse.get(
        analyticsUrls.contracts.learners(ORG_UUID, contractId, {
          limit: GRID_PAGE_SIZE,
          offset: 0,
        }),
        everyone.promise,
      )

      await screen.findByText("No learners match this filter.", {
        ignore: "[role=status]",
      })
      await pickStatus("All learners")

      expect(await screen.findByText("Loading learners")).toHaveAttribute(
        "role",
        "status",
      )
      expect(screen.queryByText("No learners found.")).not.toBeInTheDocument()
      expect(
        screen.queryByText("No learners match this filter."),
      ).not.toBeInTheDocument()

      await act(async () => {
        everyone.resolve(
          analyticsFactories.learnersEnvelope(
            analyticsFactories.learnersFromRows([learnerNamed("Ada Lovelace")]),
          ),
        )
      })
      await screen.findByText("Ada Lovelace")
    })
  })

  describe("the Overall status filter", () => {
    test("lists the views, and applies one with no course selected", async () => {
      const { contractId, location } = renderGrid()
      mockGridPage(contractId, 0, [learnerNamed("Everyone")])
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Finisher")],
        {},
        { completion_status: ["completed_in_all"] },
      )

      await screen.findByText("Everyone")
      expect(showField()).toHaveTextContent("All learners")
      expect(showField()).not.toHaveAccessibleDescription()
      await user.click(showField())
      expect(
        within(await screen.findByRole("listbox"))
          .getAllByRole("option")
          .map((option) => option.textContent),
      ).toEqual([
        "All learners",
        "Not enrolled in any course",
        "Completed all courses",
        "Not active in any course",
      ])
      await user.keyboard("{Escape}")

      await pickShow("Completed all courses")
      await screen.findByText("Finisher")
      expect(location.current.search).toBe("?show=completed_in_all")
    })

    /** The dashboard's tiles count with these same requests, so each list matches its tile. */
    test.each([
      { show: "not_enrolled_in_any", label: "Not enrolled in any course" },
      { show: "completed_in_all", label: "Completed all courses" },
      { show: "inactive_in_all", label: "Not active in any course" },
    ] as const)(
      "opens $label from the dashboard tile's link, for every course",
      async ({ show, label }) => {
        const { search } = new URL(
          contractLearnersView("org", "contract", { show }),
          "http://test",
        )
        const { contractId } = renderGrid(`/${search}`)
        mockGridPage(
          contractId,
          0,
          [learnerNamed("Match")],
          {},
          { completion_status: [show] },
        )

        await screen.findByText("Match")
        expect(showField()).toHaveTextContent(label)
      },
    )

    test("applies on a one-course contract, which has no Courses filter", async () => {
      const { contractId } = renderGrid(
        "/?show=not_enrolled_in_any",
        oneModule(),
      )
      mockGridPage(
        contractId,
        0,
        [],
        {},
        { completion_status: ["not_enrolled_in_any"] },
        [memberNamed("Bob Barker")],
      )

      await screen.findByText("Bob Barker")
      expect(showField()).toHaveTextContent("Not enrolled in any course")
    })

    test("is unavailable but still reachable, and says why, with a partial course selection", async () => {
      const { contractId, location } = renderGrid(
        `/?modules=${encodeURIComponent(M6)}`,
      )
      mockGridPage(contractId, 0, [learnerNamed("Everyone")])

      await screen.findByText("Everyone")
      const show = showField()
      expect(show).toHaveAttribute("aria-disabled", "true")
      expect(show).toHaveAttribute("tabindex", "0")
      expect(show).toHaveTextContent("Select all courses first")
      expect(show).toHaveAccessibleDescription(SHOW_UNAVAILABLE)
      await user.hover(show)
      expect(await screen.findByRole("tooltip")).toHaveTextContent(
        SHOW_UNAVAILABLE,
      )

      await user.click(show)
      expect(show).toHaveFocus()
      expect(screen.queryByRole("listbox")).not.toBeInTheDocument()
      for (const key of ["{ArrowDown}", "{Enter}", " "]) {
        await user.keyboard(key)
        expect(screen.queryByRole("listbox")).not.toBeInTheDocument()
      }
      expect(location.current.searchParams.has("show")).toBe(false)
    })

    test("is cleared when the courses narrow, and says so", async () => {
      const { contractId, location } = renderGrid("/?show=completed_in_all")
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Finisher")],
        {},
        { completion_status: ["completed_in_all"] },
      )
      mockGridPage(contractId, 0, [learnerNamed("Everyone")])

      await screen.findByText("Finisher")
      await toggleModuleUntil(
        "Module 6",
        "Overall status filter cleared. Showing 1 of 2 courses. 1 learner.",
      )

      await screen.findByText("Everyone")
      expect(location.current.searchParams.has("show")).toBe(false)
      expect(showField()).toHaveAttribute("aria-disabled", "true")
      expect(showField()).toHaveTextContent("Select all courses first")
    })

    test("makes Status unavailable but still reachable, and says why, while a view is active", async () => {
      const { contractId, location } = renderGrid(
        `/?modules=${ALL_MODULES}&status=passed`,
      )
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Completed Learner")],
        {},
        { completion_status: ["passed", "certified"] },
      )
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Quiet Learner")],
        {},
        { completion_status: ["inactive_in_all"] },
      )

      await screen.findByText("Completed Learner")
      await pickShow("Not active in any course")

      await screen.findByText("Quiet Learner")
      expect(screen.getByText("Status filter cleared.")).toHaveAttribute(
        "role",
        "status",
      )
      await waitFor(() =>
        expect(location.current.searchParams.has("status")).toBe(false),
      )
      expect(location.current.searchParams.get("show")).toBe("inactive_in_all")
      const status = statusField()
      expect(status).toHaveAttribute("aria-disabled", "true")
      expect(status).toHaveAttribute("tabindex", "0")
      expect(status).toHaveTextContent("Unavailable")
      expect(status).toHaveAccessibleDescription(STATUS_UNAVAILABLE_FOR_VIEW)
      await user.hover(status)
      expect(await screen.findByRole("tooltip")).toHaveTextContent(
        STATUS_UNAVAILABLE_FOR_VIEW,
      )
      expect(
        screen.getByRole("combobox", { name: /courses/i }),
      ).not.toHaveAttribute("aria-disabled")
    })

    test("is reset by Clear filters", async () => {
      const { contractId, location } = renderGrid("/?show=completed_in_all")
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Finisher")],
        {},
        { completion_status: ["completed_in_all"] },
      )
      mockGridPage(contractId, 0, [learnerNamed("Everyone")])

      await screen.findByText("Finisher")
      await user.click(screen.getByRole("button", { name: "Clear filters" }))

      await screen.findByText("Everyone")
      expect(location.current.search).toBe("")
    })
  })

  describe("URL state", () => {
    test("opens with the filters a link carries", async () => {
      const { contractId } = renderGrid(
        `/?modules=${encodeURIComponent(M5)}&modules=${encodeURIComponent(M6)}&status=in_progress_inactive`,
      )
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Ada Stale")],
        {},
        { completion_status: ["in_progress_inactive"] },
      )

      await screen.findByText("Ada Stale")
      expect(
        screen.getByRole("combobox", { name: /^status/i }),
      ).toHaveTextContent("In progress, not active 30+ days")
    })

    /** The API accepts at most 50 modules; every module is sent as no module filter instead. */
    test("selects every module for a dashboard link, past the API's 50-module cap", async () => {
      const runs = Array.from({ length: 51 }, (_, index) =>
        analyticsFactories.course({
          course_readable_id: `course-v1:MITx+M${index}`,
          course_title: `Module ${index}`,
        }),
      )
      const { contractId } = renderGrid(
        `/?modules=${ALL_MODULES}&status=passed`,
        runs,
      )
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Every Module Learner")],
        {},
        { completion_status: ["passed", "certified"] },
      )

      await screen.findByText("Every Module Learner")
      expect(statusField()).toHaveTextContent("Completed")
      expect(
        screen.getByRole("combobox", { name: /courses\s*, 51 selected/i }),
      ).toBeInTheDocument()
    })

    test("returns to every module when the last one is selected again, past the API's 50-module cap", async () => {
      const runs = Array.from({ length: 51 }, (_, index) =>
        analyticsFactories.course({
          course_readable_id: `course-v1:MITx+M${index}`,
          course_title: `Module ${String(index).padStart(2, "0")}`,
        }),
      )
      const ids = runs.map(({ course_readable_id: id }) => id)
      const { contractId, location } = renderGrid(
        `/?modules=${ALL_MODULES}&status=in_progress`,
        runs,
      )
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Every Module Learner")],
        {},
        { completion_status: ["in_progress"] },
      )
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Fifty Module Learner")],
        {},
        {
          completion_status: ["in_progress"],
          course_readable_id: ids.slice(1),
        },
      )
      /** Not `toggleModule`, whose `getByRole` lookup is slow on this 51-option menu. */
      const toggleFirstModule = async () => {
        await user.click(screen.getByRole("combobox", { name: /courses/i }))
        await user.click(
          optionByText(await screen.findByRole("listbox"), "Module 00"),
        )
        await user.keyboard("{Escape}")
      }

      await screen.findByText("Every Module Learner")
      await toggleFirstModule()
      await screen.findByText("Fifty Module Learner")
      expect(
        screen.getByRole("combobox", { name: /courses\s*, 50 selected/i }),
      ).toBeInTheDocument()

      await toggleFirstModule()
      await screen.findByText("Every Module Learner")
      expect(
        screen.getByRole("combobox", { name: /courses\s*, 51 selected/i }),
      ).toBeInTheDocument()
      expect(location.current.searchParams.getAll("modules")).toEqual([
        ALL_MODULES,
      ])
    })

    test("shows and requests the same 50 modules when a link selects more than 50 but not all", async () => {
      const runs = Array.from({ length: 52 }, (_, index) =>
        analyticsFactories.course({
          course_readable_id: `course-v1:MITx+M${index}`,
          course_title: `Module ${String(index).padStart(2, "0")}`,
        }),
      )
      const ids = runs.map(({ course_readable_id: id }) => id)
      const modules = ids
        .slice(0, 51)
        .map((id) => `modules=${encodeURIComponent(id)}`)
        .join("&")
      const { contractId } = renderGrid(`/?${modules}&status=in_progress`, runs)
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Capped Learner")],
        {},
        {
          completion_status: ["in_progress"],
          course_readable_id: ids.slice(0, 50),
        },
      )

      await screen.findByText("Capped Learner")
      expect(
        screen.getByRole("combobox", { name: /courses\s*, 50 selected/i }),
      ).toBeInTheDocument()
    })

    test("ignores filter values it does not recognize", async () => {
      const { contractId } = renderGrid(
        "/?status=bogus&modules=course-v1:Gone&show=bogus&page=-3",
      )
      mockGridPage(contractId, 0, [learnerNamed("Everyone")])

      await screen.findByText("Everyone")
      expect(statusField()).toHaveTextContent("Select a course first")
      expect(
        screen.getByRole("combobox", { name: /courses/i }),
      ).toHaveTextContent("All courses")
      expect(showField()).toHaveTextContent("All learners")
    })

    /**
     * `unknown` was the withheld-consent status. Learners who haven't consented
     * are never listed now, so an old link to them opens on everyone else.
     */
    test.each([
      { status: "constructor", reason: "an inherited object key" },
      { status: "unknown", reason: "the removed withheld-consent status" },
    ])("ignores a status that is $reason", async ({ status }) => {
      const { contractId } = renderGrid(`/?status=${status}`, oneModule())
      mockGridPage(contractId, 0, [learnerNamed("Everyone")])

      await screen.findByText("Everyone")
      expect(
        screen.getByRole("combobox", { name: /^status/i }),
      ).toHaveTextContent("All learners")
      expect(
        screen.queryByRole("button", { name: "Clear filters" }),
      ).not.toBeInTheDocument()
    })

    test("treats an out-of-range page in the URL as page 1", async () => {
      const { contractId } = renderGrid("/?page=99999999999999999999")
      mockGridPage(contractId, 0, [learnerNamed("Everyone")])

      await screen.findByText("Everyone")
    })

    test("moves a page past the end back to the last page", async () => {
      const { contractId, location } = renderGrid("/?page=999")
      mockGridPage(contractId, 998 * GRID_PAGE_SIZE, [], { total_count: 30 })
      mockGridPage(contractId, GRID_PAGE_SIZE, [learnerNamed("Last Page")], {
        total_count: 30,
      })

      await screen.findByText("Last Page")
      expect(location.current.searchParams.get("page")).toBe("2")
    })

    test("writes filter changes to the URL and sends the page back to 1", async () => {
      const { contractId, location } = renderGrid("/?page=2", oneModule())
      mockGridPage(contractId, GRID_PAGE_SIZE, [learnerNamed("Second Page")], {
        total_count: 30,
      })
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Not Started")],
        {},
        { completion_status: ["not_started"] },
      )
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Stale")],
        {},
        { completion_status: ["in_progress_inactive"] },
      )

      await screen.findByText("Second Page")
      expect(screen.getByText("Page 2 of 2")).toBeInTheDocument()

      await pickStatus("Not started")
      await screen.findByText("Not Started")
      expect(location.current.search).toBe("?status=not_started")

      await pickStatus("In progress, not active 30+ days")
      await screen.findByText("Stale")
      expect(location.current.search).toBe("?status=in_progress_inactive")
    })

    /** A learner's name or email would otherwise be recorded by PostHog and Sentry. */
    test("keeps the search text out of the URL", async () => {
      const { contractId, location } = renderGrid()
      mockGridPage(contractId, 0, [learnerNamed("Everyone")])
      mockGridPage(contractId, 0, [learnerNamed("Ada")], {}, { search: "ada" })

      await screen.findByText("Everyone")
      await user.type(
        screen.getByPlaceholderText("Search name or email"),
        "ada",
      )
      await screen.findByText("Ada")
      expect(location.current.search).toBe("")
    })

    test("Clear filters resets every filter and only shows while one is active", async () => {
      const { contractId, location } = renderGrid(
        `/?status=not_started&modules=${encodeURIComponent(M6)}`,
      )
      mockGridPage(contractId, 0, [learnerNamed("Everyone")])
      mockGridPage(
        contractId,
        0,
        [learnerNamed("Filtered")],
        {},
        {
          completion_status: ["not_started"],
          course_readable_id: [M6],
        },
      )
      await screen.findByText("Filtered")

      await user.click(screen.getByRole("button", { name: "Clear filters" }))

      await screen.findByText("Everyone")
      expect(screen.getByPlaceholderText("Search name or email")).toHaveFocus()
      expect(location.current.search).toBe("")
      expect(
        screen.queryByRole("button", { name: "Clear filters" }),
      ).not.toBeInTheDocument()
    })
  })

  describe("CSV export", () => {
    const mockAnchorClick = jest.fn()
    const mockCreateObjectURL = jest.fn().mockReturnValue("blob:fake-url")
    const mockRevokeObjectURL = jest.fn()

    beforeEach(() => {
      mockAnchorClick.mockClear()
      mockCreateObjectURL.mockClear()
      mockRevokeObjectURL.mockClear()
      URL.createObjectURL = mockCreateObjectURL
      URL.revokeObjectURL = mockRevokeObjectURL
      jest
        .spyOn(HTMLAnchorElement.prototype, "click")
        .mockImplementation(mockAnchorClick)
    })

    afterEach(() => {
      jest.restoreAllMocks()
    })

    const exportCsv = async () => {
      await user.click(
        await screen.findByRole("button", { name: "Export learners" }),
      )
      await waitFor(() => {
        expect(mockCreateObjectURL).toHaveBeenCalledWith(expect.any(Blob))
      })
      const blob = mockCreateObjectURL.mock.calls[0][0] as Blob
      return new Promise<string>((resolve, reject) => {
        const reader = new FileReader()
        reader.onload = () => resolve(reader.result as string)
        reader.onerror = reject
        reader.readAsText(blob)
      })
    }

    const mockExportPage = (
      contractId: number,
      offset: number,
      rows: Parameters<typeof mockGridPage>[2],
      envelopeOverrides: Record<string, unknown> = {},
      extraParams: Record<string, unknown> = {},
    ) =>
      mockGridPage(contractId, offset, rows, envelopeOverrides, {
        limit: EXPORT_PAGE_SIZE,
        ...extraParams,
      })

    test("writes one row per learner with each module's status and progress", async () => {
      const { contractId } = renderGrid()
      const ada = {
        learner_id: "a",
        email: "ada@example.com",
        full_name: "Ada Lovelace",
      }
      const rows = [
        analyticsFactories.learnerRow({
          ...ada,
          course_readable_id: M5,
          completion_status: "in_progress",
          content_progress: 0.9,
          last_active_on: "2026-09-30",
          needs_attention: true,
          is_inactive: true,
        }),
        analyticsFactories.learnerRow({
          ...ada,
          course_readable_id: M6,
          completion_status: "not_started",
          content_progress: 0.1,
          last_active_on: null,
          needs_attention: true,
        }),
        analyticsFactories.learnerRow({
          learner_id: "b",
          email: "bob@example.com",
          full_name: "Bob Barker",
          course_readable_id: M5,
          completion_status: "in_progress",
          content_progress: 0.35,
          last_active_on: null,
        }),
      ]
      mockGridPage(contractId, 0, rows)
      mockExportPage(contractId, 0, rows)
      await screen.findByText("Ada Lovelace")

      const csv = await exportCsv()

      expect(csv.split("\n")).toEqual([
        "Name,Email,Last activity,Module 5 status,Module 5 progress,Module 6 status,Module 6 progress",
        "Ada Lovelace,ada@example.com,2026-09-30,In progress (not active 30+ days),90%,Not started,",
        "Bob Barker,bob@example.com,,In progress,35%,Not enrolled,",
      ])
      expect(await screen.findByText("CSV download started.")).toBeVisible()
    })

    /**
     * Neither the unfiltered request nor the other module's columns are
     * mocked or expected, so an export that dropped a filter would fail.
     */
    test("carries the active filters and narrows the columns to the selected modules", async () => {
      const { contractId } = renderGrid(
        `/?status=not_started&modules=${encodeURIComponent(M6)}`,
      )
      const rows = [
        analyticsFactories.learnerRow({
          email: "ada@example.com",
          full_name: "Ada Lovelace",
          course_readable_id: M6,
          completion_status: "not_started",
        }),
      ]
      const filters = {
        completion_status: ["not_started"],
        course_readable_id: [M6],
      }
      mockGridPage(contractId, 0, rows, {}, filters)
      mockExportPage(contractId, 0, rows, {}, filters)
      await screen.findByText("Ada Lovelace")

      const csv = await exportCsv()

      expect(csv.split("\n")).toEqual([
        "Name,Email,Last activity,Module 6 status,Module 6 progress",
        "Ada Lovelace,ada@example.com,,Not started,",
      ])
    })

    test("fetches every page of learners in 100-learner pages, not just the one on screen", async () => {
      const { contractId } = renderGrid()
      mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")], {
        total_count: 250,
      })
      const pages = [["Ada Lovelace"], ["Bob Barker"], ["Cy Young"]] as const
      pages.forEach((names, index) =>
        mockExportPage(
          contractId,
          index * EXPORT_PAGE_SIZE,
          names.map(learnerNamed),
          { total_count: 250 },
        ),
      )
      await screen.findByText("Ada Lovelace")

      const csv = await exportCsv()

      const rows = csv.split("\n").slice(1)
      expect(rows.map((row) => row.split(",")[0])).toEqual([
        "Ada Lovelace",
        "Bob Barker",
        "Cy Young",
      ])
    })

    test("holds Export until the contract's modules load", async () => {
      const runs =
        Promise.withResolvers<ReturnType<typeof analyticsFactories.envelope>>()
      const { contractId } = renderGrid()
      setMockResponse.get(
        analyticsUrls.contracts.courses(ORG_UUID, contractId, {
          limit: 1000,
        }),
        runs.promise,
      )
      mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")])

      const exportButton = await screen.findByRole("button", {
        name: "Export learners",
      })
      expect(exportButton).toHaveAttribute("aria-disabled", "true")
      await user.click(exportButton)
      expect(exportButton).toHaveTextContent("Export learners")
      expect(mockCreateObjectURL).not.toHaveBeenCalled()

      await act(async () => {
        runs.resolve(
          analyticsFactories.envelope([
            analyticsFactories.course({
              course_readable_id: M5,
              course_title: "Module 5",
            }),
          ]),
        )
      })
      await screen.findByText("Ada Lovelace")
      expect(exportButton).toHaveAttribute("aria-disabled", "false")
    })

    test("says why Export is disabled when the modules fail to load", async () => {
      const { contractId } = renderGrid()
      setMockResponse.get(
        analyticsUrls.contracts.courses(ORG_UUID, contractId, {
          limit: 1000,
        }),
        "Internal Server Error",
        { code: 500 },
      )
      mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")])

      const exportButton = await screen.findByRole("button", {
        name: "Export learners",
      })
      await waitFor(() =>
        expect(exportButton).toHaveAccessibleDescription(
          "Export needs this contract's courses, which couldn't load.",
        ),
      )
      expect(exportButton).toHaveAttribute("aria-disabled", "true")
      expect(exportButton).toHaveAttribute("aria-busy", "false")
    })

    test("reports a failure instead of downloading a partial file", async () => {
      const { contractId } = renderGrid()
      mockGridPage(contractId, 0, [learnerNamed("Ada Lovelace")], {
        total_count: 150,
      })
      mockExportPage(contractId, 0, [learnerNamed("Ada Lovelace")], {
        total_count: 150,
      })
      setMockResponse.get(
        analyticsUrls.contracts.learners(ORG_UUID, contractId, {
          limit: EXPORT_PAGE_SIZE,
          offset: EXPORT_PAGE_SIZE,
        }),
        "Internal Server Error",
        { code: 500 },
      )
      await screen.findByText("Ada Lovelace")

      await user.click(screen.getByRole("button", { name: "Export learners" }))

      expect(
        await screen.findByText("Could not export learners. Please try again."),
      ).toBeInTheDocument()
      expect(mockCreateObjectURL).not.toHaveBeenCalled()
    })
  })
})
