import React from "react"
import { Link, styled } from "ol-components"
import { Alert } from "@mitodl/smoot-design"
import { EnrollmentErrorType, OrderAlertStatus } from "@/common/mitxonline"
import {
  ENROLLMENT_ERROR_COPY,
  PAYMENT_ERROR_COPY,
  PAYMENT_PROCESSING_COPY,
} from "@/common/mitxonline/enrollmentAlertCopy"
import { DASHBOARD_MY_LEARNING } from "@/common/urls"
import ErrorMessageWithSupport from "@/components/ErrorMessageWithSupport/ErrorMessageWithSupport"
import type { CartCheckout, CheckoutNotice } from "./useCartCheckout"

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

export default CheckoutNoticeAlert
