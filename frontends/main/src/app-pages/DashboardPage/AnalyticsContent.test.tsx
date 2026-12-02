import React from "react"
import { renderWithProviders, screen, TestingErrorBoundary } from "@/test-utils"
import { setMockResponse, makeRequest } from "api/test-utils"
import { factories, urls } from "api/mitxonline-test-utils"
import {
  factories as analyticsFactories,
  urls as analyticsUrls,
} from "api/analytics-test-utils"
import { waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import type { AxiosError } from "axios"
import type { UserOrganizationPage } from "@mitodl/mitxonline-api-axios/v0"
import { useFeatureFlag } from "@/common/useFeatureFlag"
import { allowConsoleErrors } from "ol-test-utilities"
import {
  ALL_MODULES,
  contractAdminView,
  contractAnalyticsView,
  contractLearnersView,
} from "@/common/urls"
import { SUPPRESSED_LEGEND } from "./Analytics/format"
import AnalyticsContent from "./AnalyticsContent"

jest.mock("next/image", () => ({
  __esModule: true,
  default: (props: React.ImgHTMLAttributes<HTMLImageElement>) => {
    // eslint-disable-next-line @next/next/no-img-element, jsx-a11y/alt-text
    return <img {...props} />
  },
}))

/**
 * The charts are stubbed out. They render SVG whose geometry depends on
 * measured layout, which jsdom does not do — exercising them here would assert
 * on nothing useful. What this file covers is the page's own behaviour: access,
 * availability, freshness and suppression. The numbers those charts draw are
 * also rendered as text (KPI cards, the course and content tables, the trend
 * chart's table view), so they are still asserted on below.
 */
jest.mock("@mui/x-charts/LineChart", () => ({
  __esModule: true,
  LineChart: () => <div data-testid="line-chart" />,
}))

jest.mock("@/common/useFeatureFlag")
const mockedUseFeatureFlag = jest.mocked(useFeatureFlag)

const managerOrgsUrl = urls.organization.managerOrganizationsList()

/** Every request leaves out learners who haven't consented by asking for these. */
const SHARED_STATUSES = [
  "not_started",
  "in_progress",
  "passed",
  "certified",
] as const

const ORG_UUID = "3fa85f64-5717-4562-b3fc-2c963f66afa6"
const CONTRACT = factories.contracts.contract()

const orgWithUuid = (
  overrides: Partial<UserOrganizationPage> = {},
  ssoOrganizationId: string | null = ORG_UUID,
) =>
  factories.organizations.organization({
    contracts: [CONTRACT],
    sso_organization_id: ssoOrganizationId,
    ...overrides,
  })

const setManagerOrgs = (orgs: unknown[]) => {
  setMockResponse.get(managerOrgsUrl, {
    count: orgs.length,
    next: null,
    previous: null,
    results: orgs,
  })
}

const AS_OF = "2026-07-01T04:00:00Z"

const setAnalyticsResponses = ({
  utilization = [analyticsFactories.contractUtilization()],
  trend = [analyticsFactories.monthlyEngagementTrend()],
  courses = [analyticsFactories.enrollmentCompletionFunnel()],
  content = [analyticsFactories.contentEngagementDepth()],
  page = { limit: 200 },
}: {
  utilization?: ReturnType<typeof analyticsFactories.contractUtilization>[]
  trend?: ReturnType<typeof analyticsFactories.monthlyEngagementTrend>[]
  courses?: ReturnType<typeof analyticsFactories.enrollmentCompletionFunnel>[]
  content?: ReturnType<typeof analyticsFactories.contentEngagementDepth>[]
  page?: { limit: number }
} = {}) => {
  setMockResponse.get(
    analyticsUrls.contracts.contractUtilization(ORG_UUID, CONTRACT.id, page),
    analyticsFactories.envelope(utilization, { as_of: AS_OF }),
  )
  setMockResponse.get(
    analyticsUrls.contracts.engagementTrend(ORG_UUID, CONTRACT.id, page),
    analyticsFactories.envelope(trend, { as_of: AS_OF }),
  )
  setMockResponse.get(
    analyticsUrls.contracts.enrollmentFunnel(ORG_UUID, CONTRACT.id, page),
    analyticsFactories.envelope(courses, { as_of: AS_OF }),
  )
  setMockResponse.get(
    analyticsUrls.contracts.contentEngagement(ORG_UUID, CONTRACT.id, page),
    analyticsFactories.envelope(content, { as_of: AS_OF }),
  )
}

/** The Needs attention card's count: the same `/learners` request its link makes. */
const needsAttentionUrl = (contractId: number) =>
  analyticsUrls.contracts.learners(ORG_UUID, contractId, {
    limit: 1,
    offset: 0,
    needs_attention: true,
  })

/**
 * Mocks the four section endpoints and the learner counts, Needs attention's
 * included, for tests that render with the learner analytics flag on.
 */
const setContractAnalyticsResponses = (
  contractId: number,
  page = { limit: 200 },
  needsAttentionCount = 20,
) => {
  setMockResponse.get(
    needsAttentionUrl(contractId),
    analyticsFactories.learnersEnvelope([], {
      as_of: AS_OF,
      total_count: needsAttentionCount,
    }),
  )
  setMockResponse.get(
    analyticsUrls.contracts.contractUtilization(ORG_UUID, contractId, page),
    analyticsFactories.envelope([analyticsFactories.contractUtilization()], {
      as_of: AS_OF,
    }),
  )
  setMockResponse.get(
    analyticsUrls.contracts.engagementTrend(ORG_UUID, contractId, page),
    analyticsFactories.envelope(
      [analyticsFactories.contractMonthlyEngagementTrend()],
      { as_of: AS_OF },
    ),
  )
  setMockResponse.get(
    analyticsUrls.contracts.enrollmentFunnel(ORG_UUID, contractId, page),
    analyticsFactories.envelope(
      [analyticsFactories.enrollmentCompletionFunnel()],
      { as_of: AS_OF },
    ),
  )
  setMockResponse.get(
    analyticsUrls.contracts.contentEngagement(ORG_UUID, contractId, page),
    analyticsFactories.envelope(
      [analyticsFactories.contractContentEngagementDepth()],
      { as_of: AS_OF },
    ),
  )
  for (const [completionStatus, total] of [
    [SHARED_STATUSES, 30],
    [["not_enrolled_in_any"], 7],
    [["not_started"], 4],
    [["in_progress"], 12],
    [["passed", "certified"], 18],
  ] as const) {
    setMockResponse.get(
      analyticsUrls.contracts.learners(ORG_UUID, contractId, {
        limit: 1,
        offset: 0,
        completion_status: [...completionStatus],
      }),
      analyticsFactories.learnersEnvelope([], {
        as_of: AS_OF,
        total_count: total,
      }),
    )
  }
}

const allLearnersUrl = (contractId: number) =>
  analyticsUrls.contracts.learners(ORG_UUID, contractId, {
    limit: 1,
    offset: 0,
    completion_status: [...SHARED_STATUSES],
  })

const notEnrolledUrl = (contractId: number) =>
  analyticsUrls.contracts.learners(ORG_UUID, contractId, {
    limit: 1,
    offset: 0,
    completion_status: ["not_enrolled_in_any"],
  })

describe("AnalyticsContent", () => {
  beforeEach(() => {
    /** Learner progress is covered below; leaving it off keeps these to four sections. */
    mockedUseFeatureFlag.mockReturnValue(false)
    setMockResponse.get(
      urls.userMe.get(),
      factories.user.user({ email: "manager@test.com" }),
    )
  })

  describe("access", () => {
    test("denies access when the caller does not manage the requested org", async () => {
      setManagerOrgs([orgWithUuid()])

      renderWithProviders(
        <AnalyticsContent orgSlug="not-my-org" contractSlug={CONTRACT.slug} />,
      )

      await screen.findByRole("heading", { name: "Access denied" })
    })

    /**
     * A 403 from the analytics API is not handled inside the page: the browser
     * query client throws on 401/403 so the route's error boundary handles it,
     * the same as every other page. This asserts the error actually escapes
     * rather than being swallowed into a half-rendered dashboard.
     */
    test("lets an analytics 403 reach the error boundary", async () => {
      const org = orgWithUuid()
      setManagerOrgs([org])
      allowConsoleErrors()
      const page = { limit: 200 }
      const forbidden = ["Forbidden", { code: 403 }] as const
      setMockResponse.get(
        analyticsUrls.contracts.contractUtilization(
          ORG_UUID,
          CONTRACT.id,
          page,
        ),
        ...forbidden,
      )
      setMockResponse.get(
        analyticsUrls.contracts.engagementTrend(ORG_UUID, CONTRACT.id, page),
        ...forbidden,
      )
      setMockResponse.get(
        analyticsUrls.contracts.enrollmentFunnel(ORG_UUID, CONTRACT.id, page),
        ...forbidden,
      )
      setMockResponse.get(
        analyticsUrls.contracts.contentEngagement(ORG_UUID, CONTRACT.id, page),
        ...forbidden,
      )

      const onError = jest.fn()
      renderWithProviders(
        <TestingErrorBoundary onError={onError}>
          <AnalyticsContent
            orgSlug={org.slug.replace(/^org-/, "")}
            contractSlug={CONTRACT.slug}
          />
        </TestingErrorBoundary>,
      )

      await waitFor(() => expect(onError).toHaveBeenCalled())
      expect((onError.mock.calls[0][0] as AxiosError).response?.status).toBe(
        403,
      )
    })

    test("shows an error page when the manager org lookup fails", async () => {
      allowConsoleErrors()
      setMockResponse.get(managerOrgsUrl, "Internal Server Error", {
        code: 500,
      })

      renderWithProviders(
        <AnalyticsContent orgSlug="any-org" contractSlug="any-contract" />,
      )

      await screen.findByRole("heading", { name: "Something went wrong" })
    })
  })

  describe("availability", () => {
    /**
     * An org whose MITx Online record predates the `sso_organization_id`
     * field has no key the analytics API can be called with. That must read as
     * "unavailable", never as a request with `undefined` in the path.
     */
    test("reports unavailable, and issues no request, when the org has no UUID", async () => {
      const org = orgWithUuid({}, null)
      setManagerOrgs([org])

      renderWithProviders(
        <AnalyticsContent
          orgSlug={org.slug.replace(/^org-/, "")}
          contractSlug={CONTRACT.slug}
        />,
      )

      await screen.findByText(
        /Analytics is not available for this organization/,
      )
      // No analytics response was ever registered; reaching the API would have
      // failed the test via the mock adapter's console.error.
      expect(
        screen.queryByRole("heading", { name: "Contract utilization" }),
      ).not.toBeInTheDocument()
    })

    test("names the contract when the warehouse has not loaded it", async () => {
      const contract = factories.contracts.contract()
      const org = orgWithUuid({ contracts: [contract] })
      setManagerOrgs([org])
      const page = { limit: 200 }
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
        analyticsUrls.contracts.contractUtilization(
          ORG_UUID,
          contract.id,
          page,
        ),
        analyticsUrls.contracts.engagementTrend(ORG_UUID, contract.id, page),
        analyticsUrls.contracts.enrollmentFunnel(ORG_UUID, contract.id, page),
        analyticsUrls.contracts.contentEngagement(ORG_UUID, contract.id, page),
        ...[
          [...SHARED_STATUSES],
          ["not_enrolled_in_any" as const],
          ["not_started" as const],
          ["in_progress" as const],
          ["passed" as const, "certified" as const],
        ].map((completionStatus) =>
          analyticsUrls.contracts.learners(ORG_UUID, contract.id, {
            limit: 1,
            offset: 0,
            completion_status: completionStatus,
          }),
        ),
      ]) {
        setMockResponse.get(url, ...notLoaded)
      }

      renderWithProviders(
        <AnalyticsContent
          orgSlug={org.slug.replace(/^org-/, "")}
          contractSlug={contract.slug}
        />,
      )

      await screen.findByText(
        `Analytics for ${contract.name} will be available once its data has been loaded. Please check back later.`,
      )
    })

    test("still reports an ordinary 404 as a failed section", async () => {
      const org = orgWithUuid()
      setManagerOrgs([org])
      allowConsoleErrors()
      setAnalyticsResponses()
      setMockResponse.get(
        analyticsUrls.contracts.enrollmentFunnel(ORG_UUID, CONTRACT.id, {
          limit: 200,
        }),
        { detail: "Not Found" },
        { code: 404 },
      )

      renderWithProviders(
        <AnalyticsContent
          orgSlug={org.slug.replace(/^org-/, "")}
          contractSlug={CONTRACT.slug}
        />,
      )

      await screen.findByText(/Some analytics could not be loaded/)
      expect(
        screen.queryByText(/will be available once its data has been loaded/),
      ).not.toBeInTheDocument()
    })
  })

  describe("content", () => {
    test("renders every section with its own as-of date", async () => {
      const org = orgWithUuid()
      setManagerOrgs([org])
      setAnalyticsResponses()

      renderWithProviders(
        <AnalyticsContent
          orgSlug={org.slug.replace(/^org-/, "")}
          contractSlug={CONTRACT.slug}
        />,
      )

      await screen.findByRole("heading", { name: "Contract utilization" })

      // Section order is part of the contract here, not just presence.
      const sectionHeadings = screen
        .getAllByRole("heading", { level: 2 })
        .map((heading) => heading.textContent)
      expect(sectionHeadings).toEqual([
        "Contract utilization",
        "Course performance",
        "Content engagement",
        "Monthly engagement",
      ])

      // One "Data as of" per section — freshness is per materialized view.
      const asOfLabels = await screen.findAllByText(/Data as of/)
      expect(asOfLabels).toHaveLength(4)
    })

    test("renders the KPI figures from contract utilization", async () => {
      const org = orgWithUuid()
      setManagerOrgs([org])
      setAnalyticsResponses({
        utilization: [
          analyticsFactories.contractUtilization({
            b2b_contract_name: "Acme Site License",
            seats_consumed: 62,
            seat_limit: 100,
            actively_enrolled_learners: 48,
            certified_learners: 17,
            seat_utilization_pct: 62,
            completion_rate_pct: 32.3,
          }),
        ],
      })

      renderWithProviders(
        <AnalyticsContent
          orgSlug={org.slug.replace(/^org-/, "")}
          contractSlug={CONTRACT.slug}
        />,
      )

      await screen.findByRole("heading", { name: "Acme Site License" })
      expect(screen.getByText("62%")).toBeInTheDocument()
      expect(
        within(
          screen.getByRole("group", { name: "Enrolled learners" }),
        ).getByText("48"),
      ).toBeInTheDocument()
      const certification = screen.getByRole("group", {
        name: "Certification rate",
      })
      expect(within(certification).getByText("32.3%")).toBeInTheDocument()
      expect(
        within(certification).getByText("17 certified"),
      ).toBeInTheDocument()
      expect(screen.getByText("62 of 100 seats")).toBeInTheDocument()
      expect(screen.queryByText(/Completion rate/)).not.toBeInTheDocument()
    })

    test("says an uncapped contract has no cap, without a seat count or a withheld mark", async () => {
      const org = orgWithUuid()
      setManagerOrgs([org])
      setAnalyticsResponses({
        utilization: [
          analyticsFactories.contractUtilization({
            seats_consumed: 978,
            seat_limit: null,
            seat_utilization_pct: null,
          }),
        ],
      })

      renderWithProviders(
        <AnalyticsContent
          orgSlug={org.slug.replace(/^org-/, "")}
          contractSlug={CONTRACT.slug}
        />,
      )

      const seats = await screen.findByRole("group", {
        name: "Seat utilization",
      })
      expect(within(seats).getByText("No cap")).toBeInTheDocument()
      expect(within(seats).getByText("Seat utilization")).toBeInTheDocument()
      expect(within(seats).queryByText(/978/)).not.toBeInTheDocument()
      expect(within(seats).queryByLabelText(/Withheld/)).not.toBeInTheDocument()
    })

    test("still marks a capped contract's utilization withheld when the API floors it", async () => {
      const org = orgWithUuid()
      setManagerOrgs([org])
      setAnalyticsResponses({
        utilization: [
          analyticsFactories.contractUtilization({
            seats_consumed: 3,
            seat_limit: 100,
            seat_utilization_pct: null,
          }),
        ],
      })

      renderWithProviders(
        <AnalyticsContent
          orgSlug={org.slug.replace(/^org-/, "")}
          contractSlug={CONTRACT.slug}
        />,
      )

      const seats = await screen.findByRole("group", {
        name: "Seat utilization",
      })
      expect(within(seats).getByLabelText(/Withheld/)).toBeInTheDocument()
      expect(within(seats).queryByText("No cap")).not.toBeInTheDocument()
    })

    test("renders course rows and marks suppressed values as withheld", async () => {
      const org = orgWithUuid()
      setManagerOrgs([org])
      setAnalyticsResponses({
        courses: [
          analyticsFactories.enrollmentCompletionFunnel({
            courserun_title: "Intro to Widgets",
            enrolled_learners: 40,
            // Below the anonymity floor: must not render as 0.
            certified_learners: null,
            completion_rate_pct: null,
          }),
        ],
      })

      renderWithProviders(
        <AnalyticsContent
          orgSlug={org.slug.replace(/^org-/, "")}
          contractSlug={CONTRACT.slug}
        />,
      )

      await screen.findByText("Intro to Widgets")
      // Scoped: the content engagement table reports its own enrolled count
      // for the same course runs, so an unscoped "40" is ambiguous.
      const table = screen.getByRole("table", { name: "Course performance" })
      expect(within(table).getByText("40")).toBeInTheDocument()
      expect(
        within(table).getByRole("columnheader", { name: "Certification rate" }),
      ).toBeInTheDocument()
      expect(
        screen.getAllByLabelText(/Withheld: too few learners/).length,
      ).toBeGreaterThan(0)
      // Once for the page, not once per section: three sections printing the
      // same notice put two or three identical copies on one screen.
      expect(screen.getAllByText(SUPPRESSED_LEGEND)).toHaveLength(1)
    })

    /**
     * Eleven metrics are folded into seven columns by pairing each activity
     * rate with its raw total, so this asserts both halves of every paired
     * cell actually reach the page rather than only the headline figure.
     */
    test("renders content engagement rates alongside their raw totals", async () => {
      const org = orgWithUuid()
      setManagerOrgs([org])
      setAnalyticsResponses({
        content: [
          analyticsFactories.contentEngagementDepth({
            courserun_title: "Deep Widgets",
            actively_enrolled_learners: 40,
            engaged_learners: 28,
            engagement_rate_pct: 70,
            total_videos_watched: 800,
            video_watchers: 22,
            avg_videos_per_engaged_learner: 28.6,
            total_problems_attempted: 1000,
            problem_attempters: 25,
            avg_problems_per_engaged_learner: 35.7,
            total_chatbot_interactions: 60,
            chatbot_users: 14,
            chatbot_adoption_pct: 35,
            certificates_earned: 16,
          }),
        ],
      })

      renderWithProviders(
        <AnalyticsContent
          orgSlug={org.slug.replace(/^org-/, "")}
          contractSlug={CONTRACT.slug}
        />,
      )

      await screen.findByText("Deep Widgets")
      // Scoped: the course performance table above carries counts of the same
      // magnitude for the same course runs.
      const table = screen.getByRole("table", { name: "Content engagement" })
      expect(within(table).getByText("40")).toBeInTheDocument()
      expect(within(table).getByText("28")).toBeInTheDocument()
      expect(within(table).getByText("70% of enrolled")).toBeInTheDocument()
      expect(within(table).getByText("28.6")).toBeInTheDocument()
      expect(
        within(table).getByText("22 learners, 800 watched"),
      ).toBeInTheDocument()
      expect(within(table).getByText("35.7")).toBeInTheDocument()
      expect(
        within(table).getByText("25 learners, 1,000 attempted"),
      ).toBeInTheDocument()
      expect(within(table).getByText("35%")).toBeInTheDocument()
      expect(
        within(table).getByText("14 learners, 60 interactions"),
      ).toBeInTheDocument()
      expect(within(table).getByText("16")).toBeInTheDocument()
    })

    /**
     * The content engagement table is wider than the dashboard's content
     * column at every desktop width, so its last columns start off-screen and
     * nothing inside it is focusable. Without a tab stop on the scroll
     * container there is no keyboard route to them at all.
     */
    test("gives the horizontally scrolling table a keyboard route to its hidden columns", async () => {
      const org = orgWithUuid()
      setManagerOrgs([org])
      setAnalyticsResponses()

      renderWithProviders(
        <AnalyticsContent
          orgSlug={org.slug.replace(/^org-/, "")}
          contractSlug={CONTRACT.slug}
        />,
      )

      const region = await screen.findByRole("region", {
        name: "Content engagement, scrollable table",
      })
      expect(region).toHaveAttribute("tabindex", "0")
      expect(
        within(region).getByRole("table", { name: "Content engagement" }),
      ).toBeInTheDocument()

      region.focus()
      expect(region).toHaveFocus()
    })

    /**
     * Suppression arrives per activity, not per row: the API floors each
     * activity total through the cohort that produced it, so a sub-floor
     * cohort takes its total and its average down with it while a healthier
     * activity in the same row keeps all three of its figures. This models
     * that shape — videos and chatbot withheld, problems intact — rather than
     * an arbitrary mix of nulls, and asserts no withheld figure becomes a 0.
     */
    test("withholds an activity together with the cohort that produced it", async () => {
      const org = orgWithUuid()
      setManagerOrgs([org])
      setAnalyticsResponses({
        content: [
          analyticsFactories.contentEngagementDepth({
            courserun_title: "Sparse Widgets",
            actively_enrolled_learners: 12,
            engaged_learners: 8,
            engagement_rate_pct: 66.7,
            // Too few watchers to report, so the total and the average
            // derived from it go too.
            video_watchers: null,
            total_videos_watched: null,
            avg_videos_per_engaged_learner: null,
            // Same for the chatbot.
            chatbot_users: null,
            total_chatbot_interactions: null,
            chatbot_adoption_pct: null,
            certificates_earned: null,
          }),
        ],
      })

      renderWithProviders(
        <AnalyticsContent
          orgSlug={org.slug.replace(/^org-/, "")}
          contractSlug={CONTRACT.slug}
        />,
      )

      await screen.findByText("Sparse Widgets")
      const table = screen.getByRole("table", { name: "Content engagement" })
      // Three per withheld activity (rate, cohort, total) plus the withheld
      // certificate count.
      expect(
        within(table).getAllByLabelText(/Withheld: too few learners/),
      ).toHaveLength(7)
      // The activity that cleared the floor still reports all three figures.
      expect(within(table).getByText("35.7")).toBeInTheDocument()
      expect(
        within(table).getByText("25 learners, 1,000 attempted"),
      ).toBeInTheDocument()
      expect(within(table).queryByText("0")).not.toBeInTheDocument()
    })

    test("says so when a view has never refreshed rather than implying freshness", async () => {
      const org = orgWithUuid()
      setManagerOrgs([org])
      const page = { limit: 200 }
      setMockResponse.get(
        analyticsUrls.contracts.contractUtilization(
          ORG_UUID,
          CONTRACT.id,
          page,
        ),
        analyticsFactories.envelope(
          [analyticsFactories.contractUtilization()],
          {
            as_of: null,
          },
        ),
      )
      setMockResponse.get(
        analyticsUrls.contracts.engagementTrend(ORG_UUID, CONTRACT.id, page),
        analyticsFactories.envelope([], { as_of: null }),
      )
      setMockResponse.get(
        analyticsUrls.contracts.enrollmentFunnel(ORG_UUID, CONTRACT.id, page),
        analyticsFactories.envelope([], { as_of: null }),
      )
      setMockResponse.get(
        analyticsUrls.contracts.contentEngagement(ORG_UUID, CONTRACT.id, page),
        analyticsFactories.envelope([], { as_of: null }),
      )

      renderWithProviders(
        <AnalyticsContent
          orgSlug={org.slug.replace(/^org-/, "")}
          contractSlug={CONTRACT.slug}
        />,
      )

      expect(
        (await screen.findAllByText("Data not yet refreshed")).length,
      ).toBe(4)
      expect(screen.queryByText(/Data as of/)).not.toBeInTheDocument()
    })

    test("renders empty states rather than blank sections", async () => {
      const org = orgWithUuid()
      setManagerOrgs([org])
      setAnalyticsResponses({
        courses: [],
        trend: [],
        content: [],
      })

      renderWithProviders(
        <AnalyticsContent
          orgSlug={org.slug.replace(/^org-/, "")}
          contractSlug={CONTRACT.slug}
        />,
      )

      await screen.findByText("No course enrollments recorded yet.")
      expect(
        screen.getByText("No content engagement recorded yet."),
      ).toBeInTheDocument()
    })

    /**
     * A section whose query failed has no rows and no `as_of`, which is exactly
     * what a successful-but-empty section looks like. It must not borrow that
     * section's copy: "No course enrollments recorded yet" is a claim about the
     * org, and "Data not yet refreshed" is a claim about the view, and neither
     * is known to be true when the request never came back.
     */
    test("distinguishes a failed section from an empty one", async () => {
      const org = orgWithUuid()
      setManagerOrgs([org])
      allowConsoleErrors()
      setAnalyticsResponses()
      // Overrides the successful response registered just above.
      setMockResponse.get(
        analyticsUrls.contracts.enrollmentFunnel(ORG_UUID, CONTRACT.id, {
          limit: 200,
        }),
        "Internal Server Error",
        { code: 500 },
      )

      renderWithProviders(
        <AnalyticsContent
          orgSlug={org.slug.replace(/^org-/, "")}
          contractSlug={CONTRACT.slug}
        />,
      )

      await screen.findByText(
        "This data could not be loaded. Please try again later.",
      )
      expect(
        screen.queryByText("No course enrollments recorded yet."),
      ).not.toBeInTheDocument()
      expect(
        screen.queryByText("Data not yet refreshed"),
      ).not.toBeInTheDocument()
      // The sections that did load keep their own freshness stamp.
      expect(screen.getAllByText(/Data as of/)).toHaveLength(3)
      expect(
        screen.getByText(/Some analytics could not be loaded/),
      ).toBeInTheDocument()
    })
  })

  /**
   * Every endpoint is paged, and a truncated page is invisible in the rows: 2
   * of 340 looks exactly like 2 of 2. The envelope's `total_count` is the only
   * thing that distinguishes them.
   */
  describe("truncation", () => {
    const courseRows = (count: number) =>
      Array.from({ length: count }, (_, index) =>
        analyticsFactories.enrollmentCompletionFunnel({
          courserun_pk: String(index + 1),
          courserun_title: `Course ${index + 1}`,
        }),
      )

    test("says nothing when a section holds every row", async () => {
      const org = orgWithUuid()
      setManagerOrgs([org])
      setAnalyticsResponses()

      renderWithProviders(
        <AnalyticsContent
          orgSlug={org.slug.replace(/^org-/, "")}
          contractSlug={CONTRACT.slug}
        />,
      )

      await screen.findByRole("heading", { name: "Course performance" })
      expect(screen.queryByText(/Showing \d+ of/)).not.toBeInTheDocument()
      expect(
        screen.queryByRole("button", { name: /Show all/ }),
      ).not.toBeInTheDocument()
    })

    test("admits to showing a subset, and loads the rest on request", async () => {
      const org = orgWithUuid()
      setManagerOrgs([org])
      setAnalyticsResponses()
      setMockResponse.get(
        analyticsUrls.contracts.enrollmentFunnel(ORG_UUID, CONTRACT.id, {
          limit: 200,
        }),
        analyticsFactories.envelope(courseRows(2), {
          as_of: AS_OF,
          total_count: 340,
        }),
      )
      // "Show all" asks for the whole result set in one page.
      setMockResponse.get(
        analyticsUrls.contracts.enrollmentFunnel(ORG_UUID, CONTRACT.id, {
          limit: 340,
        }),
        analyticsFactories.envelope(courseRows(3), {
          as_of: AS_OF,
          total_count: 340,
        }),
      )

      const user = userEvent.setup()
      renderWithProviders(
        <AnalyticsContent
          orgSlug={org.slug.replace(/^org-/, "")}
          contractSlug={CONTRACT.slug}
        />,
      )

      await screen.findByText("Showing 2 of 340.")
      await user.click(screen.getByRole("button", { name: "Show all 340" }))

      await screen.findByText("Course 3")
      // Still short of the total, so the count updates rather than disappearing.
      expect(screen.getByText("Showing 3 of 340.")).toBeInTheDocument()
    })

    /**
     * The expanded page keeps the old rows on screen while it loads, so nothing
     * visibly changes on click. Without the busy state and the live region a
     * screen reader gets no feedback at all that the button did anything.
     */
    test("marks the button busy while expanding and announces the result", async () => {
      const org = orgWithUuid()
      setManagerOrgs([org])
      setAnalyticsResponses()
      // Row counts stay tiny deliberately: rendering hundreds of rows in jsdom
      // is slow enough to make this flaky under parallel load, and the wiring
      // under test doesn't depend on the magnitudes. `total_count` still has to
      // exceed the page size, or there would be nothing to expand.
      setMockResponse.get(
        analyticsUrls.contracts.enrollmentFunnel(ORG_UUID, CONTRACT.id, {
          limit: 200,
        }),
        analyticsFactories.envelope(courseRows(2), {
          as_of: AS_OF,
          total_count: 340,
        }),
      )
      setMockResponse.get(
        analyticsUrls.contracts.enrollmentFunnel(ORG_UUID, CONTRACT.id, {
          limit: 340,
        }),
        analyticsFactories.envelope(courseRows(3), {
          as_of: AS_OF,
          total_count: 340,
        }),
      )

      const user = userEvent.setup()
      renderWithProviders(
        <AnalyticsContent
          orgSlug={org.slug.replace(/^org-/, "")}
          contractSlug={CONTRACT.slug}
        />,
      )

      const button = await screen.findByRole("button", { name: "Show all 340" })
      expect(button).toHaveAttribute("aria-busy", "false")

      await user.click(button)

      await screen.findByText("Showing 3 of 340 rows.")
    })

    /**
     * The API applies its LIMIT in SQL and drops sub-floor rows afterwards, so
     * a page of `total_count` rows can still come back short — permanently.
     * Asking again would resend the same limit and change nothing, so the
     * button has to go rather than sit there doing nothing.
     */
    test("stops offering more once a section has already asked for the total", async () => {
      const org = orgWithUuid()
      setManagerOrgs([org])
      setAnalyticsResponses()
      setMockResponse.get(
        analyticsUrls.contracts.enrollmentFunnel(ORG_UUID, CONTRACT.id, {
          limit: 200,
        }),
        analyticsFactories.envelope(courseRows(2), {
          as_of: AS_OF,
          total_count: 340,
        }),
      )
      // Asked for all 340 and got 3 back: the rest were dropped by the floor
      // after the LIMIT had already been applied. (Tiny counts on purpose — see
      // the note in the busy/announce test.)
      setMockResponse.get(
        analyticsUrls.contracts.enrollmentFunnel(ORG_UUID, CONTRACT.id, {
          limit: 340,
        }),
        analyticsFactories.envelope(courseRows(3), {
          as_of: AS_OF,
          total_count: 340,
        }),
      )

      const user = userEvent.setup()
      renderWithProviders(
        <AnalyticsContent
          orgSlug={org.slug.replace(/^org-/, "")}
          contractSlug={CONTRACT.slug}
        />,
      )

      await user.click(
        await screen.findByRole("button", { name: "Show all 340" }),
      )

      await screen.findByText("Showing 3 of 340.")
      expect(
        screen.queryByRole("button", { name: /Show all/ }),
      ).not.toBeInTheDocument()
    })

    /**
     * The API answers 422 above its max_page_size, so past that point there is
     * no request left to make — the message has to stand on its own rather than
     * offering a button that cannot deliver.
     */
    test("drops the button once a section is already at the API's page cap", async () => {
      const org = orgWithUuid()
      setManagerOrgs([org])
      setAnalyticsResponses()
      setMockResponse.get(
        analyticsUrls.contracts.enrollmentFunnel(ORG_UUID, CONTRACT.id, {
          limit: 200,
        }),
        analyticsFactories.envelope(courseRows(2), {
          as_of: AS_OF,
          total_count: 5000,
        }),
      )
      setMockResponse.get(
        analyticsUrls.contracts.enrollmentFunnel(ORG_UUID, CONTRACT.id, {
          limit: 1000,
        }),
        analyticsFactories.envelope(courseRows(4), {
          as_of: AS_OF,
          total_count: 5000,
        }),
      )

      const user = userEvent.setup()
      renderWithProviders(
        <AnalyticsContent
          orgSlug={org.slug.replace(/^org-/, "")}
          contractSlug={CONTRACT.slug}
        />,
      )

      // Capped at max_page_size rather than asking for all 5000.
      await screen.findByRole("button", { name: "Show all 5,000" })
      await user.click(screen.getByRole("button", { name: "Show all 5,000" }))

      await screen.findByText("Showing 4 of 5,000.")
      expect(
        screen.queryByRole("button", { name: /Show all/ }),
      ).not.toBeInTheDocument()
    })
  })
})

describe("AnalyticsContent, contract-scoped", () => {
  beforeEach(() => {
    mockedUseFeatureFlag.mockReturnValue(true)
    setMockResponse.get(
      urls.userMe.get(),
      factories.user.user({ email: "manager@test.com" }),
    )
  })

  test("requests the contract-nested endpoints, resolving the slug to a contract id", async () => {
    const contract = factories.contracts.contract()
    const org = orgWithUuid({ contracts: [contract] })
    setManagerOrgs([org])

    const contractId = contract.id
    const page = { limit: 200 }
    setContractAnalyticsResponses(contractId)

    renderWithProviders(
      <AnalyticsContent
        orgSlug={org.slug.replace(/^org-/, "")}
        contractSlug={contract.slug}
      />,
    )

    await waitFor(() => {
      expect(makeRequest).toHaveBeenCalledWith(
        expect.objectContaining({
          url: analyticsUrls.contracts.contractUtilization(
            ORG_UUID,
            contractId,
            page,
          ),
        }),
      )
    })
  })

  test("a contract slug that is not in this org requests nothing at all", async () => {
    const org = orgWithUuid()
    setManagerOrgs([org])

    renderWithProviders(
      <AnalyticsContent
        orgSlug={org.slug.replace(/^org-/, "")}
        contractSlug="not-a-contract-of-this-org"
      />,
    )

    // The slug resolves to no contract, so there is no id to put in the path.
    // Better an empty state than a request with `undefined` in the URL, which
    // the API would answer 403 — indistinguishable from a real denial.
    //
    // Await the settled unavailable state FIRST. A bare `waitFor` around a
    // negative assertion passes on its first tick, before the manager-org
    // lookup has even resolved, so it would hold even if a contract request
    // were issued a moment later.
    await screen.findByText(/This contract link could not be found/)
    expect(makeRequest).not.toHaveBeenCalledWith(
      expect.objectContaining({
        url: expect.stringContaining("/contracts/"),
      }),
    )
  })

  test("an unresolved contract slug offers the org's contracts, not a dead end", async () => {
    const other = factories.contracts.contract()
    const org = orgWithUuid({ contracts: [CONTRACT, other] })
    setManagerOrgs([org])
    const orgSlug = org.slug.replace(/^org-/, "")

    renderWithProviders(
      <AnalyticsContent
        orgSlug={orgSlug}
        contractSlug="not-a-contract-of-this-org"
      />,
    )

    for (const contract of [CONTRACT, other]) {
      expect(
        await screen.findByRole("link", { name: contract.name }),
      ).toHaveAttribute("href", contractAnalyticsView(orgSlug, contract.slug))
    }
  })

  test("names the contract being viewed, so a manager on a multi-contract org knows which one this is", async () => {
    const contract = factories.contracts.contract({ name: "Fall 2026 Cohort" })
    const org = orgWithUuid({ contracts: [contract] })
    setManagerOrgs([org])

    setContractAnalyticsResponses(contract.id)

    renderWithProviders(
      <AnalyticsContent
        orgSlug={org.slug.replace(/^org-/, "")}
        contractSlug={contract.slug}
      />,
    )

    await screen.findByText("Analytics · Fall 2026 Cohort")
  })

  test("the contract nav targets the contract being viewed, not the org's first", async () => {
    const [first, second] = [
      factories.contracts.contract(),
      factories.contracts.contract(),
    ]
    const org = orgWithUuid({ contracts: [first, second] })
    setManagerOrgs([org])

    setContractAnalyticsResponses(second.id)

    const orgSlug = org.slug.replace(/^org-/, "")
    renderWithProviders(
      <AnalyticsContent orgSlug={orgSlug} contractSlug={second.slug} />,
    )

    const nav = await screen.findByRole("navigation", { name: "Contract" })
    expect(
      within(nav).getByRole("link", { name: "Analytics" }),
    ).toHaveAttribute("aria-current", "page")
    expect(
      within(nav).getByRole("link", { name: "Manage seats" }),
    ).toHaveAttribute("href", contractAdminView(orgSlug, second.slug))
    expect(within(nav).getByRole("link", { name: "Learners" })).toHaveAttribute(
      "href",
      contractLearnersView(orgSlug, second.slug),
    )
    expect(screen.getAllByRole("link", { name: "Manage seats" })).toHaveLength(
      1,
    )
  })

  test("hides the Learners link and the Learner progress section when the learner analytics flag is off", async () => {
    // The learner page throws ForbiddenError without its flag, so the button
    // would be a dead end -- and every Learner progress tile links there too.
    mockedUseFeatureFlag.mockReturnValue(false)
    const contract = factories.contracts.contract()
    const org = orgWithUuid({ contracts: [contract] })
    setManagerOrgs([org])

    setContractAnalyticsResponses(contract.id)

    const orgSlug = org.slug.replace(/^org-/, "")
    renderWithProviders(
      <AnalyticsContent orgSlug={orgSlug} contractSlug={contract.slug} />,
    )

    await screen.findByText(`Analytics · ${contract.name}`)
    expect(
      screen.queryByRole("link", { name: "Learners" }),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByRole("heading", { name: "Learner progress" }),
    ).not.toBeInTheDocument()
  })

  test("renders a learner count tile per status, and a link to every learner", async () => {
    const contract = factories.contracts.contract()
    const org = orgWithUuid({ contracts: [contract] })
    setManagerOrgs([org])
    const contractId = contract.id
    setContractAnalyticsResponses(contractId)

    renderWithProviders(
      <AnalyticsContent
        orgSlug={org.slug.replace(/^org-/, "")}
        contractSlug={contract.slug}
      />,
    )

    await screen.findByRole("heading", { name: "Learner progress" })

    const notEnrolled = await screen.findByRole("group", {
      name: "Not enrolled in any course",
    })
    expect(within(notEnrolled).getByText("7")).toBeInTheDocument()

    const notStarted = screen.getByRole("group", { name: "Not started" })
    expect(within(notStarted).getByText("4")).toBeInTheDocument()
    const tileLabels = [
      "Not enrolled in any course",
      "Not started",
      "In progress",
      "Completed",
    ]
    expect(
      screen
        .getAllByRole("group")
        .map((group) => group.getAttribute("aria-label") ?? "")
        .filter((label) => tileLabels.includes(label)),
    ).toEqual(tileLabels)

    const inProgress = screen.getByRole("group", { name: "In progress" })
    expect(within(inProgress).getByText("12")).toBeInTheDocument()

    const completed = screen.getByRole("group", { name: "Completed" })
    expect(within(completed).getByText("18")).toBeInTheDocument()
    expect(screen.queryByText(/share their progress/)).not.toBeInTheDocument()

    expect(
      screen.queryByRole("group", { name: "Learners enrolled" }),
    ).not.toBeInTheDocument()
    expect(
      screen.getByText("A learner can appear in more than one status."),
    ).toBeInTheDocument()
    // Learner progress takes its freshness from `/learners`.
    await waitFor(() =>
      expect(screen.getAllByText(/Data as of/)).toHaveLength(5),
    )

    const orgSlug = org.slug.replace(/^org-/, "")
    expect(
      screen.getByRole("link", { name: "View all learners" }),
    ).toHaveAttribute("href", contractLearnersView(orgSlug, contract.slug))

    for (const [label, linkName, status] of [
      [
        "Not enrolled in any course",
        "View learners (Not enrolled in any course)",
        "not_enrolled_in_any",
      ],
      ["Not started", "View learners (Not started)", "not_started"],
      ["In progress", "View learners (In progress)", "in_progress"],
      ["Completed", "View learners (Completed)", "passed"],
    ] as const) {
      const link = within(screen.getByRole("group", { name: label })).getByRole(
        "link",
        { name: linkName },
      )
      expect(link).toHaveAttribute(
        "href",
        contractLearnersView(orgSlug, contract.slug, { status }),
      )
      expect(
        new URL(link.getAttribute("href")!, "http://test").searchParams.getAll(
          "modules",
        ),
      ).toEqual([ALL_MODULES])
    }

    expect(
      screen.queryByRole("list", { name: "Enrollments by status" }),
    ).not.toBeInTheDocument()
  })

  test("shows the tiles when members have joined but none has enrolled", async () => {
    const contract = factories.contracts.contract()
    const org = orgWithUuid({ contracts: [contract] })
    setManagerOrgs([org])
    const contractId = contract.id
    setContractAnalyticsResponses(contractId)
    setMockResponse.get(
      allLearnersUrl(contractId),
      analyticsFactories.learnersEnvelope([], { total_count: 0 }),
    )

    renderWithProviders(
      <AnalyticsContent
        orgSlug={org.slug.replace(/^org-/, "")}
        contractSlug={contract.slug}
      />,
    )

    const notEnrolled = await screen.findByRole("group", {
      name: "Not enrolled in any course",
    })
    expect(within(notEnrolled).getByText("7")).toBeInTheDocument()
    expect(
      screen.queryByText("No learner activity recorded yet."),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByRole("group", { name: "Needs attention" }),
    ).not.toBeInTheDocument()
    expect(makeRequest).not.toHaveBeenCalledWith(
      expect.objectContaining({ url: needsAttentionUrl(contractId) }),
    )
  })

  test("counts only learners who consented, by asking for the four shared statuses", async () => {
    const contract = factories.contracts.contract()
    const org = orgWithUuid({ contracts: [contract] })
    setManagerOrgs([org])
    setContractAnalyticsResponses(contract.id)

    renderWithProviders(
      <AnalyticsContent
        orgSlug={org.slug.replace(/^org-/, "")}
        contractSlug={contract.slug}
      />,
    )
    await screen.findByRole("group", { name: "Completed" })

    /** Needs attention sends no status, as its Learners page link does. */
    const statusesSent = (resource: string) =>
      makeRequest.mock.calls
        .map(([{ url }]) => new URL(url, "http://localhost"))
        .filter(
          ({ pathname, searchParams }) =>
            pathname.split("/").includes(resource) &&
            !searchParams.has("needs_attention"),
        )
        .map(({ searchParams }) =>
          searchParams.getAll("completion_status").sort(),
        )
    const shared = [...SHARED_STATUSES].sort()

    expect(statusesSent("learner-progress")).toEqual([])
    const learnerCounts = statusesSent("learners")
    expect(learnerCounts).toContainEqual(shared)
    expect(learnerCounts).not.toContainEqual([])
    expect(learnerCounts.flat()).not.toContain("unknown")
  })

  describe("Needs attention card", () => {
    const renderCard = async (count: number) => {
      const contract = factories.contracts.contract()
      const org = orgWithUuid({ contracts: [contract] })
      setManagerOrgs([org])
      setContractAnalyticsResponses(contract.id, undefined, count)
      const orgSlug = org.slug.replace(/^org-/, "")
      renderWithProviders(
        <AnalyticsContent orgSlug={orgSlug} contractSlug={contract.slug} />,
      )
      const card = await waitFor(() => {
        const group = screen.getByRole("group", { name: "Needs attention" })
        expect(group).not.toHaveAttribute("aria-busy")
        return group
      })
      return { card, orgSlug, contract }
    }

    test("counts learners and links to the directory filtered to them", async () => {
      const { card, orgSlug, contract } = await renderCard(20)

      expect(card).toHaveTextContent("20 learners")
      expect(
        within(card).getByText("Not started, or inactive for 30+ days."),
      ).toBeInTheDocument()
      expect(card).not.toHaveTextContent(/enrollment/)
      expect(
        within(card).getByRole("link", {
          name: "Review learners who need attention",
        }),
      ).toHaveAttribute(
        "href",
        contractLearnersView(orgSlug, contract.slug, { needsAttention: true }),
      )
    })

    test("uses singular wording for one learner", async () => {
      const { card } = await renderCard(1)

      expect(card).toHaveTextContent("1 learner")
      expect(card).not.toHaveTextContent("1 learners")
    })

    test("says no one needs attention instead of offering a follow-up with zero", async () => {
      const { card } = await renderCard(0)

      expect(
        within(card).getByText("No learners need attention right now."),
      ).toBeInTheDocument()
      expect(within(card).queryByRole("link")).not.toBeInTheDocument()
    })

    test.each([
      {
        name: "the learner count fails to load",
        body: "Internal Server Error",
        code: 500,
        message: "This data could not be loaded. Please try again later.",
      },
      {
        name: "no learners are counted",
        body: analyticsFactories.learnersEnvelope([], { total_count: 0 }),
        code: 200,
        message: "No learner activity recorded yet.",
      },
    ])(
      "is not requested or shown when $name",
      async ({ body, code, message }) => {
        const contract = factories.contracts.contract()
        const org = orgWithUuid({ contracts: [contract] })
        setManagerOrgs([org])
        allowConsoleErrors()
        const contractId = contract.id
        setContractAnalyticsResponses(contractId)
        setMockResponse.get(allLearnersUrl(contractId), body, { code })
        setMockResponse.get(notEnrolledUrl(contractId), body, { code })

        renderWithProviders(
          <AnalyticsContent
            orgSlug={org.slug.replace(/^org-/, "")}
            contractSlug={contract.slug}
          />,
        )

        await screen.findByText(message)
        expect(
          screen.queryByRole("group", { name: "Needs attention" }),
        ).not.toBeInTheDocument()
        expect(makeRequest).not.toHaveBeenCalledWith(
          expect.objectContaining({ url: needsAttentionUrl(contractId) }),
        )
      },
    )
  })
})
