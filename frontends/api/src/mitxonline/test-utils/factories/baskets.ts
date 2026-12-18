import { faker } from "@faker-js/faker/locale/en"
import { mergeOverrides } from "ol-test-utilities"
import type { PartialFactory } from "ol-test-utilities"
import type {
  AddDiscountResponse,
  BasketDiscountDetail,
  BasketItemWithProduct,
  BasketWithProduct,
  CheckoutError,
  CheckoutPayload,
  CourseRunProductPurchasableObject,
  Product,
  ProgramProductPurchasableObject,
  TaxLine,
} from "@mitodl/mitxonline-api-axios/v0"
import {
  DiscountResultEnum,
  ErrorEnum,
  LocationSourceEnum,
} from "@mitodl/mitxonline-api-axios/v0"
import { UniqueEnforcer } from "enforce-unique"
import { discount } from "./products"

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
    taxes: [],
  }
  return mergeOverrides<BasketItemWithProduct>(defaults, overrides)
}

/** One tax charged on a basket or order, e.g. "VAT (18%)". */
const taxLine: PartialFactory<TaxLine> = (overrides = {}) => {
  const defaults: TaxLine = {
    tax_rate_name: "VAT",
    rate: "18.0000",
    tax_amount: faker.commerce.price({ min: 5, max: 100 }),
  }
  return mergeOverrides<TaxLine>(defaults, overrides)
}

/**
 * An untaxed basket holding one undiscounted item, as MITx Online allows one
 * item per basket. Its prices are its item's. `tax_amount` defaults to the sum
 * of `taxes`, and `grand_total` to the discounted price plus `tax_amount`, so
 * overriding any of those keeps the totals consistent.
 */
const basket: PartialFactory<BasketWithProduct> = (overrides = {}) => {
  const items = overrides.basket_items ?? [basketItem()]
  const price = items[0]?.product.price ?? "0.00"
  const discountedPrice = overrides.discounted_price ?? price
  const taxAmount =
    overrides.tax_amount ??
    (overrides.taxes ?? [])
      .reduce((sum, tax) => sum + Number(tax.tax_amount), 0)
      .toFixed(2)
  const defaults: BasketWithProduct = {
    id: items[0]?.basket ?? id(),
    basket_items: items,
    total_price: price,
    discounted_price: discountedPrice,
    discounts: [],
    location_country_code: "US",
    location_source: LocationSourceEnum.Geoip,
    tax_amount: taxAmount,
    grand_total: (Number(discountedPrice) + Number(taxAmount)).toFixed(2),
    taxes: [],
  }
  return mergeOverrides<BasketWithProduct>(defaults, overrides)
}

/** A discount redeemed on a basket, as a basket's `discounts` lists it. */
const basketDiscount: PartialFactory<BasketDiscountDetail> = (
  overrides = {},
) => {
  const defaults: BasketDiscountDetail = {
    redeemed_discount: discount(),
    redeemed_basket: {
      id: id(),
      basket_items: [],
      location_country_code: "US",
      location_source: LocationSourceEnum.Geoip,
    },
  }
  return mergeOverrides<BasketDiscountDetail>(defaults, overrides)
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
  const defaults: CheckoutError = {
    error: ErrorEnum.PaymentError,
    location_changed: false,
  }
  return mergeOverrides<CheckoutError>(defaults, overrides)
}

export {
  addDiscountResponse,
  basket,
  basketDiscount,
  basketItem,
  checkoutError,
  checkoutPayload,
  taxLine,
  courseRunPurchasable,
  product,
  programPurchasable,
}
