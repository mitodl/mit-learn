"use client"

import { env } from "@/env"
import React from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Alert } from "@mitodl/smoot-design"
import { Link, Skeleton, styled } from "ol-components"
import { RiReceiptLine } from "@remixicon/react"
import { orderKeys, orderQueries } from "api/mitxonline-hooks/orders"
import { enrollmentKeys } from "api/mitxonline-hooks/enrollment"
import { mitxUserQueries } from "api/mitxonline-hooks/user"
import type { Order } from "@mitodl/mitxonline-api-axios/v0"
import { CART_VIEW, DASHBOARD_MY_LEARNING, receiptView } from "@/common/urls"
import { FeatureFlags } from "@/common/feature_flags"
import { useFeatureFlag } from "@/common/useFeatureFlag"
import { analytics } from "@/common/analytics"
import {
  ENROLLMENT_STATUS_PARAM,
  ENROLLMENT_ERROR_TYPE_PARAM,
  ENROLLMENT_TITLE_PARAM,
  ENROLLMENT_ORG_ID_PARAM,
  ORDER_STATUS_PARAM,
  ORDER_ID_PARAM,
  EnrollmentAlertStatus,
  legacyCartUrl,
  OrderAlertStatus,
} from "@/common/mitxonline"
import {
  ENROLLMENT_ERROR_COPY,
  GENERIC_ENROLLMENT_ERROR,
  PAYMENT_ERROR_COPY,
  PAYMENT_PROCESSING_COPY,
} from "@/common/mitxonline/enrollmentAlertCopy"
import type { ErrorAlertCopy } from "@/common/mitxonline/enrollmentAlertCopy"
import {
  useConsumeSearchParamsOnce,
  type ConsumedSearchParamsResult,
} from "@/common/useConsumeSearchParamsOnce"
import type { RegisteredSearchParams } from "@/common/searchParams"

type AlertRequest =
  | { kind: "error"; errorType: string | null }
  | { kind: "free"; title: string }
  | { kind: "b2b"; title: string; orgId: number }
  | { kind: "paid"; orderId: number }
  | { kind: "paymentProcessing"; orderId?: number }
  | { kind: "paymentError"; copy: ErrorAlertCopy }

/**
 * Look up copy by a value read from the URL. Only own keys count, so a param
 * like `error_type=constructor` can't match an Object.prototype member.
 */
const lookupCopy = (
  table: Record<string, ErrorAlertCopy>,
  key: string | null,
): ErrorAlertCopy | undefined =>
  key !== null && Object.hasOwn(table, key) ? table[key] : undefined

const PAYMENT_PROCESSING_STATUSES: string[] = [
  OrderAlertStatus.PENDING,
  OrderAlertStatus.REVIEW,
]

/**
 * How often, and for how long, to poll a processing order's status. The
 * payment processor's webhook fulfills the order, usually within seconds of
 * the learner's return, but a slow enrollment call can hold it up, and
 * delayed payment methods (e.g. bank debits) can leave it pending for days.
 */
const ORDER_POLL_INTERVAL_MS = 2_000
const ORDER_POLL_TIMEOUT_MS = 30_000

/** Whether an order's state is final, so there is nothing left to wait for. */
const isSettled = (state: string | undefined): boolean =>
  state !== undefined && !PAYMENT_PROCESSING_STATUSES.includes(state)

const BoldTitle = styled.strong(({ theme }) => ({
  fontWeight: theme.typography.fontWeightBold,
}))

const UnderlinedLink = styled(Link)({
  textDecoration: "underline",
})

const MyLearningLink: React.FC = () => (
  <UnderlinedLink color="red" href={DASHBOARD_MY_LEARNING}>
    My Learning
  </UnderlinedLink>
)

const FreeSuccessCopy: React.FC<{ title: string }> = ({ title }) => (
  <>
    You've been enrolled in "<BoldTitle>{title}</BoldTitle>". It has been added
    to <MyLearningLink />.
  </>
)

const PaidSuccessCopy: React.FC<{ title: string }> = ({ title }) => (
  <>
    You've enrolled in the certificate track for "<BoldTitle>{title}</BoldTitle>
    ". It has been added to <MyLearningLink />.
  </>
)

const B2bSuccessCopy: React.FC<{ title: string; orgName: string }> = ({
  title,
  orgName,
}) => (
  <>
    As a member of <BoldTitle>{orgName}</BoldTitle>, you have been enrolled in "
    <BoldTitle>{title}</BoldTitle>".
  </>
)

const ReceiptLinkAnchor = styled(UnderlinedLink)({
  whiteSpace: "nowrap",
  svg: {
    verticalAlign: "-3px",
    marginRight: "4px",
  },
})

/**
 * The order's receipt, from the success alerts. The processing alert has none:
 * the receipt page has no pending state and reads "Total Paid".
 */
const ReceiptLink: React.FC<{ orderId?: number }> = ({ orderId }) =>
  orderId === undefined ? null : (
    <>
      <br />
      <ReceiptLinkAnchor color="red" href={receiptView(orderId)}>
        <RiReceiptLine aria-hidden size={16} />
        View receipt
      </ReceiptLinkAnchor>
    </>
  )

const ConfirmingPaymentCopy: React.FC<{ title?: string }> = ({ title }) => (
  <>
    {title ? (
      <>
        We're confirming your payment for "<BoldTitle>{title}</BoldTitle>".
      </>
    ) : (
      "We're confirming your payment."
    )}{" "}
    This usually takes a few seconds.
  </>
)

const PaidGenericSuccessCopy: React.FC = () => (
  <>
    Your certificate track enrollment is confirmed. It has been added to{" "}
    <MyLearningLink />.
  </>
)

const ErrorAlert: React.FC<{
  copy: ErrorAlertCopy
  supportEmail: string
  /** Where the copy's cart link goes. */
  cartHref?: string
}> = ({ copy, supportEmail, cartHref }) => (
  <Alert severity="error" closable label={copy.label}>
    {copy.message}
    {copy.returnToCart && cartHref ? (
      <>
        {" "}
        <UnderlinedLink color="red" href={cartHref}>
          Return to your cart
        </UnderlinedLink>
        .
      </>
    ) : null}
    {copy.contactSupport ? (
      <>
        {" "}
        <UnderlinedLink color="red" href={`mailto:${supportEmail}`}>
          Contact Support
        </UnderlinedLink>{" "}
        for assistance.
      </>
    ) : null}
  </Alert>
)

/**
 * Renders a skeleton that matches the height of a single-line Alert.
 * MUI Skeleton with children infers dimensions from the (hidden) child.
 */
const AlertPlaceholder: React.FC<{ severity: "success" | "error" }> = ({
  severity,
}) => (
  <Skeleton variant="rounded" width="100%">
    <Alert severity={severity}>&nbsp;</Alert>
  </Skeleton>
)

/** The redirect's `order_id`, if it is a number. */
const parseOrderId = (
  searchParams: RegisteredSearchParams,
): number | undefined => {
  const raw = searchParams.get(ORDER_ID_PARAM)
  const orderId = raw ? Number(raw) : Number.NaN
  return Number.isFinite(orderId) ? orderId : undefined
}

const parseAlertRequest = (
  searchParams: RegisteredSearchParams,
): ConsumedSearchParamsResult<AlertRequest> | null => {
  const enrollmentStatus = searchParams.get(ENROLLMENT_STATUS_PARAM)

  if (enrollmentStatus === EnrollmentAlertStatus.ERROR) {
    return {
      value: {
        kind: "error",
        errorType: searchParams.get(ENROLLMENT_ERROR_TYPE_PARAM),
      },
      keysToRemove: [ENROLLMENT_STATUS_PARAM, ENROLLMENT_ERROR_TYPE_PARAM],
    }
  }

  const orderStatus = searchParams.get(ORDER_STATUS_PARAM)

  if (orderStatus === OrderAlertStatus.FULFILLED) {
    const orderId = parseOrderId(searchParams)
    if (orderId !== undefined) {
      return {
        value: { kind: "paid", orderId },
        keysToRemove: [ORDER_STATUS_PARAM, ORDER_ID_PARAM],
      }
    }
    console.warn(
      "Malformed enrollment redirect: order_status=fulfilled but order_id is not a valid number",
      searchParams.get(ORDER_ID_PARAM),
    )
    return {
      value: undefined,
      keysToRemove: [ORDER_STATUS_PARAM, ORDER_ID_PARAM],
    }
  }

  if (orderStatus) {
    const keysToRemove = [ORDER_STATUS_PARAM, ORDER_ID_PARAM] as const
    if (PAYMENT_PROCESSING_STATUSES.includes(orderStatus)) {
      return {
        value: {
          kind: "paymentProcessing",
          orderId: parseOrderId(searchParams),
        },
        keysToRemove,
      }
    }
    const paymentErrorCopy = lookupCopy(PAYMENT_ERROR_COPY, orderStatus)
    if (paymentErrorCopy) {
      return {
        value: { kind: "paymentError", copy: paymentErrorCopy },
        keysToRemove,
      }
    }
    console.warn("Unrecognized order_status in redirect:", orderStatus)
    return { value: undefined, keysToRemove }
  }

  if (enrollmentStatus === EnrollmentAlertStatus.SUCCESS) {
    const title = searchParams.get(ENROLLMENT_TITLE_PARAM)
    if (!title) {
      console.warn(
        "enrollment_status=success without enrollment_title — not showing alert",
      )
      return {
        value: undefined,
        keysToRemove: [
          ENROLLMENT_STATUS_PARAM,
          ENROLLMENT_TITLE_PARAM,
          ENROLLMENT_ORG_ID_PARAM,
        ],
      }
    }

    const rawOrgId = searchParams.get(ENROLLMENT_ORG_ID_PARAM)
    if (!rawOrgId) {
      return {
        value: { kind: "free", title },
        keysToRemove: [ENROLLMENT_STATUS_PARAM, ENROLLMENT_TITLE_PARAM],
      }
    }

    const orgId = Number(rawOrgId)
    if (!Number.isFinite(orgId)) {
      console.warn("Malformed enrollment_org_id param:", rawOrgId)
      return {
        value: { kind: "error", errorType: null },
        keysToRemove: [
          ENROLLMENT_STATUS_PARAM,
          ENROLLMENT_TITLE_PARAM,
          ENROLLMENT_ORG_ID_PARAM,
        ],
      }
    }
    return {
      value: { kind: "b2b", title, orgId },
      keysToRemove: [
        ENROLLMENT_STATUS_PARAM,
        ENROLLMENT_TITLE_PARAM,
        ENROLLMENT_ORG_ID_PARAM,
      ],
    }
  }

  return null
}

/**
 * Poll a processing order's state until it settles or ORDER_POLL_TIMEOUT_MS
 * passes. After that, the state is still re-checked when the learner returns
 * to the tab.
 */
const usePolledOrderState = (orderId: number) => {
  const [timedOut, setTimedOut] = React.useState(false)
  React.useEffect(() => {
    const timer = setTimeout(() => setTimedOut(true), ORDER_POLL_TIMEOUT_MS)
    return () => clearTimeout(timer)
  }, [orderId])

  const status = useQuery({
    ...orderQueries.status(orderId),
    // The browser client's default staleTime is long enough to skip the
    // refetch when the learner returns to the tab.
    staleTime: 0,
    refetchInterval: (query) =>
      timedOut || isSettled(query.state.data?.state)
        ? false
        : ORDER_POLL_INTERVAL_MS,
  })
  const state = status.data?.state

  return { state, polling: !timedOut && !isSettled(state) }
}

/**
 * Track checkout-completed once, when the order is `confirmed` and its
 * receipt has loaded or failed.
 */
const useTrackCheckoutCompleted = (
  orderId: number,
  receipt: { isPending: boolean; data?: Order },
  confirmed: boolean,
) => {
  const tracked = React.useRef(false)
  React.useEffect(() => {
    if (!confirmed || receipt.isPending || tracked.current) return
    tracked.current = true

    const parsedValue = receipt.data
      ? Number(receipt.data.total_price_paid)
      : NaN
    const line = receipt.data?.lines[0]
    analytics.checkoutCompleted({
      orderId,
      courseName: line?.content_title,
      value: Number.isNaN(parsedValue) ? null : parsedValue,
      readableId: line?.readable_id,
      contentType: line?.content_type,
    })
  }, [confirmed, orderId, receipt.isPending, receipt.data])
}

/** A paid order's success, with its course when the receipt has one. */
const PaidSuccessAlert: React.FC<{ title?: string; orderId: number }> = ({
  title,
  orderId,
}) => (
  <Alert severity="success" label="Success!">
    {title ? <PaidSuccessCopy title={title} /> : <PaidGenericSuccessCopy />}
    <ReceiptLink orderId={orderId} />
  </Alert>
)

const PaidAlert: React.FC<{ orderId: number }> = ({ orderId }) => {
  const receipt = useQuery(orderQueries.receipt(orderId))
  useTrackCheckoutCompleted(orderId, receipt, true)

  if (receipt.isPending) {
    return <AlertPlaceholder severity="success" />
  }
  return (
    <PaidSuccessAlert
      title={receipt.data?.lines[0]?.content_title}
      orderId={orderId}
    />
  )
}

/**
 * An order the redirect's `order_id` names that hadn't settled when the
 * learner came back.
 */
const PaymentProcessingAlert: React.FC<{
  orderId: number
  supportEmail: string
  cartHref: string
}> = ({ orderId, supportEmail, cartHref }) => {
  const queryClient = useQueryClient()
  const receipt = useQuery(orderQueries.receipt(orderId))
  const order = usePolledOrderState(orderId)
  // The receipt's state counts until the first status response arrives.
  const state = order.state ?? receipt.data?.state
  const fulfilled = state === OrderAlertStatus.FULFILLED
  useTrackCheckoutCompleted(orderId, receipt, fulfilled)

  React.useEffect(() => {
    if (!fulfilled) return
    // The dashboard may have loaded its enrollments, and the order history its
    // cards' receipt links come from, while the order was pending.
    queryClient.invalidateQueries({ queryKey: enrollmentKeys.root })
    queryClient.invalidateQueries({ queryKey: orderKeys.history() })
  }, [fulfilled, queryClient])

  // The receipt page this alert links to reads the same cached receipt without
  // refetching, so a pending one would show no payment details or refund
  // action. This runs again when the receipt's state changes, since a receipt
  // still loading when the order was fulfilled may have been read while it was
  // pending. The refetch keeps the cached receipt meanwhile, so the alert
  // doesn't fall back to its placeholder. With no receipt to keep (its request
  // failed), refetching would show the placeholder, and the receipt page
  // refetches a failed receipt itself.
  const receiptState = receipt.data?.state
  React.useEffect(() => {
    if (!fulfilled || receiptState === undefined) return
    if (receiptState === OrderAlertStatus.FULFILLED) return
    queryClient.invalidateQueries({
      queryKey: orderQueries.receipt(orderId).queryKey,
    })
  }, [fulfilled, receiptState, orderId, queryClient])

  if (receipt.isPending) {
    return <AlertPlaceholder severity="success" />
  }

  const title = receipt.data?.lines[0]?.content_title
  if (fulfilled) {
    return <PaidSuccessAlert title={title} orderId={orderId} />
  }

  const paymentErrorCopy =
    state === undefined ? undefined : lookupCopy(PAYMENT_ERROR_COPY, state)
  if (paymentErrorCopy) {
    return (
      <ErrorAlert
        copy={paymentErrorCopy}
        supportEmail={supportEmail}
        cartHref={cartHref}
      />
    )
  }

  return (
    <Alert severity="success" label="Thank you!">
      {order.polling ? (
        <ConfirmingPaymentCopy title={title} />
      ) : (
        PAYMENT_PROCESSING_COPY
      )}
    </Alert>
  )
}

const B2bSuccessAlert: React.FC<{
  title: string
  orgId: number
  supportEmail: string
}> = ({ title, orgId, supportEmail }) => {
  const mitxOnlineUser = useQuery(mitxUserQueries.me())
  if (mitxOnlineUser.isPending) {
    return <AlertPlaceholder severity="success" />
  }

  const orgName = mitxOnlineUser.data?.b2b_organizations.find(
    (org) => org.id === orgId,
  )?.name
  if (!orgName) {
    return (
      <ErrorAlert copy={GENERIC_ENROLLMENT_ERROR} supportEmail={supportEmail} />
    )
  }

  return (
    <Alert severity="success" label="Success!">
      <B2bSuccessCopy title={title} orgName={orgName} />
    </Alert>
  )
}

const EnrollmentRedirectAlert: React.FC = () => {
  const request = useConsumeSearchParamsOnce(parseAlertRequest)
  const supportEmail = env("NEXT_PUBLIC_MITOL_SUPPORT_EMAIL") || ""
  // A Stripe return from MITx Online's own cart lands here too, so the alerts
  // aren't behind the flag; the cart link follows it.
  const cartHref = useFeatureFlag(FeatureFlags.LearnCart)
    ? CART_VIEW
    : legacyCartUrl()

  switch (request?.kind) {
    case "error": {
      const copy =
        lookupCopy(ENROLLMENT_ERROR_COPY, request.errorType) ??
        GENERIC_ENROLLMENT_ERROR
      return <ErrorAlert copy={copy} supportEmail={supportEmail} />
    }
    case "paymentError":
      return (
        <ErrorAlert
          copy={request.copy}
          supportEmail={supportEmail}
          cartHref={cartHref}
        />
      )
    case "paymentProcessing":
      return request.orderId === undefined ? (
        <Alert severity="success" label="Thank you!">
          {PAYMENT_PROCESSING_COPY}
        </Alert>
      ) : (
        <PaymentProcessingAlert
          orderId={request.orderId}
          supportEmail={supportEmail}
          cartHref={cartHref}
        />
      )
    case "free":
      return (
        <Alert severity="success" label="Success!">
          <FreeSuccessCopy title={request.title} />
        </Alert>
      )
    case "b2b":
      return (
        <B2bSuccessAlert
          title={request.title}
          orgId={request.orgId}
          supportEmail={supportEmail}
        />
      )
    case "paid":
      return <PaidAlert orderId={request.orderId} />
    default:
      return null
  }
}

export default EnrollmentRedirectAlert
