import React from "react"
import { act } from "@testing-library/react"
import {
  renderWithProviders,
  screen,
  setMockResponse,
  waitFor,
} from "@/test-utils"
import EnrollmentRedirectAlert from "./EnrollmentRedirectAlert"
import { CART_VIEW, DASHBOARD_MY_LEARNING, receiptView } from "@/common/urls"
import { legacyCartUrl } from "@/common/mitxonline"
import { FeatureFlags } from "@/common/feature_flags"
import { useFeatureFlag } from "@/common/useFeatureFlag"
import * as mitxonline from "api/mitxonline-test-utils"
import { makeRequest } from "api/test-utils"
import { orderQueries } from "api/mitxonline-hooks/orders"
import { useOrderIdForRun } from "@/common/mitxonline/useOrderIdForResource"
import type { StateEnum } from "@mitodl/mitxonline-api-axios/v0"
import { trackCheckoutCompleted } from "@/common/analytics/gtm"
import { capturePostHog } from "@/common/analytics/posthog"
import { PostHogEvents } from "@/common/constants"

jest.mock("@/common/analytics/gtm", () => ({
  trackCheckoutCompleted: jest.fn(),
}))
jest.mock("@/common/analytics/posthog", () => ({
  capturePostHog: jest.fn(),
  initPostHog: jest.fn(),
}))
const mockedPostHogCapture = jest.mocked(capturePostHog)
jest.mock("@/common/useFeatureFlag")
const setLearnCart = (enabled: boolean) =>
  jest
    .mocked(useFeatureFlag)
    .mockImplementation((flag) => flag === FeatureFlags.LearnCart && enabled)
const cartLink = () =>
  screen.queryByRole("link", { name: "Return to your cart" })

const escapeRegExp = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")

describe("EnrollmentRedirectAlert", () => {
  beforeEach(() => {
    jest.clearAllMocks()
    setLearnCart(false)
    process.env.NEXT_PUBLIC_POSTHOG_API_KEY = "test-key"
  })

  afterEach(() => {
    delete process.env.NEXT_PUBLIC_POSTHOG_API_KEY
  })

  test("shows invalid-enrollment-code error alert and clears params", async () => {
    const { location } = renderWithProviders(<EnrollmentRedirectAlert />, {
      url: "/dashboard?enrollment_status=error&error_type=invalid-enrollment-code",
    })

    expect(
      await screen.findByText(
        /The Enrollment Code is incorrect or no longer available\./i,
      ),
    ).toBeInTheDocument()
    expect(screen.getByText("Contact Support")).toBeInTheDocument()
    await waitFor(() => {
      expect(location.current.search).toBe("")
    })
  })

  test("shows generic error alert when error_type is unknown", async () => {
    renderWithProviders(<EnrollmentRedirectAlert />, {
      url: "/dashboard?enrollment_status=error",
    })

    expect(
      await screen.findByText(
        /Something went wrong processing your enrollment\./i,
      ),
    ).toBeInTheDocument()
    expect(screen.getByText("Contact Support")).toBeInTheDocument()
  })

  test.each([
    {
      errorType: "enroll-failed",
      label: "Enrollment Error",
      text: /Something went wrong processing your enrollment\./,
      contactSupport: true,
    },
    {
      errorType: "enroll-blocked",
      label: "Enrollment Error",
      text: /your country is currently blocked from enrolling in this course\./,
      contactSupport: false,
    },
    {
      errorType: "enroll-duplicated",
      label: "Enrollment Error",
      text: /You are already enrolled in this course\./,
      contactSupport: true,
    },
    {
      errorType: "payment-error-unknown",
      label: "Payment Error",
      text: /Something went wrong completing your order\./,
      contactSupport: true,
    },
  ])(
    "shows MITx Online $errorType error alert and clears params",
    async ({ errorType, label, text, contactSupport }) => {
      const { location } = renderWithProviders(<EnrollmentRedirectAlert />, {
        url: `/dashboard?enrollment_status=error&error_type=${errorType}`,
      })

      const alert = await screen.findByRole("alert")
      expect(alert).toHaveTextContent(label)
      expect(alert).toHaveTextContent(text)
      expect(Boolean(screen.queryByText("Contact Support"))).toBe(
        contactSupport,
      )
      await waitFor(() => {
        expect(location.current.search).toBe("")
      })
    },
  )

  test("shows generic error alert when error_type names an Object.prototype member", async () => {
    renderWithProviders(<EnrollmentRedirectAlert />, {
      url: "/dashboard?enrollment_status=error&error_type=constructor",
    })

    expect(
      await screen.findByText(
        /Something went wrong processing your enrollment\./i,
      ),
    ).toBeInTheDocument()
  })

  test("shows free success alert with bold title and My Learning link", async () => {
    const { location } = renderWithProviders(<EnrollmentRedirectAlert />, {
      url: "/dashboard?enrollment_status=success&enrollment_title=Data+Science",
    })

    const alert = await screen.findByRole("alert")
    expect(alert).toHaveTextContent(
      /You've been enrolled in "Data Science"\. It has been added to My Learning\./,
    )

    const bold = alert.querySelector("strong")
    expect(bold).toHaveTextContent("Data Science")

    expect(screen.getByRole("link", { name: "My Learning" })).toHaveAttribute(
      "href",
      DASHBOARD_MY_LEARNING,
    )
    await waitFor(() => {
      expect(location.current.search).toBe("")
    })
  })

  test("shows B2B success alert with org name when enrollment_org_id matches MITxOnline user data", async () => {
    const org = mitxonline.factories.organizations.organization({})

    setMockResponse.get(
      mitxonline.urls.userMe.get(),
      mitxonline.factories.user.user({
        b2b_organizations: [org],
      }),
    )

    renderWithProviders(<EnrollmentRedirectAlert />, {
      url: `/dashboard?enrollment_status=success&enrollment_title=Professional+Certificate&enrollment_org_id=${org.id}`,
    })

    const orgNamePattern = new RegExp(
      `As a member of ${escapeRegExp(org.name)}, you have been enrolled in "Professional Certificate"`,
    )
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(orgNamePattern)
    })

    const alert = screen.getByRole("alert")
    expect(alert).not.toHaveTextContent("My Learning")

    const bolds = alert.querySelectorAll("strong")
    expect(bolds[0]).toHaveTextContent(org.name)
    expect(bolds[1]).toHaveTextContent("Professional Certificate")
  })

  test("waits for org data before showing B2B success copy", async () => {
    const org = mitxonline.factories.organizations.organization({})
    const mitxUser = mitxonline.factories.user.user({
      b2b_organizations: [org],
    })
    let resolveMitxUser!: (value: typeof mitxUser) => void
    const pendingMitxUser = new Promise<typeof mitxUser>((resolve) => {
      resolveMitxUser = resolve
    })
    setMockResponse.get(mitxonline.urls.userMe.get(), pendingMitxUser)

    const { location } = renderWithProviders(<EnrollmentRedirectAlert />, {
      url: `/dashboard?enrollment_status=success&enrollment_title=Professional+Certificate&enrollment_org_id=${org.id}`,
    })

    await waitFor(() => {
      expect(location.current.search).toBe("")
    })
    // While loading, a hidden placeholder reserves space
    const placeholder = screen.getByRole("alert", { hidden: true })
    expect(placeholder).not.toBeVisible()

    resolveMitxUser(mitxUser)

    const alert = await screen.findByRole("alert")
    expect(alert).toBeVisible()
    expect(alert).toHaveTextContent(
      new RegExp(
        `As a member of ${escapeRegExp(org.name)}, you have been enrolled in "Professional Certificate"`,
      ),
    )
  })

  test("shows error alert when B2B org ID is not found in user data", async () => {
    setMockResponse.get(
      mitxonline.urls.userMe.get(),
      mitxonline.factories.user.user({
        b2b_organizations: [],
      }),
    )

    renderWithProviders(<EnrollmentRedirectAlert />, {
      url: "/dashboard?enrollment_status=success&enrollment_title=Some+Course&enrollment_org_id=999",
    })

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        /Something went wrong processing your enrollment/,
      )
    })
    expect(screen.getByText("Contact Support")).toBeInTheDocument()
  })

  test("shows error alert when enrollment_org_id is malformed", async () => {
    const warnSpy = jest.spyOn(console, "warn").mockImplementation()

    renderWithProviders(<EnrollmentRedirectAlert />, {
      url: "/dashboard?enrollment_status=success&enrollment_title=Some+Course&enrollment_org_id=not-a-number",
    })

    const alert = await screen.findByRole("alert")
    expect(alert).toHaveTextContent(
      /Something went wrong processing your enrollment/,
    )
    expect(warnSpy).toHaveBeenCalledWith(
      expect.stringContaining("Malformed enrollment_org_id"),
      "not-a-number",
    )

    warnSpy.mockRestore()
  })

  test("shows no alert and warns when enrollment_status=success but title is missing", async () => {
    const warnSpy = jest.spyOn(console, "warn").mockImplementation()

    const { location } = renderWithProviders(<EnrollmentRedirectAlert />, {
      url: "/dashboard?enrollment_status=success",
    })

    await waitFor(() => {
      expect(location.current.search).toBe("")
    })
    expect(screen.queryByRole("alert")).not.toBeInTheDocument()
    expect(warnSpy).toHaveBeenCalledWith(
      expect.stringContaining("without enrollment_title"),
    )

    warnSpy.mockRestore()
  })

  test("preserves enrollment_title without enrollment_status signal", async () => {
    const { location } = renderWithProviders(<EnrollmentRedirectAlert />, {
      url: "/dashboard?enrollment_title=Data+Science",
    })

    await waitFor(() => {
      expect(location.current.search).toBe("?enrollment_title=Data+Science")
    })
    expect(screen.queryByRole("alert")).not.toBeInTheDocument()
  })

  test("preserves error_type without enrollment_status signal", async () => {
    const { location } = renderWithProviders(<EnrollmentRedirectAlert />, {
      url: "/dashboard?error_type=invalid-enrollment-code",
    })

    await waitFor(() => {
      expect(location.current.search).toBe(
        "?error_type=invalid-enrollment-code",
      )
    })
    expect(screen.queryByRole("alert")).not.toBeInTheDocument()
  })

  test("shows paid success alert from order receipt data", async () => {
    const receipt = mitxonline.factories.orders.order({
      lines: [mitxonline.factories.orders.transactionLine()],
    })

    setMockResponse.get(mitxonline.urls.orders.receipt(17), receipt)

    renderWithProviders(<EnrollmentRedirectAlert />, {
      url: "/dashboard?order_status=fulfilled&order_id=17",
    })

    const alert = await screen.findByRole("alert")
    expect(alert).toHaveTextContent(
      new RegExp(
        `You've enrolled in the certificate track for "${escapeRegExp(receipt.lines[0].content_title)}"`,
      ),
    )

    const bold = alert.querySelector("strong")
    expect(bold).toHaveTextContent(receipt.lines[0].content_title)
  })

  test("falls back to generic paid success copy when receipt loading fails", async () => {
    setMockResponse.get(mitxonline.urls.orders.receipt(18), "Server error", {
      code: 500,
    })

    renderWithProviders(<EnrollmentRedirectAlert />, {
      url: "/dashboard?order_status=fulfilled&order_id=18",
    })

    expect(
      await screen.findByText(
        /Your certificate track enrollment is confirmed/i,
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByRole("link", { name: "View your receipt" }),
    ).toHaveAttribute("href", receiptView(18))
  })

  test("links the paid alert to the order's receipt", async () => {
    setMockResponse.get(
      mitxonline.urls.orders.receipt(17),
      mitxonline.factories.orders.order(),
    )

    renderWithProviders(<EnrollmentRedirectAlert />, {
      url: "/dashboard?order_status=fulfilled&order_id=17",
    })

    expect(
      await screen.findByRole("link", { name: "View your receipt" }),
    ).toHaveAttribute("href", receiptView(17))
  })

  describe("while the order is processing", () => {
    /**
     * Mock the processing order's receipt and a status endpoint that returns
     * `states` in turn, repeating the last one.
     */
    const setupProcessingOrder = (states: StateEnum[]) => {
      const orderId = 17
      const receipt = mitxonline.factories.orders.order({
        id: orderId,
        state: "pending",
      })
      setMockResponse.get(mitxonline.urls.orders.receipt(orderId), receipt)
      let call = 0
      setMockResponse.get(mitxonline.urls.orders.status(orderId), () => {
        const state = states[Math.min(call, states.length - 1)]
        call += 1
        return mitxonline.factories.orders.orderStatus({ id: orderId, state })
      })
      const statusRequestCount = () =>
        makeRequest.mock.calls.filter(
          ([req]) => req.url === mitxonline.urls.orders.status(orderId),
        ).length
      return { orderId, receipt, statusRequestCount }
    }

    beforeEach(() => {
      jest.useFakeTimers()
    })

    afterEach(() => {
      jest.useRealTimers()
    })

    test.each<StateEnum>(["pending", "review"])(
      "shows the course from the receipt while confirming an order_status=%s payment",
      async (orderStatus) => {
        const { receipt, orderId } = setupProcessingOrder([orderStatus])

        const { location } = renderWithProviders(<EnrollmentRedirectAlert />, {
          url: `/dashboard?order_status=${orderStatus}&order_id=${orderId}`,
        })

        const alert = await screen.findByRole("alert")
        expect(alert).toHaveTextContent(
          `Thank you!We're confirming your payment for "${receipt.lines[0].content_title}". This usually takes a few seconds.`,
        )
        expect(
          screen.queryByRole("link", { name: "View your receipt" }),
        ).not.toBeInTheDocument()
        await waitFor(() => {
          expect(location.current.search).toBe("")
        })
        expect(trackCheckoutCompleted).not.toHaveBeenCalled()
      },
    )

    test("switches to the success alert once the order is fulfilled", async () => {
      const { receipt, orderId } = setupProcessingOrder([
        "pending",
        "fulfilled",
      ])

      const { queryClient } = renderWithProviders(<EnrollmentRedirectAlert />, {
        url: `/dashboard?order_status=pending&order_id=${orderId}`,
      })
      const invalidateSpy = jest.spyOn(queryClient, "invalidateQueries")
      await screen.findByText(/We're confirming your payment/)

      await act(() => jest.advanceTimersByTimeAsync(2_000))

      const alert = await screen.findByRole("alert")
      expect(alert).toHaveTextContent(
        `You've enrolled in the certificate track for "${receipt.lines[0].content_title}". It has been added to My Learning.`,
      )
      expect(
        screen.getByRole("link", { name: "View your receipt" }),
      ).toHaveAttribute("href", receiptView(orderId))
      expect(invalidateSpy).toHaveBeenCalledWith({
        queryKey: ["mitxonline", "enrollments"],
      })
      expect(trackCheckoutCompleted).toHaveBeenCalledTimes(1)
      expect(trackCheckoutCompleted).toHaveBeenCalledWith({
        orderId,
        courseName: receipt.lines[0].content_title,
        value: Number(receipt.total_price_paid),
        readableId: receipt.lines[0].readable_id,
        contentType: receipt.lines[0].content_type,
      })
    })

    test("refreshes order history once the order is fulfilled, for the course card's receipt link", async () => {
      const { orderId } = setupProcessingOrder(["pending", "fulfilled"])
      const runLine = mitxonline.factories.orders.line()
      const runId = runLine.product.purchasable_object!.id
      // History lists only fulfilled and refunded orders.
      let historyCalls = 0
      setMockResponse.get(
        mitxonline.urls.orders.historyList({ limit: 100 }),
        () =>
          mitxonline.factories.orders.orderHistoryList(
            historyCalls++ === 0
              ? []
              : [
                  mitxonline.factories.orders.orderHistory({
                    id: orderId,
                    lines: [runLine],
                  }),
                ],
          ),
      )
      /** Resolves the receipt link the way a dashboard course card does. */
      const CardReceiptLink = () => {
        const { orderId: linked } = useOrderIdForRun(runId)
        return <p>{linked === null ? "No receipt" : `Receipt ${linked}`}</p>
      }

      renderWithProviders(
        <>
          <EnrollmentRedirectAlert />
          <CardReceiptLink />
        </>,
        { url: `/dashboard?order_status=pending&order_id=${orderId}` },
      )
      await screen.findByText(/We're confirming your payment/)
      await screen.findByText("No receipt")

      await act(() => jest.advanceTimersByTimeAsync(2_000))

      await screen.findByText(`Receipt ${orderId}`)
    })

    const receiptRequestCount = (orderId: number) =>
      makeRequest.mock.calls.filter(
        ([req]) => req.url === mitxonline.urls.orders.receipt(orderId),
      ).length

    test("refreshes the cached receipt once the order is fulfilled, for the receipt page", async () => {
      const { receipt, orderId } = setupProcessingOrder([
        "pending",
        "fulfilled",
      ])
      const fulfilledReceipt = { ...receipt, state: "fulfilled" }
      let releaseRefetch = () => {}
      const refetched = new Promise<void>((resolve) => {
        releaseRefetch = resolve
      })
      let receiptCalls = 0
      setMockResponse.get(mitxonline.urls.orders.receipt(orderId), () =>
        receiptCalls++ === 0 ? receipt : refetched.then(() => fulfilledReceipt),
      )

      const { queryClient } = renderWithProviders(<EnrollmentRedirectAlert />, {
        url: `/dashboard?order_status=pending&order_id=${orderId}`,
      })
      await screen.findByText(/We're confirming your payment/)

      await act(() => jest.advanceTimersByTimeAsync(2_000))

      await waitFor(() => expect(receiptRequestCount(orderId)).toBe(2))
      expect(
        screen.getByRole("link", { name: "View your receipt" }),
      ).toBeInTheDocument()
      await act(async () => releaseRefetch())
      await waitFor(() =>
        expect(
          queryClient.getQueryData(orderQueries.receipt(orderId).queryKey),
        ).toEqual(fulfilledReceipt),
      )
      expect(trackCheckoutCompleted).toHaveBeenCalledTimes(1)
    })

    test("refreshes a receipt that was still loading when the order was fulfilled", async () => {
      const { receipt, orderId } = setupProcessingOrder(["fulfilled"])
      const fulfilledReceipt = { ...receipt, state: "fulfilled" }
      let receiptCalls = 0
      setMockResponse.get(mitxonline.urls.orders.receipt(orderId), () =>
        receiptCalls++ === 0
          ? new Promise((resolve) => setTimeout(() => resolve(receipt), 1_000))
          : fulfilledReceipt,
      )

      const { queryClient } = renderWithProviders(<EnrollmentRedirectAlert />, {
        url: `/dashboard?order_status=pending&order_id=${orderId}`,
      })
      await act(() => jest.advanceTimersByTimeAsync(1_000))

      await waitFor(() =>
        expect(
          queryClient.getQueryData(orderQueries.receipt(orderId).queryKey),
        ).toEqual(fulfilledReceipt),
      )
    })

    test("doesn't refetch a receipt that's already fulfilled", async () => {
      const { receipt, orderId } = setupProcessingOrder(["fulfilled"])
      setMockResponse.get(mitxonline.urls.orders.receipt(orderId), {
        ...receipt,
        state: "fulfilled",
      })

      renderWithProviders(<EnrollmentRedirectAlert />, {
        url: `/dashboard?order_status=pending&order_id=${orderId}`,
      })

      await screen.findByRole("link", { name: "View your receipt" })
      await act(() => jest.advanceTimersByTimeAsync(2_000))
      expect(receiptRequestCount(orderId)).toBe(1)
    })

    test("keeps the generic success alert when the receipt failed to load", async () => {
      const { orderId } = setupProcessingOrder(["pending", "fulfilled"])
      setMockResponse.get(
        mitxonline.urls.orders.receipt(orderId),
        "Server error",
        { code: 500 },
      )

      renderWithProviders(<EnrollmentRedirectAlert />, {
        url: `/dashboard?order_status=pending&order_id=${orderId}`,
      })
      await screen.findByText(/We're confirming your payment/)

      await act(() => jest.advanceTimersByTimeAsync(2_000))

      expect(
        await screen.findByText(
          /Your certificate track enrollment is confirmed/i,
        ),
      ).toBeInTheDocument()
      await act(() => jest.advanceTimersByTimeAsync(2_000))
      expect(
        screen.getByText(/Your certificate track enrollment is confirmed/i),
      ).toBeInTheDocument()
      expect(receiptRequestCount(orderId)).toBe(1)
    })

    test("shows the payment error alert if the order is declined", async () => {
      const { orderId, statusRequestCount } = setupProcessingOrder([
        "pending",
        "declined",
      ])

      renderWithProviders(<EnrollmentRedirectAlert />, {
        url: `/dashboard?order_status=pending&order_id=${orderId}`,
      })
      await screen.findByText(/We're confirming your payment/)

      await act(() => jest.advanceTimersByTimeAsync(2_000))

      expect(
        await screen.findByText(
          /Your payment was declined\. Please try again\./,
        ),
      ).toBeInTheDocument()
      expect(cartLink()).toBeInTheDocument()
      const requests = statusRequestCount()
      await act(() => jest.advanceTimersByTimeAsync(10_000))
      expect(statusRequestCount()).toBe(requests)
      expect(trackCheckoutCompleted).not.toHaveBeenCalled()
    })

    test("stops polling after 30 seconds and says the payment is still processing", async () => {
      const { orderId, statusRequestCount } = setupProcessingOrder(["pending"])

      renderWithProviders(<EnrollmentRedirectAlert />, {
        url: `/dashboard?order_status=pending&order_id=${orderId}`,
      })
      await screen.findByText(/We're confirming your payment/)

      await act(() => jest.advanceTimersByTimeAsync(30_000))

      expect(screen.getByRole("alert")).toHaveTextContent(
        "Your payment is being processed. Your enrollment will be updated once it is complete.",
      )
      const requests = statusRequestCount()
      await act(() => jest.advanceTimersByTimeAsync(10_000))
      expect(statusRequestCount()).toBe(requests)
    })
  })

  test("shows the processing alert without fetching anything when the order is not named", async () => {
    const { queryClient } = renderWithProviders(<EnrollmentRedirectAlert />, {
      url: "/dashboard?order_status=pending",
    })

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Your payment is being processed. Your enrollment will be updated once it is complete.",
    )
    expect(
      screen.queryByRole("link", { name: "View your receipt" }),
    ).not.toBeInTheDocument()
    expect(queryClient.isFetching()).toBe(0)
  })

  test.each([
    {
      orderStatus: "declined",
      text: /Your payment was declined\. Please try again\./,
      contactSupport: false,
      returnToCart: true,
    },
    {
      orderStatus: "canceled",
      text: /Your payment was cancelled\./,
      contactSupport: false,
      returnToCart: false,
    },
    {
      orderStatus: "errored",
      text: /There was an error processing your payment\. Please try again\./,
      contactSupport: true,
      returnToCart: true,
    },
  ])(
    "shows payment error alert for order_status=$orderStatus",
    async ({ orderStatus, text, contactSupport, returnToCart }) => {
      const { location } = renderWithProviders(<EnrollmentRedirectAlert />, {
        url: `/dashboard?order_status=${orderStatus}&order_id=17`,
      })

      const alert = await screen.findByRole("alert")
      expect(alert).toHaveTextContent("Payment Error")
      expect(alert).toHaveTextContent(text)
      expect(Boolean(screen.queryByText("Contact Support"))).toBe(
        contactSupport,
      )
      expect(Boolean(cartLink())).toBe(returnToCart)
      await waitFor(() => {
        expect(location.current.search).toBe("")
      })
      expect(trackCheckoutCompleted).not.toHaveBeenCalled()
    },
  )

  test.each([
    { flag: true, href: CART_VIEW },
    { flag: false, href: legacyCartUrl() },
  ])(
    "a failed payment links to the cart, Learn's with learn-cart $flag",
    async ({ flag, href }) => {
      setLearnCart(flag)
      renderWithProviders(<EnrollmentRedirectAlert />, {
        url: "/dashboard?order_status=declined&order_id=17",
      })

      await screen.findByRole("alert")
      expect(cartLink()).toHaveAttribute("href", href)
    },
  )

  test.each(["refunded", "toString"])(
    "clears params without showing an alert for unrecognized order_status=%s",
    async (orderStatus) => {
      const warnSpy = jest.spyOn(console, "warn").mockImplementation()

      const { location } = renderWithProviders(<EnrollmentRedirectAlert />, {
        url: `/dashboard?order_status=${orderStatus}&order_id=17`,
      })

      await waitFor(() => {
        expect(location.current.search).toBe("")
      })
      expect(screen.queryByRole("alert")).not.toBeInTheDocument()
      expect(warnSpy).toHaveBeenCalledWith(
        expect.stringContaining("Unrecognized order_status"),
        orderStatus,
      )

      warnSpy.mockRestore()
    },
  )

  test("tracks checkout-completed once with order id, course name, and value from receipt", async () => {
    const receipt = mitxonline.factories.orders.order({
      lines: [
        mitxonline.factories.orders.transactionLine({
          content_type: "courserun",
        }),
      ],
      total_price_paid: "199.99",
    })

    setMockResponse.get(mitxonline.urls.orders.receipt(17), receipt)

    renderWithProviders(<EnrollmentRedirectAlert />, {
      url: "/dashboard?order_status=fulfilled&order_id=17",
    })

    await screen.findByRole("alert")

    expect(trackCheckoutCompleted).toHaveBeenCalledTimes(1)
    expect(trackCheckoutCompleted).toHaveBeenCalledWith({
      orderId: 17,
      courseName: receipt.lines[0].content_title,
      value: 199.99,
      readableId: receipt.lines[0].readable_id,
      contentType: receipt.lines[0].content_type,
    })
    expect(mockedPostHogCapture).toHaveBeenCalledTimes(1)
    expect(mockedPostHogCapture).toHaveBeenCalledWith(
      PostHogEvents.CheckoutCompleted,
      {
        orderId: 17,
        courseName: receipt.lines[0].content_title,
        value: 199.99,
        readableId: receipt.lines[0].readable_id,
        contentType: "courserun",
      },
    )
  })

  test("tracks checkout-completed with a null value when the receipt fails to load", async () => {
    setMockResponse.get(mitxonline.urls.orders.receipt(18), "Server error", {
      code: 500,
    })

    renderWithProviders(<EnrollmentRedirectAlert />, {
      url: "/dashboard?order_status=fulfilled&order_id=18",
    })

    await screen.findByRole("alert")

    expect(trackCheckoutCompleted).toHaveBeenCalledTimes(1)
    expect(trackCheckoutCompleted).toHaveBeenCalledWith({
      orderId: 18,
      courseName: undefined,
      value: null,
      readableId: undefined,
      contentType: undefined,
    })
    expect(mockedPostHogCapture).toHaveBeenCalledWith(
      PostHogEvents.CheckoutCompleted,
      {
        orderId: 18,
        courseName: undefined,
        value: null,
        readableId: undefined,
        contentType: undefined,
      },
    )
  })

  test("does not track checkout-completed for non-paid alerts", async () => {
    renderWithProviders(<EnrollmentRedirectAlert />, {
      url: "/dashboard?enrollment_status=success&enrollment_title=Data+Science",
    })

    await screen.findByRole("alert")

    expect(trackCheckoutCompleted).not.toHaveBeenCalled()
    expect(mockedPostHogCapture).not.toHaveBeenCalled()
  })

  test.each([
    {
      label: "non-numeric",
      url: "order_status=fulfilled&order_id=not-a-number",
    },
    { label: "missing", url: "order_status=fulfilled" },
  ])(
    "clears params without showing an alert when order_id is $label",
    async ({ url }) => {
      const warnSpy = jest.spyOn(console, "warn").mockImplementation()

      const { location } = renderWithProviders(<EnrollmentRedirectAlert />, {
        url: `/dashboard?${url}`,
      })

      await waitFor(() => {
        expect(location.current.search).toBe("")
      })
      expect(screen.queryByRole("alert")).not.toBeInTheDocument()

      warnSpy.mockRestore()
    },
  )

  test("renders nothing and does not trigger side effects when no alert params are present", async () => {
    const { queryClient } = renderWithProviders(<EnrollmentRedirectAlert />, {
      url: "/dashboard",
    })

    // Flush any pending effects/state transitions before asserting absence.
    // eslint-disable-next-line testing-library/no-unnecessary-act
    await act(async () => {})

    expect(screen.queryByRole("alert")).not.toBeInTheDocument()
    expect(queryClient.isFetching()).toBe(0)
  })
})
