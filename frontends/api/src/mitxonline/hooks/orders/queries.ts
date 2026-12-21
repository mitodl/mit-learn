import { queryOptions } from "@tanstack/react-query"
import { ordersApi } from "../../clients"
import type {
  Order,
  OrderStatus,
  OrdersApiOrdersHistoryListRequest,
  PaginatedOrderHistoryList,
} from "@mitodl/mitxonline-api-axios/v0"

const orderKeys = {
  root: ["mitxonline", "orders"],
  receipt: (orderId: number) => [...orderKeys.root, "receipt", orderId],
  status: (orderId: number) => [...orderKeys.root, "status", orderId],
  history: () => [...orderKeys.root, "history"],
  historyList: (opts: OrdersApiOrdersHistoryListRequest) => [
    ...orderKeys.history(),
    opts,
  ],
}

const orderQueries = {
  receipt: (orderId: number) =>
    queryOptions({
      queryKey: orderKeys.receipt(orderId),
      queryFn: async (): Promise<Order> => {
        return ordersApi
          .ordersReceiptRetrieve({
            id: orderId,
          })
          .then((res) => res.data)
      },
    }),
  /**
   * An order's state, without its lines. A single query, so it is cheap to
   * poll while waiting for the payment processor's webhook to fulfill the
   * order.
   */
  status: (orderId: number) =>
    queryOptions({
      queryKey: orderKeys.status(orderId),
      queryFn: async (): Promise<OrderStatus> => {
        return ordersApi
          .ordersStatusRetrieve({ order_id: String(orderId) })
          .then((res) => res.data)
      },
    }),
  /**
   * Fulfilled and refunded orders, most recent first.
   *
   * Enrollments carry no reference to their order, so getting from a run or
   * program to its receipt means searching these lines — see
   * `useOrderIdForRun` / `useOrderIdForProgram`.
   *
   * `opts` is required rather than defaulted: older deployments drop the
   * pagination envelope when `limit` is absent and return a bare array, which
   * would not match the declared return type.
   */
  historyList: (opts: OrdersApiOrdersHistoryListRequest) =>
    queryOptions({
      queryKey: orderKeys.historyList(opts),
      queryFn: async (): Promise<PaginatedOrderHistoryList> => {
        return ordersApi.ordersHistoryList(opts).then((res) => res.data)
      },
    }),
}

export { orderQueries, orderKeys }
