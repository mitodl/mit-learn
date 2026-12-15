import { faker } from "@faker-js/faker/locale/en"
import { mergeOverrides } from "ol-test-utilities"
import type { PartialFactory } from "ol-test-utilities"
import type {
  AddDiscountResponse,
  BasketItemWithProduct,
  BasketWithProduct,
  CheckoutError,
  CheckoutPayload,
  CourseRunProductPurchasableObject,
  Product,
  ProgramProductPurchasableObject,
} from "@mitodl/mitxonline-api-axios/v0"
import { DiscountResultEnum, ErrorEnum } from "@mitodl/mitxonline-api-axios/v0"
import { UniqueEnforcer } from "enforce-unique"

const uniqueId = new UniqueEnforcer()
const id = () => uniqueId.enforce(() => faker.number.int())

const courseRunPurchasable: PartialFactory<
  CourseRunProductPurchasableObject
> = (overrides = {}) => {
  const courseNumber = `${faker.number.int({ min: 1, max: 24 })}.${faker.number.int({ min: 100, max: 999 })}x`
  const runTag = `${faker.number.int({ min: 1, max: 4 })}T${faker.number.int({ min: 2020, max: 2030 })}`
  const defaults: CourseRunProductPurchasableObject = {
    type: "courserun",
    id: id(),
    title: faker.company.catchPhrase(),
    run_tag: runTag,
    start_date: faker.date.future().toISOString(),
    end_date: faker.date.future({ years: 2 }).toISOString(),
    course: {
      id: id(),
      title: faker.company.catchPhrase(),
      page: null,
    },
    readable_id: `course-v1:MITxT+${courseNumber}+${runTag}`,
    course_number: courseNumber,
  }
  return mergeOverrides<CourseRunProductPurchasableObject>(defaults, overrides)
}

const programPurchasable: PartialFactory<ProgramProductPurchasableObject> = (
  overrides = {},
) => {
  const defaults: ProgramProductPurchasableObject = {
    type: "program",
    id: id(),
    title: faker.company.catchPhrase(),
    readable_id: `program-v1:MITxT+${faker.string.alphanumeric(6)}`,
    page: null,
  }
  return mergeOverrides<ProgramProductPurchasableObject>(defaults, overrides)
}

const product: PartialFactory<Product> = (overrides = {}) => {
  const defaults: Product = {
    id: id(),
    price: faker.commerce.price({ min: 100, max: 1000 }),
    description: faker.commerce.productDescription(),
    is_active: true,
    purchasable_object: courseRunPurchasable(),
  }
  return mergeOverrides<Product>(defaults, overrides)
}

const basketItem: PartialFactory<BasketItemWithProduct> = (overrides = {}) => {
  const defaults: BasketItemWithProduct = {
    id: id(),
    basket: id(),
    product: product(),
  }
  return mergeOverrides<BasketItemWithProduct>(defaults, overrides)
}

/**
 * A basket holding one undiscounted item, as MITx Online allows one item per
 * basket. Its prices are its item's.
 */
const basket: PartialFactory<BasketWithProduct> = (overrides = {}) => {
  const items = overrides.basket_items ?? [basketItem()]
  const price = items[0]?.product.price ?? "0.00"
  const defaults: BasketWithProduct = {
    id: items[0]?.basket ?? id(),
    basket_items: items,
    total_price: price,
    discounted_price: price,
    discounts: [],
  }
  return mergeOverrides<BasketWithProduct>(defaults, overrides)
}

const addDiscountResponse: PartialFactory<AddDiscountResponse> = (
  overrides = {},
) => {
  const defaults: AddDiscountResponse = {
    ...basket(),
    discount_result: DiscountResultEnum.Applied,
  }
  return mergeOverrides<AddDiscountResponse>(defaults, overrides)
}

/** A Stripe checkout: a GET to Stripe's hosted page. */
const checkoutPayload: PartialFactory<CheckoutPayload> = (overrides = {}) => {
  const defaults: CheckoutPayload = {
    no_checkout: false,
    url: `https://checkout.stripe.com/c/pay/cs_test_${faker.string.alphanumeric(24)}`,
    method: "GET",
    payload: {},
    order_id: id(),
  }
  return mergeOverrides<CheckoutPayload>(defaults, overrides)
}

const checkoutError: PartialFactory<CheckoutError> = (overrides = {}) => {
  const defaults: CheckoutError = { error: ErrorEnum.PaymentError }
  return mergeOverrides<CheckoutError>(defaults, overrides)
}

export {
  addDiscountResponse,
  basket,
  basketItem,
  checkoutError,
  checkoutPayload,
  courseRunPurchasable,
  product,
  programPurchasable,
}
