import type React from "react"
import { useEffect, useRef, useState } from "react"
import { useQueryClient } from "@tanstack/react-query"
import { useRouter } from "next-nprogress-bar"
import type { AxiosError } from "axios"
import { ErrorEnum } from "@mitodl/mitxonline-api-axios/v0"
import type {
  BasketWithProduct,
  CheckoutError,
} from "@mitodl/mitxonline-api-axios/v0"
import { basketQueries, useCheckout } from "api/mitxonline-hooks/baskets"
import { enrollmentKeys } from "api/mitxonline-hooks/enrollment"
import { SILENCE_ERROR_TOAST } from "api/mutation-meta"
import {
  legacyCartUrl,
  ORDER_ID_PARAM,
  ORDER_STATUS_PARAM,
  OrderAlertStatus,
} from "@/common/mitxonline"
import { useConsumeSearchParamsOnce } from "@/common/useConsumeSearchParamsOnce"
import type { RegisteredSearchParams } from "@/common/searchParams"
import { DASHBOARD_HOME } from "@/common/urls"
import { editableComplianceFields } from "@/page-components/ComplianceForm/complianceFields"
import type { CartAddressState } from "./CartAddress"

type CheckoutNotice =
  | "canceled"
  | "basketChanged"
  | "priceChanged"
  | "taxChanged"
  | "blocked"
  | "enrolled"
  | "upgradeDeadline"
  | "profileUnfixable"
  | "failed"

type CartCheckout = {
  start: () => void
  pending: boolean
  notice: CheckoutNotice | null
  /** Set on the notice, which takes focus when a checkout attempt sets it. */
  noticeRef: React.RefObject<HTMLDivElement | null>
}

/** MITx Online's Stripe gateway answers with a GET to Stripe's hosted page. */
const isStripePayload = (method: string) => method.toUpperCase() === "GET"

const isHttpsUrl = (url: string) => {
  try {
    return new URL(url).protocol === "https:"
  } catch {
    return false
  }
}

/**
 * Whether the basket offers the same item at the same total, so the learner
 * pays what they were shown. Deep equality looks tighter but reports every
 * Continue after a discount code as a change: the cached basket is then the
 * add-discount response, with an extra `discount_result`.
 */
const sameBasket = (
  a: BasketWithProduct | null | undefined,
  b: BasketWithProduct | null | undefined,
) =>
  a?.basket_items[0]?.product.id === b?.basket_items[0]?.product.id &&
  a?.grand_total === b?.grand_total

/**
 * Why a basket that isn't the same changed. The same item at the same price
 * before tax means only the tax differs, e.g. after an address save.
 */
const basketChange = (
  shown: BasketWithProduct,
  latest: BasketWithProduct | null,
): "taxChanged" | "basketChanged" =>
  shown.basket_items[0]?.product.id === latest?.basket_items[0]?.product.id &&
  shown.discounted_price === latest?.discounted_price
    ? "taxChanged"
    : "basketChanged"

/** The dashboard, showing its alert for an order in `status`. */
const dashboardOrderUrl = (
  status: (typeof OrderAlertStatus)["FULFILLED" | "PENDING"],
  orderId: number,
) =>
  `${DASHBOARD_HOME}?${new URLSearchParams({
    [ORDER_STATUS_PARAM]: status,
    [ORDER_ID_PARAM]: String(orderId),
  })}`

/** Stripe's back arrow returns here with `order_status=canceled`. */
const parseCanceled = (searchParams: RegisteredSearchParams) =>
  searchParams.get(ORDER_STATUS_PARAM) === OrderAlertStatus.CANCELED
    ? { value: true, keysToRemove: [ORDER_STATUS_PARAM, ORDER_ID_PARAM] }
    : null

/**
 * Checkout for the cart. Viewing the cart starts nothing: MITx Online creates
 * a pending order, and for Stripe a payment session, only when `start` runs.
 * Checkout runs the export compliance check itself, refusing an incomplete or
 * declined profile (see `handleRefusal`).
 */
const useCartCheckout = ({
  basket,
  address,
}: {
  basket: BasketWithProduct
  address: CartAddressState
}): CartCheckout => {
  const queryClient = useQueryClient()
  const router = useRouter()
  const checkout = useCheckout({ meta: SILENCE_ERROR_TOAST })
  const [pending, setPending] = useState(false)
  const [notice, setNotice] = useState<CheckoutNotice | null>(null)
  const [focusNotice, setFocusNotice] = useState(0)
  const noticeRef = useRef<HTMLDivElement>(null)
  // A checkout still running when the learner leaves the cart (e.g. through
  // the header) must not create an order or pull them to Stripe.
  const active = useRef(true)
  useEffect(() => {
    active.current = true
    return () => {
      active.current = false
    }
  }, [])

  const canceled = useConsumeSearchParamsOnce(parseCanceled)
  useEffect(() => {
    if (canceled) setNotice("canceled")
  }, [canceled])

  useEffect(() => {
    if (focusNotice) noticeRef.current?.focus()
  }, [focusNotice])

  // Returning from Stripe with the back button can restore this page from the
  // back/forward cache as it was when it left: mid-checkout.
  useEffect(() => {
    const onPageShow = (event: PageTransitionEvent) => {
      if (event.persisted) setPending(false)
    }
    window.addEventListener("pageshow", onPageShow)
    return () => window.removeEventListener("pageshow", onPageShow)
  }, [])

  /**
   * Ends the attempt. Unless checkout sent the learner back to the address, an
   * open `complete` form, saved before checkout started, closes to the summary.
   */
  const stop = (
    next: CheckoutNotice | null,
    { toAddress = false }: { toAddress?: boolean } = {},
  ) => {
    if (!toAddress) address.settle()
    setPending(false)
    setNotice(next)
    if (next) setFocusNotice((n) => n + 1)
  }

  const handleRefusal = (error: unknown) => {
    const body = (error as AxiosError<CheckoutError>).response?.data
    switch (body?.error) {
      case ErrorEnum.ProfileIncomplete: {
        const fields = editableComplianceFields(body.missing_fields ?? [])
        // Fields the form doesn't collect (e.g. email) can't be fixed here,
        // and checkout refuses the same way on every retry.
        if (fields.length === 0) return stop("profileUnfixable")
        address.reopen(fields)
        return stop(null, { toAddress: true })
      }
      case ErrorEnum.EnrollComplianceDeclined:
        address.decline()
        return stop(null, { toAddress: true })
      case ErrorEnum.EnrollBlocked:
        return stop("blocked")
      case ErrorEnum.DiscountInvalid:
        queryClient.invalidateQueries({
          queryKey: basketQueries.current().queryKey,
        })
        return stop("priceChanged")
      case ErrorEnum.LocationChanged:
        // Checkout found a different tax than the basket last showed; the
        // refetch shows the new one.
        queryClient.invalidateQueries({
          queryKey: basketQueries.current().queryKey,
        })
        return stop("taxChanged")
      case ErrorEnum.BasketEmpty:
        // Emptied elsewhere since Continue's refetch: show the empty cart.
        queryClient.invalidateQueries({
          queryKey: basketQueries.current().queryKey,
        })
        return stop(null)
      case ErrorEnum.EnrollDuplicated:
        return stop("enrolled")
      case ErrorEnum.CourseNonUpgradable:
        return stop("upgradeDeadline")
      case ErrorEnum.PaymentPendingProcessing:
        if (body.order_id === undefined) return stop("failed")
        // The dashboard's alert follows the order until it settles.
        router.push(dashboardOrderUrl(OrderAlertStatus.PENDING, body.order_id))
        return
      default:
        return stop("failed")
    }
  }

  const run = async () => {
    // What's paid for is what's shown: if the basket changed since it was
    // loaded (e.g. an address save's new tax, or another tab), show the new
    // one instead of paying.
    const latest = await queryClient.fetchQuery(basketQueries.current())
    if (!sameBasket(basket, latest)) return stop(basketChange(basket, latest))

    if (!active.current) return
    let payload
    try {
      payload = await checkout.mutateAsync()
    } catch (error) {
      if (!active.current) return
      return handleRefusal(error)
    }
    if (!active.current) return
    // Checkout accepted the address, and the back/forward cache can bring this
    // page back from the payment page as it is now.
    address.settle()
    if (payload.no_checkout) {
      // The dashboard's cached enrollments predate this one.
      queryClient.invalidateQueries({ queryKey: enrollmentKeys.root })
      router.push(
        dashboardOrderUrl(OrderAlertStatus.FULFILLED, payload.order_id),
      )
    } else if (isStripePayload(payload.method)) {
      // Only follow an https URL, never e.g. `javascript:`.
      if (!isHttpsUrl(payload.url)) return stop("failed")
      window.location.assign(payload.url)
    } else {
      // Another gateway (CyberSource) posts a form Learn doesn't build, so the
      // learner pays from MITx Online's cart.
      window.location.assign(legacyCartUrl(basket.id))
    }
  }

  const start = () => {
    if (pending) return
    setPending(true)
    setNotice(null)
    run().catch(() => stop("failed"))
  }

  return { start, pending, notice, noticeRef }
}

export default useCartCheckout
export type { CartCheckout, CheckoutNotice }
