import { useQuery } from "@tanstack/react-query"
import { orderQueries } from "api/mitxonline-hooks/orders"
import type {
  Line,
  LineProductPurchasableObject,
  OrderHistory,
} from "@mitodl/mitxonline-api-axios/v0"
import { StateEnum } from "@mitodl/mitxonline-api-axios/v0"

/**
 * An explicit limit is required: without one, `orders/history` bypasses
 * pagination and returns a bare array instead of `{count, results}`. We do not
 * follow `next`, so orders past this many are not found.
 */
const ORDER_HISTORY_LIMIT = 100

type OrderIdResolution = {
  isPending: boolean
  /**
   * True when the history could not be fetched, so whether a receipt exists is
   * unknown. Distinct from `orderId === null`, which means we looked and there is
   * genuinely no order — callers must not treat the two the same, or a failing
   * request looks identical to "you never paid for this".
   */
  isError: boolean
  /** Most recent paid-for order covering the resource. May be zero-value. */
  orderId: number | null
}

type PurchasableType = LineProductPurchasableObject["type"]

/**
 * Every `purchasable_object` variant has an `id`, and those ids come from
 * different tables, so match on `type` too, not id alone. Nothing looks up
 * `"programrun"` lines: a program run's id is the run's, not the program's.
 */
const matchesLine = (
  line: Line,
  resourceId: number,
  type: PurchasableType,
): boolean => {
  const purchased = line.product.purchasable_object
  return purchased?.type === type && purchased.id === resourceId
}

/**
 * Most recent order covering a resource. History comes back newest-first.
 *
 * Refunded orders count: the receipt is where a learner sees that their refund
 * came through, so hiding it once the money is back would remove the page at
 * the moment it is most worth reading.
 */
const RECEIPT_STATES: string[] = [
  StateEnum.Fulfilled,
  StateEnum.Refunded,
  StateEnum.PartiallyRefunded,
]

const useOrderIdForResource = (
  resourceId: number | null,
  type: PurchasableType,
): OrderIdResolution => {
  const history = useQuery({
    ...orderQueries.historyList({ limit: ORDER_HISTORY_LIMIT }),
    enabled: resourceId !== null,
  })

  if (resourceId === null) {
    return { isPending: false, isError: false, orderId: null }
  }
  if (history.isPending) {
    return { isPending: true, isError: false, orderId: null }
  }
  if (history.isError || !history.data) {
    return { isPending: false, isError: true, orderId: null }
  }

  const match = history.data.results.find(
    (order: OrderHistory) =>
      RECEIPT_STATES.includes(order.state) &&
      order.lines.some((line) => matchesLine(line, resourceId, type)),
  )

  return { isPending: false, isError: false, orderId: match?.id ?? null }
}

const useOrderIdForRun = (runId: number | null): OrderIdResolution =>
  useOrderIdForResource(runId, "courserun")

const useOrderIdForProgram = (programId: number | null): OrderIdResolution =>
  useOrderIdForResource(programId, "program")

export { useOrderIdForRun, useOrderIdForProgram }
export type { OrderIdResolution }
