import React from "react"
import { setMockResponse } from "api/test-utils"
import * as mitxonline from "api/mitxonline-test-utils"
import type {
  BasketWithProduct,
  V0Discount,
} from "@mitodl/mitxonline-api-axios/v0"
import {
  DiscountResultEnum,
  DiscountTypeEnum,
  PaymentTypeEnum,
} from "@mitodl/mitxonline-api-axios/v0"
import {
  renderWithProviders,
  screen,
  user,
  waitFor,
  within,
} from "@/test-utils"
import * as urls from "@/common/urls"
import { formatMoney } from "@/app-pages/ReceiptPage/receiptUtils"
import CartPage from "./CartPage"
import { getSummaryAmount, setupCourseRunBasket } from "./test-utils"

const { factories } = mitxonline
const mitxUrls = mitxonline.urls

const daysFromNow = (days: number) =>
  new Date(Date.now() + days * 24 * 60 * 60 * 1000).toISOString()

const setupBasket = (basket: BasketWithProduct) =>
  setMockResponse.get(mitxUrls.baskets.current(), [basket])

beforeEach(() => {
  setMockResponse.get(mitxUrls.userMe.get(), factories.user.user())
  setMockResponse.get(mitxUrls.countries.list(), [])
})

const getSummary = () => screen.getByRole("region", { name: "Order summary" })

describe("CartPage product", () => {
  test("shows the course run as a card linking to the course, with its start and the basket's price", async () => {
    const run = factories.courses.courseRun({
      start_date: "2030-03-04T12:00:00Z",
    })
    const course = factories.courses.course({
      courseruns: [run],
      include_in_learn_catalog: true,
      page: { live: true },
    })
    const { basket } = setupCourseRunBasket({ run, course })
    renderWithProviders(<CartPage />)

    const product = await screen.findByRole("region", { name: course.title })
    const link = await within(product).findByRole("link", {
      name: course.title,
    })
    expect(link).toHaveAttribute(
      "href",
      urls.coursePageView(course.readable_id),
    )
    // Each part of the cart is headed one level below the page's h1.
    within(product).getByRole("heading", { level: 2, name: course.title })
    within(product).getByText("Course")
    within(product).getByText("Mar 4, 2030")
    within(product).getByText("Certificate track")
    within(product).getByText(formatMoney(basket.basket_items[0].product.price))
  })

  test("shows 'Anytime' for a self-paced run already underway", async () => {
    const run = factories.courses.courseRun({
      is_self_paced: true,
      is_archived: false,
      start_date: daysFromNow(-30),
    })
    setupCourseRunBasket({ run })
    renderWithProviders(<CartPage />)

    await screen.findByText("Anytime")
  })

  test("shows a program as a card linking to the program", async () => {
    const program = factories.programs.program({
      live: true,
      page: { live: true, include_in_learn_catalog: true },
    })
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
    expect(
      await within(product).findByRole("link", { name: program.title }),
    ).toHaveAttribute(
      "href",
      urls.programPageView({
        readable_id: program.readable_id,
        display_mode: program.display_mode,
      }),
    )
  })

  test("shows the title and price when the course isn't found", async () => {
    const purchasable = factories.baskets.courseRunPurchasable()
    const basket = factories.baskets.basket({
      basket_items: [
        factories.baskets.basketItem({
          product: factories.baskets.product({
            purchasable_object: purchasable,
          }),
        }),
      ],
    })
    setupBasket(basket)
    setMockResponse.get(
      mitxUrls.courses.coursesList({ id: [purchasable.course.id] }),
      { count: 0, next: null, previous: null, results: [] },
    )
    renderWithProviders(<CartPage />)

    const title = purchasable.course.title
    const product = await screen.findByRole("region", { name: title })
    await within(product).findByRole("heading", { name: title })
    within(product).getByText(formatMoney(basket.basket_items[0].product.price))
  })
})

describe("CartPage order summary", () => {
  test("shows the basket's price, discount and total, and the product at its list price", async () => {
    const { basket, course } = setupCourseRunBasket({
      prices: { total_price: "1000.00", discounted_price: "750.00" },
    })
    renderWithProviders(<CartPage />)

    await screen.findByRole("region", { name: "Order summary" })
    expect(getSummaryAmount("Price")).toBe(formatMoney("1000.00"))
    expect(getSummaryAmount("Applied savings")).toBe(
      `minus \u2212 ${formatMoney("250.00")}`,
    )
    expect(getSummaryAmount("Total")).toBe(formatMoney("750.00"))
    const product = screen.getByRole("region", { name: course.title })
    await within(product).findByText(
      formatMoney(basket.basket_items[0].product.price),
    )
  })

  test("shows each tax, and a total that includes it", async () => {
    const tax = factories.baskets.taxLine({
      rate: "18.0000",
      tax_amount: "135.00",
    })
    setupCourseRunBasket({
      prices: {
        total_price: "1000.00",
        discounted_price: "750.00",
        taxes: [tax],
      },
    })
    renderWithProviders(<CartPage />)

    await screen.findByRole("region", { name: "Order summary" })
    expect(getSummaryAmount(`${tax.tax_rate_name} (18%)`)).toBe(
      formatMoney("135.00"),
    )
    expect(getSummaryAmount("Total")).toBe(formatMoney("885.00"))
  })

  test.each([
    { label: "untaxed", taxes: [] },
    {
      label: "taxed at $0.00",
      taxes: [factories.baskets.taxLine({ tax_amount: "0.00" })],
    },
  ])(
    "shows only price and total for an undiscounted basket $label",
    async ({ taxes }) => {
      setupCourseRunBasket({ prices: { taxes } })
      renderWithProviders(<CartPage />)

      await screen.findByRole("region", { name: "Order summary" })
      const labels = within(getSummary())
        .getAllByRole("term")
        .map((term) => term.textContent)
      expect(labels).toEqual(["Price", "Total"])
    },
  )
})

describe("CartPage applied savings", () => {
  const getTerm = () =>
    within(getSummary()).getByText("Applied savings").closest("dt")!
  const infoButton = () =>
    within(getTerm()).queryByRole("button", { name: "About applied savings" })
  const setupDiscount = (redeemedDiscount: V0Discount) =>
    setupCourseRunBasket({
      prices: {
        total_price: "1000.00",
        discounted_price: "750.00",
        discounts: [
          factories.baskets.basketDiscount({
            redeemed_discount: redeemedDiscount,
          }),
        ],
      },
    })

  test("a program credit shows its rule, with no second line", async () => {
    // A credit only ever discounts a program.
    const program = factories.programs.program()
    setMockResponse.get(mitxUrls.programs.programDetail(program.id), program)
    setupBasket(
      factories.baskets.basket({
        basket_items: [
          factories.baskets.basketItem({
            product: factories.baskets.product({
              price: "1000.00",
              purchasable_object: factories.baskets.programPurchasable({
                id: program.id,
              }),
            }),
          }),
        ],
        discounted_price: "750.00",
        discounts: [
          factories.baskets.basketDiscount({
            // Not automatic, so a code line would show if credits had one.
            redeemed_discount: factories.products.discount({
              discount_type: DiscountTypeEnum.PaidAmountOff,
              automatic: false,
            }),
          }),
        ],
      }),
    )
    renderWithProviders(<CartPage />)

    await screen.findByRole("region", { name: "Order summary" })
    expect(getTerm()).toHaveTextContent(/^Applied savings$/)
    await user.click(infoButton()!)
    await screen.findByText(
      "One previous purchase from this program can be credited toward the full program's price.",
    )
  })

  test("financial aid is named, with its rule", async () => {
    setupDiscount(
      factories.products.discount({
        payment_type: PaymentTypeEnum.FinancialAssistance,
      }),
    )
    renderWithProviders(<CartPage />)

    await screen.findByRole("region", { name: "Order summary" })
    within(getTerm()).getByText("Financial aid")
    await user.click(infoButton()!)
    await screen.findByText("Based on your approved financial aid.")
  })

  test("a code the learner applies is named by its code, with no popover", async () => {
    const { basket } = setupCourseRunBasket()
    const code = factories.products.discount({ automatic: false })
    setMockResponse.post(
      mitxUrls.baskets.addDiscount(code.discount_code),
      factories.baskets.addDiscountResponse({
        ...basket,
        discounted_price: "1.00",
        grand_total: "1.00",
        discounts: [
          factories.baskets.basketDiscount({ redeemed_discount: code }),
        ],
      }),
    )
    renderWithProviders(<CartPage />)
    await user.type(
      await screen.findByRole("textbox", { name: "Discount code" }),
      code.discount_code,
    )

    await user.click(screen.getByRole("button", { name: "Apply" }))

    await screen.findByText("Discount code applied.")
    within(getTerm()).getByText(`Code: ${code.discount_code}`)
    expect(infoButton()).not.toBeInTheDocument()
  })

  test("a basket that loads with an entered code names it", async () => {
    const code = factories.products.discount({ automatic: false })
    setupDiscount(code)
    renderWithProviders(<CartPage />)

    await screen.findByRole("region", { name: "Order summary" })
    within(getTerm()).getByText(`Code: ${code.discount_code}`)
  })

  test("an automatic sale shows no second line and no popover", async () => {
    setupDiscount(factories.products.discount({ automatic: true }))
    renderWithProviders(<CartPage />)

    await screen.findByRole("region", { name: "Order summary" })
    expect(getTerm()).toHaveTextContent(/^Applied savings$/)
    expect(infoButton()).not.toBeInTheDocument()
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
      grand_total: "1.00",
    })
    setMockResponse.post(mitxUrls.baskets.addDiscount("SAVE"), repriced)
    renderWithProviders(<CartPage />)

    await applyCode("SAVE")

    await screen.findByText("Discount code applied.")
    expect(getSummaryAmount("Total")).toBe(formatMoney("1.00"))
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
