import React from "react"
import { makeRequest } from "api/test-utils"
import { urls as mitxUrls, factories } from "api/mitxonline-test-utils"
import type { CheckoutError, User } from "@mitodl/mitxonline-api-axios/v0"
import { ErrorEnum } from "@mitodl/mitxonline-api-axios/v0"
import { enrollmentKeys } from "api/mitxonline-hooks/enrollment"
import {
  act,
  renderWithProviders,
  screen,
  setMockResponse,
  setupLocationMock,
  user,
  waitFor,
  within,
} from "@/test-utils"
import { formatMoney, legacyCartUrl } from "@/common/mitxonline"
import { DASHBOARD_MY_LEARNING } from "@/common/urls"
import CartPage from "./CartPage"
import {
  getSummaryAmount,
  setupCourseRunBasket,
  UK_ADDRESS,
  UK_COUNTRIES,
  ukProfile,
} from "./test-utils"

const requests = (method: string, url: string) =>
  jest
    .mocked(makeRequest)
    .mock.calls.filter(
      ([request]) => request.method === method && request.url === url,
    )
const checkoutCalls = () => requests("post", mitxUrls.baskets.checkout())

/** A cart for a course run, for a learner with a complete UK profile. */
const setupCart = ({
  profile = {},
  prices,
}: {
  profile?: Partial<User>
  prices?: NonNullable<Parameters<typeof setupCourseRunBasket>[0]>["prices"]
} = {}) => {
  const cart = setupCourseRunBasket({ prices })
  setMockResponse.get(mitxUrls.userMe.get(), ukProfile(profile))
  setMockResponse.get(mitxUrls.countries.list(), UK_COUNTRIES)
  setMockResponse.patch(mitxUrls.userMe.get(), null)
  return cart
}

const eligibilityUrl = (runId: number) =>
  mitxUrls.enrollmentEligibility.courseRun(runId)

const setCheckout = (body: unknown, code = 200) =>
  setMockResponse.post(mitxUrls.baskets.checkout(), body, { code })

const refuseCheckout = (
  overrides: Partial<CheckoutError> | (() => Partial<CheckoutError>),
  code = 400,
) =>
  setCheckout(
    typeof overrides === "function"
      ? () => factories.baskets.checkoutError(overrides())
      : factories.baskets.checkoutError(overrides),
    code,
  )

/** A response body that arrives `ms` after each request, for what waits on it. */
const later =
  <T,>(body: T, ms = 50) =>
  () =>
    new Promise<T>((resolve) => setTimeout(() => resolve(body), ms))

const continueButton = () =>
  screen.findByRole("button", { name: "Continue to payment" })

const clickContinue = async () => user.click(await continueButton())

const DECLINED = "We can't complete your enrollment. Error code: CS_700."
const STRIPE_NOTE =
  "You'll enter your payment details on Stripe's secure checkout page."

describe("CartPage payment", () => {
  setupLocationMock()
  const assign = () => jest.mocked(window.location.assign)

  test("Continue goes to Stripe, leaving the compliance check to checkout", async () => {
    const { run } = setupCart()
    const payload = factories.baskets.checkoutPayload()
    setCheckout(payload)
    renderWithProviders(<CartPage />)

    await clickContinue()

    await waitFor(() => expect(assign()).toHaveBeenCalledWith(payload.url))
    expect(requests("post", eligibilityUrl(run.id))).toHaveLength(0)
  })

  test("Continue says payment happens on Stripe", async () => {
    setupCart()
    renderWithProviders(<CartPage />)

    expect(await continueButton()).toHaveAccessibleDescription(STRIPE_NOTE)
  })

  test("a free order's button says Complete enrollment and nothing about Stripe", async () => {
    setupCart({ prices: { discounted_price: "0.00" } })
    renderWithProviders(<CartPage />)

    expect(
      await screen.findByRole("button", { name: "Complete enrollment" }),
    ).not.toHaveAccessibleDescription()
    expect(screen.queryByText(STRIPE_NOTE)).not.toBeInTheDocument()
  })

  test("the incomplete profile's Continue to payment saves once and goes to Stripe", async () => {
    const { run } = setupCart({
      profile: { compliance_missing_fields: ["city"] },
    })
    const payload = factories.baskets.checkoutPayload()
    setCheckout(payload)
    renderWithProviders(<CartPage />)

    await clickContinue()

    await waitFor(() => expect(assign()).toHaveBeenCalledWith(payload.url))
    expect(requests("patch", mitxUrls.userMe.get())).toHaveLength(1)
    expect(requests("post", eligibilityUrl(run.id))).toHaveLength(0)
    // The page leaves for Stripe showing the summary, as the back/forward cache
    // brings it back.
    await screen.findByRole("button", { name: "Edit" })
  })

  test("saving the address shows the basket's new tax", async () => {
    const { basket, setBasket } = setupCart()
    const tax = factories.baskets.taxLine()
    // MITx Online taxes the basket by the saved country.
    setMockResponse.patch(mitxUrls.userMe.get(), () => {
      setBasket({
        ...basket,
        taxes: [tax],
        tax_amount: tax.tax_amount,
        grand_total: (
          Number(basket.discounted_price) + Number(tax.tax_amount)
        ).toFixed(2),
      })
      return null
    })
    renderWithProviders(<CartPage />)
    await user.click(await screen.findByRole("button", { name: "Edit" }))

    await user.click(screen.getByRole("button", { name: "Save" }))

    await waitFor(() =>
      expect(
        getSummaryAmount(`${tax.tax_rate_name} (${Number(tax.rate)}%)`),
      ).toBe(formatMoney(tax.tax_amount)),
    )
  })

  test("the incomplete profile's Continue stops on the tax its address adds, then pays it", async () => {
    const { basket, setBasket } = setupCart({
      profile: { compliance_missing_fields: ["city"] },
    })
    const tax = factories.baskets.taxLine()
    // MITx Online taxes the basket by the saved country.
    setMockResponse.patch(mitxUrls.userMe.get(), () => {
      setBasket({
        ...basket,
        taxes: [tax],
        tax_amount: tax.tax_amount,
        grand_total: (
          Number(basket.discounted_price) + Number(tax.tax_amount)
        ).toFixed(2),
      })
      return null
    })
    const payload = factories.baskets.checkoutPayload()
    setCheckout(payload)
    renderWithProviders(<CartPage />)

    await clickContinue()

    const notice = await screen.findByText(
      "The tax for your location changed. Please review your order summary, then continue to payment.",
    )
    expect(checkoutCalls()).toHaveLength(0)
    // The saved address shows as the summary, with focus left on the notice.
    await screen.findByRole("button", { name: "Edit" })
    expect(document.activeElement).toContainElement(notice)
    await clickContinue()
    await waitFor(() => expect(assign()).toHaveBeenCalledWith(payload.url))
  })

  test("the incomplete profile's Continue to payment shows the form's errors and saves nothing", async () => {
    setupCart({
      profile: {
        compliance_missing_fields: ["city"],
        legal_address: { ...UK_ADDRESS, city: "" },
      },
    })
    renderWithProviders(<CartPage />)

    await clickContinue()

    const city = screen.getByRole("textbox", { name: "City" })
    await waitFor(() => expect(city).toHaveFocus())
    expect(city).toHaveAttribute("aria-invalid", "true")
    expect(requests("patch", mitxUrls.userMe.get())).toHaveLength(0)
    expect(checkoutCalls()).toHaveLength(0)
  })

  test("while the incomplete profile saves, Continue and Apply wait", async () => {
    setupCart({ profile: { compliance_missing_fields: ["city"] } })
    setMockResponse.patch(mitxUrls.userMe.get(), later(null))
    const payload = factories.baskets.checkoutPayload()
    setCheckout(payload)
    renderWithProviders(<CartPage />)
    await user.type(
      await screen.findByRole("textbox", { name: "Discount code" }),
      "SAVE",
    )

    await clickContinue()

    const button = await continueButton()
    expect(button).toBeDisabled()
    within(button).getByRole("progressbar")
    expect(screen.getByRole("button", { name: "Apply" })).toBeDisabled()
    // Finishes inside the test, so no request outlives its mocks.
    await waitFor(() => expect(assign()).toHaveBeenCalledWith(payload.url))
  })

  test("with Edit's form open and unchanged, Continue closes it and checks out with the saved address", async () => {
    setupCart()
    const payload = factories.baskets.checkoutPayload()
    setCheckout(payload)
    renderWithProviders(<CartPage />)
    await user.click(await screen.findByRole("button", { name: "Edit" }))

    await clickContinue()

    expect(
      screen.queryByRole("textbox", { name: "City" }),
    ).not.toBeInTheDocument()
    await waitFor(() => expect(assign()).toHaveBeenCalledWith(payload.url))
    expect(requests("patch", mitxUrls.userMe.get())).toHaveLength(0)
  })

  test("changing Edit's form disables Continue until it's saved", async () => {
    setupCart()
    renderWithProviders(<CartPage />)
    await user.click(await screen.findByRole("button", { name: "Edit" }))

    await user.type(screen.getByRole("textbox", { name: "City" }), "shire")

    expect(await continueButton()).toBeDisabled()
    expect(await continueButton()).toHaveAccessibleDescription(
      `Save your address to continue to payment. ${STRIPE_NOTE}`,
    )
    const unsaved = screen.getByText(
      "Save your address to continue to payment.",
    )
    expect(unsaved).toHaveAttribute("role", "status")
    expect(
      unsaved.compareDocumentPosition(screen.getByText(STRIPE_NOTE)) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
    await user.click(screen.getByRole("button", { name: "Save" }))
    await waitFor(async () => expect(await continueButton()).toBeEnabled())
  })

  test("a non-Stripe gateway hands the learner to MITx Online's cart", async () => {
    const { basket } = setupCart()
    setCheckout(
      factories.baskets.checkoutPayload({
        method: "POST",
        url: "https://testsecureacceptance.cybersource.com/pay",
      }),
    )
    renderWithProviders(<CartPage />)

    await clickContinue()

    await waitFor(() =>
      expect(assign()).toHaveBeenCalledWith(legacyCartUrl(basket.id)),
    )
  })

  test("a free order goes to the dashboard's enrolled alert, with its enrollments refetched", async () => {
    setupCart()
    const payload = factories.baskets.checkoutPayload({ no_checkout: true })
    setCheckout(payload)
    const { location: router, queryClient } = renderWithProviders(<CartPage />)
    const enrollments = enrollmentKeys.courseRunEnrollmentsList()
    queryClient.setQueryData(enrollments, [])

    await clickContinue()

    await waitFor(() => expect(router.current.pathname).toBe("/dashboard"))
    expect(queryClient.getQueryState(enrollments)?.isInvalidated).toBe(true)
    expect(router.current.searchParams.get("order_status")).toBe("fulfilled")
    expect(router.current.searchParams.get("order_id")).toBe(
      String(payload.order_id),
    )
  })

  test("profile-incomplete reopens the form on the missing fields", async () => {
    setupCart()
    refuseCheckout({
      error: ErrorEnum.ProfileIncomplete,
      missing_fields: ["last_name", "email"],
    })
    renderWithProviders(<CartPage />)

    await clickContinue()

    const lastName = await screen.findByRole("textbox", { name: "Last Name" })
    await waitFor(() => expect(lastName).toHaveFocus())
    expect(lastName).toHaveAttribute("aria-invalid", "true")
    screen.getByText(
      "We couldn't verify some of your details. Please check the highlighted fields and try again.",
    )
    expect(
      screen.queryByRole("button", { name: "Cancel" }),
    ).not.toBeInTheDocument()
  })

  test("the incomplete profile's Continue keeps its form open when checkout sends back fields", async () => {
    setupCart({ profile: { compliance_missing_fields: ["city"] } })
    refuseCheckout({
      error: ErrorEnum.ProfileIncomplete,
      missing_fields: ["last_name"],
    })
    renderWithProviders(<CartPage />)
    const city = await screen.findByRole("textbox", { name: "City" })

    await clickContinue()

    const lastName = screen.getByRole("textbox", { name: "Last Name" })
    await waitFor(() => expect(lastName).toHaveFocus())
    expect(lastName).toHaveAttribute("aria-invalid", "true")
    // The same form, never swapped for the summary while checkout ran.
    expect(city).toBeInTheDocument()
    expect(requests("patch", mitxUrls.userMe.get())).toHaveLength(1)
  })

  test("profile-incomplete on a field the country doesn't show explains it, each time", async () => {
    setupCart()
    refuseCheckout({
      error: ErrorEnum.ProfileIncomplete,
      missing_fields: ["state"],
    })
    renderWithProviders(<CartPage />)

    await clickContinue()

    const notice = await screen.findByText(
      "We couldn't verify your address. Please review it and try again.",
    )
    await waitFor(() => expect(document.activeElement).toContainElement(notice))
    await clickContinue()
    await waitFor(() => expect(checkoutCalls()).toHaveLength(2))
    await waitFor(() => expect(document.activeElement).toContainElement(notice))
  })

  test("fields checkout sent back aren't highlighted once it moves on", async () => {
    setupCart()
    let calls = 0
    refuseCheckout(() =>
      calls++ === 0
        ? { error: ErrorEnum.ProfileIncomplete, missing_fields: ["last_name"] }
        : { error: ErrorEnum.EnrollBlocked },
    )
    renderWithProviders(<CartPage />)
    await clickContinue()
    await waitFor(() =>
      expect(screen.getByRole("textbox", { name: "Last Name" })).toHaveFocus(),
    )

    await clickContinue()
    await user.click(await screen.findByRole("button", { name: "Edit" }))

    expect(screen.getByRole("textbox", { name: "Last Name" })).toHaveAttribute(
      "aria-invalid",
      "false",
    )
    expect(
      screen.queryByText(
        "We couldn't verify some of your details. Please check the highlighted fields and try again.",
      ),
    ).not.toBeInTheDocument()
  })

  test("profile-incomplete naming only fields the form doesn't collect sends the learner to support", async () => {
    setupCart()
    refuseCheckout({
      error: ErrorEnum.ProfileIncomplete,
      missing_fields: ["email"],
    })
    renderWithProviders(<CartPage />)

    await clickContinue()

    const alert = await screen.findByRole("alert")
    within(alert).getByText(
      "We couldn't start checkout because your account is missing some details.",
    )
    within(alert).getByRole("link", { name: "Contact Support" })
    expect(
      screen.queryByRole("textbox", { name: "First Name" }),
    ).not.toBeInTheDocument()
  })

  test("a compliance decline shows the final message and no payment", async () => {
    setupCart()
    refuseCheckout({
      error: ErrorEnum.EnrollComplianceDeclined,
      reason_code: "CS_700",
    })
    renderWithProviders(<CartPage />)

    await clickContinue()

    const message = await screen.findByText(DECLINED)
    await waitFor(() =>
      expect(document.activeElement).toContainElement(message),
    )
    expect(
      screen.queryByRole("button", { name: "Continue to payment" }),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByRole("button", { name: "Why?" }),
    ).not.toBeInTheDocument()
  })

  test("discount-invalid refreshes the summary and says the price changed", async () => {
    const { basket, setBasket } = setupCart()
    // A discount stops applying between the cart's last load and checkout.
    refuseCheckout(() => {
      setBasket({
        ...basket,
        discounted_price: "999.00",
        grand_total: "999.00",
      })
      return { error: ErrorEnum.DiscountInvalid }
    })
    renderWithProviders(<CartPage />)

    await clickContinue()

    await screen.findByText(
      "Your price changed. Please review your order summary, then continue to payment.",
    )
    await waitFor(() =>
      expect(getSummaryAmount("Total")).toBe(formatMoney("999.00")),
    )
  })

  test("location-changed refreshes the summary and says the tax changed", async () => {
    const { basket, setBasket } = setupCart()
    // Checkout locates the learner somewhere taxed.
    const tax = factories.baskets.taxLine({ tax_amount: "18.00" })
    refuseCheckout(() => {
      setBasket({
        ...basket,
        taxes: [tax],
        tax_amount: "18.00",
        grand_total: (Number(basket.discounted_price) + 18).toFixed(2),
      })
      return { error: ErrorEnum.LocationChanged, location_changed: true }
    })
    renderWithProviders(<CartPage />)

    await clickContinue()

    await screen.findByText(
      "The tax for your location changed. Please review your order summary, then continue to payment.",
    )
    await waitFor(() =>
      expect(getSummaryAmount("Total")).toBe(
        formatMoney(Number(basket.discounted_price) + 18),
      ),
    )
  })

  test("enroll-blocked says so", async () => {
    setupCart()
    refuseCheckout({ error: ErrorEnum.EnrollBlocked })
    renderWithProviders(<CartPage />)

    await clickContinue()

    await screen.findByText(
      "We're sorry, your country is currently blocked from enrolling in this course.",
    )
  })

  test("payment-pending-processing with its order goes to the dashboard's alert for it", async () => {
    setupCart()
    refuseCheckout({ error: ErrorEnum.PaymentPendingProcessing, order_id: 42 })
    const { location: router } = renderWithProviders(<CartPage />)

    await clickContinue()

    await waitFor(() => expect(router.current.pathname).toBe("/dashboard"))
    expect(router.current.searchParams.get("order_status")).toBe("pending")
    expect(router.current.searchParams.get("order_id")).toBe("42")
  })

  test("leaving the cart while checkout runs doesn't follow its pending refusal to the dashboard", async () => {
    setupCart()
    setCheckout(
      later(
        factories.baskets.checkoutError({
          error: ErrorEnum.PaymentPendingProcessing,
          order_id: 42,
        }),
      ),
      400,
    )
    const { view, location: router } = renderWithProviders(<CartPage />)
    await clickContinue()
    await waitFor(() => expect(checkoutCalls()).toHaveLength(1))

    view.unmount()

    await new Promise((resolve) => setTimeout(resolve, 100))
    expect(router.current.pathname).not.toBe("/dashboard")
  })

  test("enroll-duplicated says the learner is already enrolled, with links to My Learning and support", async () => {
    setupCart()
    refuseCheckout({ error: ErrorEnum.EnrollDuplicated })
    renderWithProviders(<CartPage />)

    await clickContinue()

    const alert = await screen.findByRole("alert")
    await waitFor(() =>
      expect(alert).toHaveTextContent(
        "You are already enrolled in this course. Go to My Learning. Contact Support for assistance.",
      ),
    )
    expect(
      within(alert).getByRole("link", { name: "Go to My Learning" }),
    ).toHaveAttribute("href", DASHBOARD_MY_LEARNING)
    within(alert).getByRole("link", { name: "Contact Support" })
  })

  test("course-non-upgradable says the upgrade deadline has passed", async () => {
    setupCart()
    refuseCheckout({ error: ErrorEnum.CourseNonUpgradable })
    renderWithProviders(<CartPage />)

    await clickContinue()

    await screen.findByText(
      "The upgrade deadline for a course in your cart has passed. You can retake and pay for this course the next time it runs.",
    )
  })

  test("any other refusal asks the learner to try again, focused and announced", async () => {
    setupCart()
    refuseCheckout({ error: ErrorEnum.PaymentError }, 502)
    renderWithProviders(<CartPage />)

    await clickContinue()

    const alert = await screen.findByRole("alert")
    await within(alert).findByText(
      "We couldn't start checkout. Please try again.",
    )
    expect(document.activeElement).not.toBe(document.body)
    expect(document.activeElement).toContainElement(alert)
    expect(await continueButton()).toBeEnabled()
  })

  test("basket-empty shows the empty cart", async () => {
    setupCart()
    // The basket empties between Continue's refetch and the checkout POST.
    refuseCheckout(() => {
      setMockResponse.get(mitxUrls.baskets.current(), [])
      return { error: ErrorEnum.BasketEmpty }
    })
    renderWithProviders(<CartPage />)

    await clickContinue()

    await screen.findByText("Your cart is empty.")
  })

  test("a basket that can't be refetched asks the learner to try again", async () => {
    setupCart()
    renderWithProviders(<CartPage />)
    await continueButton()
    setMockResponse.get(mitxUrls.baskets.current(), null, { code: 500 })

    await clickContinue()

    await screen.findByText("We couldn't start checkout. Please try again.")
    expect(await continueButton()).toBeEnabled()
    expect(checkoutCalls()).toHaveLength(0)
  })

  test("a Stripe payload whose URL isn't https asks the learner to try again", async () => {
    setupCart()
    setCheckout(
      factories.baskets.checkoutPayload({ url: "javascript:alert(1)" }),
    )
    renderWithProviders(<CartPage />)

    await clickContinue()

    await screen.findByText("We couldn't start checkout. Please try again.")
    expect(assign()).not.toHaveBeenCalled()
  })

  test("a basket taxed since it loaded says the tax changed", async () => {
    const { basket, setBasket } = setupCart()
    setCheckout(factories.baskets.checkoutPayload())
    renderWithProviders(<CartPage />)
    await continueButton()
    const tax = factories.baskets.taxLine()
    setBasket({
      ...basket,
      taxes: [tax],
      tax_amount: tax.tax_amount,
      grand_total: (
        Number(basket.discounted_price) + Number(tax.tax_amount)
      ).toFixed(2),
    })

    await clickContinue()

    await screen.findByText(
      "The tax for your location changed. Please review your order summary, then continue to payment.",
    )
    expect(checkoutCalls()).toHaveLength(0)
  })

  test("a basket repriced since it loaded is shown instead of paid for", async () => {
    const { basket, setBasket } = setupCart()
    setCheckout(factories.baskets.checkoutPayload())
    renderWithProviders(<CartPage />)
    await continueButton()
    const repriced = {
      ...basket,
      discounted_price: "1.00",
      grand_total: "1.00",
    }
    setBasket(repriced)

    await clickContinue()

    await screen.findByText(
      "Your cart changed since this page loaded. Please review it, then continue to payment.",
    )
    expect(getSummaryAmount("Total")).toBe(formatMoney(repriced.grand_total))
    expect(checkoutCalls()).toHaveLength(0)
  })

  test("while checkout is in flight, Edit and Apply wait", async () => {
    setupCart()
    setCheckout(factories.baskets.checkoutPayload())
    renderWithProviders(<CartPage />)
    await user.type(
      await screen.findByRole("textbox", { name: "Discount code" }),
      "SAVE",
    )

    await clickContinue()

    expect(await continueButton()).toBeDisabled()
    expect(screen.getByRole("button", { name: "Edit" })).toBeDisabled()
    expect(screen.getByRole("button", { name: "Apply" })).toBeDisabled()
  })

  test("while a discount code is being applied, Edit's Save waits", async () => {
    const { basket } = setupCart()
    setMockResponse.post(
      mitxUrls.baskets.addDiscount("SAVE"),
      later(factories.baskets.addDiscountResponse(basket)),
    )
    renderWithProviders(<CartPage />)
    await user.click(await screen.findByRole("button", { name: "Edit" }))
    await user.type(
      screen.getByRole("textbox", { name: "Discount code" }),
      "SAVE",
    )

    await user.click(screen.getByRole("button", { name: "Apply" }))

    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled()
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Save" })).toBeEnabled(),
    )
  })

  test("while a discount code is being applied, Continue waits", async () => {
    const { basket } = setupCart()
    setMockResponse.post(
      mitxUrls.baskets.addDiscount("SAVE"),
      later(factories.baskets.addDiscountResponse(basket)),
    )
    renderWithProviders(<CartPage />)
    await user.type(
      await screen.findByRole("textbox", { name: "Discount code" }),
      "SAVE",
    )

    await user.click(screen.getByRole("button", { name: "Apply" }))

    expect(await continueButton()).toBeDisabled()
    await waitFor(async () => expect(await continueButton()).toBeEnabled())
  })

  test("leaving the cart while Continue refetches the basket doesn't check out", async () => {
    const { basket } = setupCart()
    setCheckout(factories.baskets.checkoutPayload())
    const { view } = renderWithProviders(<CartPage />)
    await continueButton()
    setMockResponse.get(mitxUrls.baskets.current(), later([basket]))
    await clickContinue()

    view.unmount()

    await new Promise((resolve) => setTimeout(resolve, 100))
    expect(checkoutCalls()).toHaveLength(0)
    expect(assign()).not.toHaveBeenCalled()
  })

  test("double-clicking Continue checks out once", async () => {
    setupCart()
    setCheckout(factories.baskets.checkoutPayload())
    renderWithProviders(<CartPage />)

    await user.dblClick(await continueButton())

    await waitFor(() => expect(assign()).toHaveBeenCalled())
    expect(checkoutCalls()).toHaveLength(1)
  })

  test("returning from Stripe through the back/forward cache leaves Continue usable", async () => {
    setupCart()
    setCheckout(factories.baskets.checkoutPayload())
    renderWithProviders(<CartPage />)
    await clickContinue()
    await waitFor(() => expect(assign()).toHaveBeenCalled())
    expect(await continueButton()).toBeDisabled()

    act(() => {
      window.dispatchEvent(
        Object.assign(new Event("pageshow"), { persisted: true }),
      )
    })

    expect(await continueButton()).toBeEnabled()
  })

  test("Stripe's back arrow shows the cancelled notice and clears the param", async () => {
    setupCart()
    const replaceState = jest.spyOn(window.history, "replaceState")
    renderWithProviders(<CartPage />, { url: "/cart?order_status=canceled" })

    await screen.findByText("Your payment was cancelled.")
    expect(screen.queryByText(/Payment Error/)).not.toBeInTheDocument()
    expect(replaceState).toHaveBeenCalledWith(
      null,
      "",
      expect.not.stringContaining("order_status"),
    )
  })
})
