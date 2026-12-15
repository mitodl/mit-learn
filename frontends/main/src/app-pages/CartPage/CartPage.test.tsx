import React from "react"
import { setMockResponse } from "api/test-utils"
import * as mitxonline from "api/mitxonline-test-utils"
import type { BasketWithProduct } from "@mitodl/mitxonline-api-axios/v0"
import type {
  CourseRunV2,
  CourseWithCourseRunsSerializerV2,
} from "@mitodl/mitxonline-api-axios/v2"
import { DiscountResultEnum } from "@mitodl/mitxonline-api-axios/v0"
import {
  renderWithProviders,
  screen,
  user,
  waitFor,
  within,
} from "@/test-utils"
import * as urls from "@/common/urls"
import { formatPrice } from "@/common/mitxonline"
import CartPage from "./CartPage"

const { factories } = mitxonline
const mitxUrls = mitxonline.urls

const money = (amount: string) => formatPrice(amount, { avoidCents: false })

const daysFromNow = (days: number) =>
  new Date(Date.now() + days * 24 * 60 * 60 * 1000).toISOString()

/** A basket for a run of `course`, and the course's response. */
const setupCourseRunBasket = ({
  run = factories.courses.courseRun(),
  course = factories.courses.course({ courseruns: [run] }),
  prices = {},
}: {
  run?: CourseRunV2
  course?: CourseWithCourseRunsSerializerV2
  prices?: Partial<Pick<BasketWithProduct, "total_price" | "discounted_price">>
} = {}) => {
  const basket = factories.baskets.basket({
    ...prices,
    basket_items: [
      factories.baskets.basketItem({
        product: factories.baskets.product({
          purchasable_object: factories.baskets.courseRunPurchasable({
            id: run.id,
            course: { id: course.id, title: course.title, page: null },
          }),
        }),
      }),
    ],
  })
  setMockResponse.get(mitxUrls.baskets.current(), [basket])
  setMockResponse.get(mitxUrls.courses.coursesList({ id: [course.id] }), {
    count: 1,
    next: null,
    previous: null,
    results: [course],
  })
  return { basket, course, run }
}

const setupBasket = (basket: BasketWithProduct) =>
  setMockResponse.get(mitxUrls.baskets.current(), [basket])

const getSummary = () => screen.getByRole("region", { name: "Order summary" })

/** The amount in the summary row labeled `label`. */
const getSummaryAmount = (label: string) =>
  within(getSummary()).getByText(label).nextElementSibling?.textContent

describe("CartPage product", () => {
  test("shows the course run with the card's labels and the basket's price", async () => {
    const run = factories.courses.courseRun({
      start_date: "2030-03-04T12:00:00Z",
    })
    const course = factories.courses.course({
      courseruns: [run],
      certificate_available: true,
      certificate_type: "Certificate of Completion",
    })
    const { basket } = setupCourseRunBasket({ run, course })
    renderWithProviders(<CartPage />)

    const product = await screen.findByRole("region", { name: course.title })
    await within(product).findByText("Course")
    within(product).getByText("Certificate")
    within(product).getByText("Starts: Mar 4, 2030")
    within(product).getByText(money(basket.basket_items[0].product.price))
  })

  test("shows 'Starts: Anytime' for a self-paced run already underway", async () => {
    const run = factories.courses.courseRun({
      is_self_paced: true,
      is_archived: false,
      start_date: daysFromNow(-30),
    })
    setupCourseRunBasket({ run })
    renderWithProviders(<CartPage />)

    await screen.findByText("Starts: Anytime")
  })

  test("shows a program with the program card's type label and start", async () => {
    const program = factories.programs.program({ availability: "anytime" })
    setupBasket(
      factories.baskets.basket({
        basket_items: [
          factories.baskets.basketItem({
            product: factories.baskets.product({
              purchasable_object: factories.baskets.programPurchasable({
                id: program.id,
                title: program.title,
              }),
            }),
          }),
        ],
      }),
    )
    setMockResponse.get(mitxUrls.programs.programDetail(program.id), program)
    renderWithProviders(<CartPage />)

    const product = await screen.findByRole("region", { name: program.title })
    await within(product).findByText("Program")
    within(product).getByText("Starts: Anytime")
  })

  test("labels the certificate track of a run that offers one, as the card does", async () => {
    const run = factories.courses.courseRun({
      enrollment_modes: [
        factories.courses.enrollmentMode({ requires_payment: false }),
        factories.courses.enrollmentMode({ requires_payment: true }),
      ],
    })
    const course = factories.courses.course({
      courseruns: [run],
      certificate_available: false,
      certificate_type: "Certificate of Completion",
    })
    setupCourseRunBasket({ run, course })
    renderWithProviders(<CartPage />)

    const product = await screen.findByRole("region", { name: course.title })
    await within(product).findByText("Certificate")
  })
})

describe("CartPage order summary", () => {
  test("shows the basket's price, discount and total, and the product at its list price", async () => {
    const { basket, course } = setupCourseRunBasket({
      prices: { total_price: "1000.00", discounted_price: "750.00" },
    })
    renderWithProviders(<CartPage />)

    await screen.findByRole("region", { name: "Order summary" })
    expect(getSummaryAmount("Price")).toBe(money("1000.00"))
    expect(getSummaryAmount("Discount")).toBe(`-${money("250.00")}`)
    expect(getSummaryAmount("Total")).toBe(money("750.00"))
    const product = screen.getByRole("region", { name: course.title })
    within(product).getByText(money(basket.basket_items[0].product.price))
  })

  test("shows no discount row for an undiscounted basket", async () => {
    setupCourseRunBasket()
    renderWithProviders(<CartPage />)

    await screen.findByRole("region", { name: "Order summary" })
    expect(within(getSummary()).queryByText("Discount")).not.toBeInTheDocument()
  })
})

describe("CartPage discount code", () => {
  const INVALID = "This code isn't valid for this item."

  const applyCode = async (code: string) => {
    const field = await screen.findByRole("textbox", { name: "Discount code" })
    await user.type(field, code)
    await user.click(screen.getByRole("button", { name: "Apply" }))
  }

  test("updates the summary when the code is applied", async () => {
    const { basket } = setupCourseRunBasket()
    const repriced = factories.baskets.addDiscountResponse({
      ...basket,
      discounted_price: "1.00",
    })
    setMockResponse.post(mitxUrls.baskets.addDiscount("SAVE"), repriced)
    renderWithProviders(<CartPage />)

    await applyCode("SAVE")

    await screen.findByText("Discount code applied.")
    expect(getSummaryAmount("Total")).toBe(money("1.00"))
  })

  test.each([
    {
      result: DiscountResultEnum.NotBetter,
      message:
        "This code doesn't lower your price, so your current discount stays.",
    },
    {
      result: DiscountResultEnum.ContractCodeKept,
      message:
        "Your organization's pricing applies to this item, so this code can't be added to it.",
    },
  ])("says so when the result is $result", async ({ result, message }) => {
    const { basket } = setupCourseRunBasket()
    setMockResponse.post(
      mitxUrls.baskets.addDiscount("SAVE"),
      factories.baskets.addDiscountResponse({
        ...basket,
        discount_result: result,
      }),
    )
    renderWithProviders(<CartPage />)

    await applyCode("SAVE")

    await screen.findByText(message)
  })

  test("shows an error under the field for an unknown or ineligible code", async () => {
    setupCourseRunBasket()
    setMockResponse.post(
      mitxUrls.baskets.addDiscount("NOPE"),
      { error: "Discount 'NOPE' not found" },
      { code: 404 },
    )
    renderWithProviders(<CartPage />)

    await applyCode("NOPE")

    const field = screen.getByRole("textbox", { name: "Discount code" })
    await waitFor(() => expect(field).toHaveAccessibleDescription(INVALID))
    expect(field).toHaveAttribute("aria-invalid", "true")
    expect(within(getSummary()).getByRole("status")).toHaveTextContent(INVALID)
  })

  test("shows the empty cart when a code is refused because the basket was emptied elsewhere", async () => {
    setupCourseRunBasket()
    setMockResponse.post(mitxUrls.baskets.addDiscount("SAVE"), null, {
      code: 404,
    })
    renderWithProviders(<CartPage />)
    await screen.findByRole("textbox", { name: "Discount code" })
    setMockResponse.get(mitxUrls.baskets.current(), [])

    await applyCode("SAVE")

    await screen.findByText("Your cart is empty.")
  })

  test("asks the learner to try again when the code couldn't be checked", async () => {
    setupCourseRunBasket()
    setMockResponse.post(mitxUrls.baskets.addDiscount("SAVE"), null, {
      code: 500,
    })
    renderWithProviders(<CartPage />)

    await applyCode("SAVE")

    await screen.findByText("We couldn't check this code. Please try again.")
  })

  test("can't send an empty code", async () => {
    setupCourseRunBasket()
    renderWithProviders(<CartPage />)

    const field = await screen.findByRole("textbox", { name: "Discount code" })
    await user.type(field, "   ")

    expect(screen.getByRole("button", { name: "Apply" })).toBeDisabled()
  })
})

describe("CartPage empty basket", () => {
  test.each([
    { name: "no basket", baskets: [] },
    {
      name: "a basket with no items",
      baskets: [factories.baskets.basket({ basket_items: [] })],
    },
  ])("links to the catalog when the learner has $name", async ({ baskets }) => {
    setMockResponse.get(mitxUrls.baskets.current(), baskets)
    renderWithProviders(<CartPage />)

    await screen.findByText("Your cart is empty.")
    expect(
      screen.getByRole("link", { name: "Browse courses and programs" }),
    ).toHaveAttribute("href", urls.SEARCH)
  })
})
