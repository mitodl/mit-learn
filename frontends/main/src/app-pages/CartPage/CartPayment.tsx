import React, { useEffect, useId, useRef, useState } from "react"
import { useQueryClient } from "@tanstack/react-query"
import { useRouter } from "next-nprogress-bar"
import type { AxiosError } from "axios"
import { Link, LoadingSpinner, styled } from "ol-components"
import { Alert, Button } from "@mitodl/smoot-design"
import { ErrorEnum } from "@mitodl/mitxonline-api-axios/v0"
import type {
  BasketWithProduct,
  CheckoutError,
} from "@mitodl/mitxonline-api-axios/v0"
import { basketQueries, useCheckout } from "api/mitxonline-hooks/baskets"
import { enrollmentKeys } from "api/mitxonline-hooks/enrollment"
import type { EnrollmentTarget } from "api/mitxonline-hooks/enrollment"
import { SILENCE_ERROR_TOAST } from "api/mutation-meta"
import {
  EnrollmentErrorType,
  legacyCartUrl,
  ORDER_ID_PARAM,
  ORDER_STATUS_PARAM,
  OrderAlertStatus,
} from "@/common/mitxonline"
import {
  ENROLLMENT_ERROR_COPY,
  PAYMENT_ERROR_COPY,
  PAYMENT_PROCESSING_COPY,
} from "@/common/mitxonline/enrollmentAlertCopy"
import { useConsumeSearchParamsOnce } from "@/common/useConsumeSearchParamsOnce"
import type { RegisteredSearchParams } from "@/common/searchParams"
import { DASHBOARD_HOME, DASHBOARD_MY_LEARNING } from "@/common/urls"
import ErrorMessageWithSupport from "@/components/ErrorMessageWithSupport/ErrorMessageWithSupport"
import { editableComplianceFields } from "@/page-components/ComplianceForm/complianceFields"
import { checkEnrollmentCompliance } from "@/page-components/ComplianceForm/complianceCheck"
import type { CartAddressState } from "./CartAddress"

type CheckoutNotice =
  | "canceled"
  | "basketChanged"
  | "priceChanged"
  | "taxChanged"
  | "blocked"
  | "enrolled"
  | "upgradeDeadline"
  | "processing"
  | "profileUnfixable"
  | "failed"

type CartCheckout = {
  /**
   * Starts checkout. `addressChecked` says the address has just passed the
   * compliance check, before the page's state reflects it.
   */
  start: (opts?: { addressChecked?: boolean }) => void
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
 */
const useCartCheckout = ({
  basket,
  target,
  address,
}: {
  basket: BasketWithProduct
  /** The check's target; with none, checkout's own check decides. */
  target: EnrollmentTarget | null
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

  const stop = (next: CheckoutNotice | null) => {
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
        return stop(null)
      }
      case ErrorEnum.EnrollComplianceDeclined:
        address.decline()
        return stop(null)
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
        if (body.order_id === undefined) return stop("processing")
        // The dashboard's alert follows the order until it settles.
        router.push(dashboardOrderUrl(OrderAlertStatus.PENDING, body.order_id))
        return
      default:
        return stop("failed")
    }
  }

  const run = async (addressChecked: boolean) => {
    if (!addressChecked && target) {
      const result = await checkEnrollmentCompliance(target)
      if (result.kind === "fields") {
        address.reopen(result.fields)
        return stop(null)
      }
      if (result.kind === "declined") {
        address.decline()
        return stop(null)
      }
      address.setChecked(true)
    }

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
    if (payload.no_checkout) {
      // The dashboard's cached enrollments predate this one.
      queryClient.invalidateQueries({ queryKey: enrollmentKeys.root })
      router.push(
        dashboardOrderUrl(OrderAlertStatus.FULFILLED, payload.order_id),
      )
    } else if (isStripePayload(payload.method)) {
      // Only to Stripe's page: never follow a URL to another scheme.
      if (!isHttpsUrl(payload.url)) return stop("failed")
      window.location.assign(payload.url)
    } else {
      // Another gateway (CyberSource) posts a form Learn doesn't build, so the
      // learner pays from MITx Online's cart.
      window.location.assign(legacyCartUrl(basket.id))
    }
  }

  const start = ({ addressChecked = address.checked } = {}) => {
    if (pending) return
    setPending(true)
    setNotice(null)
    run(addressChecked).catch(() => stop("failed"))
  }

  return { start, pending, notice, noticeRef }
}

const UnderlinedLink = styled(Link)({ textDecoration: "underline" })

const NOTICE_COPY: Record<
  CheckoutNotice,
  {
    severity: "error" | "warning" | "info"
    label?: string
    message: React.ReactNode
  }
> = {
  // A cancel isn't an error, so it carries no "Payment Error" label.
  canceled: {
    severity: "warning",
    message: PAYMENT_ERROR_COPY[OrderAlertStatus.CANCELED]?.message,
  },
  basketChanged: {
    severity: "warning",
    message:
      "Your cart changed since this page loaded. Please review it, then continue to payment.",
  },
  priceChanged: {
    severity: "warning",
    message:
      "Your price changed. Please review your order summary, then continue to payment.",
  },
  taxChanged: {
    severity: "warning",
    message:
      "The tax for your location changed. Please review your order summary, then continue to payment.",
  },
  blocked: {
    severity: "error",
    label: ENROLLMENT_ERROR_COPY[EnrollmentErrorType.ENROLL_BLOCKED].label,
    message: ENROLLMENT_ERROR_COPY[EnrollmentErrorType.ENROLL_BLOCKED].message,
  },
  enrolled: {
    severity: "info",
    message: (
      <ErrorMessageWithSupport>
        {ENROLLMENT_ERROR_COPY[EnrollmentErrorType.ENROLL_DUPLICATED].message}{" "}
        <UnderlinedLink color="red" href={DASHBOARD_MY_LEARNING}>
          Go to My Learning
        </UnderlinedLink>
        .
      </ErrorMessageWithSupport>
    ),
  },
  // MITx Online sends course-non-upgradable once the run's upgrade deadline
  // has passed, whether or not the learner is enrolled. The legacy cart's copy.
  upgradeDeadline: {
    severity: "error",
    message:
      "The upgrade deadline for a course in your cart has passed. You can retake and pay for this course the next time it runs.",
  },
  processing: { severity: "info", message: PAYMENT_PROCESSING_COPY },
  profileUnfixable: {
    severity: "error",
    message: (
      <ErrorMessageWithSupport>
        We couldn't start checkout because your account is missing some details.
      </ErrorMessageWithSupport>
    ),
  },
  failed: {
    severity: "error",
    message: "We couldn't start checkout. Please try again.",
  },
}

/**
 * Checkout's outcome. The Alert announces itself; the wrapper takes focus when
 * Continue caused the outcome.
 */
const CheckoutNoticeAlert: React.FC<{ checkout: CartCheckout }> = ({
  checkout,
}) => {
  const { notice, noticeRef } = checkout
  if (!notice) return null
  return (
    <div ref={noticeRef} tabIndex={-1}>
      <Alert
        severity={NOTICE_COPY[notice].severity}
        label={NOTICE_COPY[notice].label}
      >
        {NOTICE_COPY[notice].message}
      </Alert>
    </div>
  )
}

const PaymentActions = styled.div({
  display: "flex",
  flexDirection: "column",
})

/** Spaced by margin, not gap, so an empty status region takes no room. */
const PaymentNote = styled.p(({ theme }) => ({
  ...theme.typography.body2,
  color: theme.custom.colors.darkGray2,
  margin: "8px 0 0",
  "&:empty": { marginTop: 0 },
}))

/**
 * "Continue to payment". With the address form open on a profile to complete,
 * it submits that form, which saves, checks and then starts checkout. With
 * Edit's form open it closes the form and checks out with the saved address,
 * unless the form has changes to save first. It waits while checkout or the
 * form's save is in flight, or while `disabled` (e.g. a discount code is being
 * applied).
 */
const CartPayment: React.FC<{
  checkout: CartCheckout
  address: CartAddressState
  disabled: boolean
  /** The order costs something; a free one never reaches the payment page. */
  paymentDue: boolean
}> = ({ checkout, address, disabled, paymentDue }) => {
  const noteId = useId()
  const stripeNoteId = useId()
  const submitsForm = address.view === "complete"
  const unsaved = address.view === "edit" && address.formDirty
  const working = checkout.pending || address.formBusy
  return (
    <PaymentActions>
      <Button
        variant="primary"
        size="large"
        {...(submitsForm
          ? { type: "submit", form: address.formId }
          : {
              onClick: () => {
                // Edits typed while checkout runs would be dropped unsaved.
                if (address.view === "edit") {
                  address.showSummary({
                    checked: address.checked,
                    focusEdit: false,
                  })
                }
                checkout.start()
              },
            })}
        disabled={working || disabled || unsaved}
        aria-describedby={
          [unsaved && noteId, paymentDue && stripeNoteId]
            .filter(Boolean)
            .join(" ") || undefined
        }
        endIcon={
          working ? (
            <LoadingSpinner color="inherit" loading={true} size={16} />
          ) : undefined
        }
      >
        Continue to payment
      </Button>
      {/* Mounted empty, so the note is announced when it appears. */}
      <PaymentNote id={noteId} role="status">
        {unsaved ? "Save your address to continue to payment." : null}
      </PaymentNote>
      {paymentDue ? (
        <PaymentNote id={stripeNoteId}>
          You'll enter your payment details on Stripe's secure checkout page.
        </PaymentNote>
      ) : null}
    </PaymentActions>
  )
}

export default CartPayment
export { CheckoutNoticeAlert, useCartCheckout }
