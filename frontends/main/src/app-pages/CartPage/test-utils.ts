import { setMockResponse } from "api/test-utils"
import { factories, urls } from "api/mitxonline-test-utils"
import type { BasketWithProduct, User } from "@mitodl/mitxonline-api-axios/v0"
import type {
  CourseRunV2,
  CourseWithCourseRunsSerializerV2,
} from "@mitodl/mitxonline-api-axios/v2"
import { screen, within } from "@/test-utils"

/**
 * A basket for a run of `course`, with the course's response. The API serves
 * the basket until `setBasket` replaces it.
 */
const setupCourseRunBasket = ({
  run = factories.courses.courseRun(),
  course = factories.courses.course({ courseruns: [run] }),
  prices = {},
}: {
  run?: CourseRunV2
  course?: CourseWithCourseRunsSerializerV2
  prices?: Partial<
    Pick<
      BasketWithProduct,
      "total_price" | "discounted_price" | "tax_amount" | "taxes" | "discounts"
    >
  >
} = {}) => {
  let basket = factories.baskets.basket({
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
  setMockResponse.get(urls.baskets.current(), () => [basket])
  setMockResponse.get(urls.courses.coursesList({ id: [course.id] }), {
    count: 1,
    next: null,
    previous: null,
    results: [course],
  })
  const setBasket = (next: BasketWithProduct) => {
    basket = next
  }
  return { basket, course, run, setBasket }
}

/** A complete UK address, so the form shows no state or postal code. */
const UK_ADDRESS = {
  first_name: "Ada",
  last_name: "Lovelace",
  country: "GB",
  street_address_1: "1 Main St",
  city: "London",
}

/**
 * A complete profile at `UK_ADDRESS`. Serve `UK_COUNTRIES` as the country list
 * with it.
 */
const ukProfile = (overrides: Partial<User> = {}) =>
  factories.user.user({ legal_address: UK_ADDRESS, ...overrides })

const UK_COUNTRIES = [{ code: "GB", name: "United Kingdom", states: [] }]

/** The amount in the order summary's row labeled `label`. */
const getSummaryAmount = (label: string) =>
  within(screen.getByRole("region", { name: "Order summary" }))
    .getByText(label)
    .closest("dt")?.nextElementSibling?.textContent

export {
  setupCourseRunBasket,
  getSummaryAmount,
  ukProfile,
  UK_ADDRESS,
  UK_COUNTRIES,
}
