import { faker } from "@faker-js/faker/locale/en"
import type {
  Line,
  LineCourseRun,
  LineProduct,
  LineProgram,
  Nested,
  Order,
  OrderHistory,
  OrderRefundsInner,
  OrderStatus,
  OrderStreetAddress,
  OrderTransactions,
  PaginatedOrderHistoryList,
  ProgramRunProductPurchasableObject,
  RedeemedDiscount,
  RefundRequest,
  TransactionLine,
} from "@mitodl/mitxonline-api-axios/v0"
import {
  LocationSourceEnum,
  RefundStatusEnum,
} from "@mitodl/mitxonline-api-axios/v0"

const transactionLine = (
  overrides: Partial<TransactionLine> = {},
): TransactionLine => ({
  quantity: 1,
  CEUs: "0.0",
  content_title: faker.company.catchPhrase(),
  content_type: "",
  readable_id: `course-v1:MITxT+${faker.string.alphanumeric(6)}`,
  start_date: faker.date.past().toISOString(),
  end_date: faker.date.future().toISOString(),
  total_paid: faker.commerce.price({ min: 50, max: 500 }),
  discount: "0.00",
  tax_paid: "0.00",
  price: faker.commerce.price({ min: 50, max: 500 }),
  // MITx Online course runs almost always carry an audit track.
  has_free_audit: true,
  ...overrides,
})

const orderTransactions = (
  overrides: Partial<OrderTransactions> = {},
): OrderTransactions => ({
  card_number: `xxxxxxxxxxxx${faker.string.numeric(4)}`,
  card_type: "Visa",
  name: faker.person.fullName(),
  bill_to_email: faker.internet.email(),
  payment_method: "card",
  ...overrides,
})

const orderStreetAddress = (
  overrides: Partial<OrderStreetAddress> = {},
): OrderStreetAddress => ({
  line: [faker.location.streetAddress()],
  postal_code: faker.location.zipCode(),
  state: faker.location.state({ abbreviated: true }),
  city: faker.location.city(),
  country: "US",
  ...overrides,
})

const redeemedDiscount = (
  overrides: Partial<Nested> = {},
): RedeemedDiscount => ({
  redeemed_discount: {
    id: faker.number.int(),
    created_on: faker.date.past().toISOString(),
    updated_on: faker.date.past().toISOString(),
    amount: faker.commerce.price({ min: 5, max: 50 }),
    discount_type: "dollars-off",
    redemption_type: "one-time",
    discount_code: faker.string.alphanumeric(12),
    ...overrides,
  },
})

const orderRefund = (
  overrides: Partial<OrderRefundsInner> = {},
): OrderRefundsInner => ({
  amount: Number(faker.commerce.price({ min: 5, max: 500 })),
  date: faker.date.past().toISOString(),
  ...overrides,
})

/** An untaxed order. Its subtotal is what was paid less any tax. */
const order = (overrides: Partial<Order> = {}): Order => {
  const totalPricePaid =
    overrides.total_price_paid ?? faker.commerce.price({ min: 50, max: 500 })
  const taxAmount = overrides.tax_amount ?? "0.00"
  return {
    id: faker.number.int(),
    state: "fulfilled",
    purchaser: {
      country: "US",
      email: faker.internet.email(),
    },
    total_price_paid: totalPricePaid,
    subtotal: (Number(totalPricePaid) - Number(taxAmount)).toFixed(2),
    tax_amount: taxAmount,
    taxes: [],
    location_country_code: "US",
    location_source: LocationSourceEnum.Geoip,
    lines: [transactionLine()],
    discounts: [],
    refunds: [],
    // Default to the state a freshly purchased order is in, so tests opt into
    // the other refund states rather than out of an arbitrary one.
    refund_eligible: true,
    refund_status: RefundStatusEnum.Eligible,
    refund_deadline: faker.date.future().toISOString(),
    refund_requested_on: null,
    refund_reviewed_on: null,
    reference_number: faker.string.alphanumeric(10),
    created_on: faker.date.past().toISOString(),
    transactions: orderTransactions(),
    street_address: orderStreetAddress(),
    ...overrides,
  }
}

const orderStatus = (overrides: Partial<OrderStatus> = {}): OrderStatus => ({
  id: faker.number.int(),
  reference_number: faker.string.alphanumeric(10),
  total_price_paid: faker.commerce.price({ min: 50, max: 500 }),
  state: "fulfilled",
  ...overrides,
})

const refundRequest = (
  overrides: Partial<RefundRequest> = {},
): RefundRequest => ({
  order: faker.number.int(),
  refund_reason: "course_not_as_expected",
  refund_reason_text: "",
  consent_given: true,
  ...overrides,
})

const lineCourseRun = (
  overrides: Partial<LineCourseRun> = {},
): LineCourseRun => {
  const courseNumber = `${faker.number.int({ min: 1, max: 24 })}.${faker.number.int({ min: 100, max: 999 })}x`
  const runTag = `${faker.number.int({ min: 1, max: 4 })}T${faker.number.int({ min: 2020, max: 2030 })}`
  return {
    type: "courserun",
    id: faker.number.int(),
    title: faker.company.catchPhrase(),
    run_tag: runTag,
    start_date: faker.date.past().toISOString(),
    end_date: faker.date.future().toISOString(),
    course: {
      id: faker.number.int(),
      title: faker.company.catchPhrase(),
      readable_id: `course-v1:MITxT+${courseNumber}`,
    },
    readable_id: `course-v1:MITxT+${courseNumber}+${runTag}`,
    course_number: courseNumber,
    ...overrides,
  }
}

const lineProgram = (overrides: Partial<LineProgram> = {}): LineProgram => ({
  type: "program",
  id: faker.number.int(),
  title: faker.company.catchPhrase(),
  readable_id: `program-v1:MITxT+${faker.string.alphanumeric(6)}`,
  ...overrides,
})

const lineProgramRun = (
  overrides: Partial<ProgramRunProductPurchasableObject> = {},
): ProgramRunProductPurchasableObject => ({
  type: "programrun",
  id: faker.number.int(),
  run_tag: `R${faker.number.int({ min: 1, max: 9 })}`,
  start_date: faker.date.past().toISOString(),
  end_date: faker.date.future().toISOString(),
  ...overrides,
})

const lineProduct = (overrides: Partial<LineProduct> = {}): LineProduct => ({
  id: faker.number.int(),
  price: faker.commerce.price({ min: 50, max: 500 }),
  description: faker.commerce.productDescription(),
  is_active: true,
  purchasable_object: lineCourseRun(),
  ...overrides,
})

const line = (overrides: Partial<Line> = {}): Line => {
  const unitPrice = faker.commerce.price({ min: 50, max: 500 })
  return {
    id: faker.number.int(),
    quantity: 1,
    item_description: faker.commerce.productName(),
    unit_price: unitPrice,
    total_price: unitPrice,
    product: lineProduct(),
    taxes: [],
    ...overrides,
  }
}

const orderHistory = (overrides: Partial<OrderHistory> = {}): OrderHistory => ({
  id: faker.number.int(),
  state: "fulfilled",
  reference_number: faker.string.alphanumeric(10),
  purchaser: {
    id: faker.number.int(),
    name: faker.person.fullName(),
    created_on: faker.date.past().toISOString(),
    updated_on: faker.date.past().toISOString(),
  },
  total_price_paid: faker.commerce.price({ min: 50, max: 500 }),
  lines: [line()],
  created_on: faker.date.past().toISOString(),
  titles: [],
  updated_on: faker.date.past().toISOString(),
  refund_eligible: true,
  ...overrides,
})

const orderHistoryList = (
  results: OrderHistory[],
  opts: { count?: number; next?: string | null; previous?: string | null } = {},
): PaginatedOrderHistoryList => ({
  count: opts.count ?? results.length,
  next: opts.next ?? null,
  previous: opts.previous ?? null,
  results,
})

export {
  order,
  orderStatus,
  orderHistory,
  orderHistoryList,
  orderRefund,
  orderStreetAddress,
  orderTransactions,
  line,
  lineCourseRun,
  lineProduct,
  lineProgram,
  lineProgramRun,
  redeemedDiscount,
  refundRequest,
  transactionLine,
}
