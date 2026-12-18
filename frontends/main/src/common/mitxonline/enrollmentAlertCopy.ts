/**
 * Copy for enrollment and payment errors, shared by the dashboard's redirect
 * alert and the cart.
 */
import { EnrollmentErrorType, OrderAlertStatus } from "./enrollmentAlert"
import type { EnrollmentErrorTypeValue } from "./enrollmentAlert"

type ErrorAlertCopy = {
  label: string
  message: string
  /** Whether to follow the message with a "Contact Support" link. */
  contactSupport: boolean
  /**
   * Whether to link back to the cart. A failed payment leaves the basket in
   * place: MITx Online deletes it only once an order is fulfilled.
   */
  returnToCart?: boolean
}

const GENERIC_ENROLLMENT_ERROR: ErrorAlertCopy = {
  label: "Enrollment Error - ",
  message: "Something went wrong processing your enrollment.",
  contactSupport: true,
}

/**
 * Copy for each known `error_type`. Unknown types get GENERIC_ENROLLMENT_ERROR.
 * The MITx Online types mirror the text MITx Online shows for the same
 * message on its own pages.
 */
const ENROLLMENT_ERROR_COPY: Record<EnrollmentErrorTypeValue, ErrorAlertCopy> =
  {
    [EnrollmentErrorType.INVALID_ENROLLMENT_CODE]: {
      label: "Enrollment Error - ",
      message: "The Enrollment Code is incorrect or no longer available.",
      contactSupport: true,
    },
    [EnrollmentErrorType.ENROLL_FAILED]: GENERIC_ENROLLMENT_ERROR,
    [EnrollmentErrorType.ENROLL_BLOCKED]: {
      label: "Enrollment Error - ",
      message:
        "We're sorry, your country is currently blocked from enrolling in this course.",
      contactSupport: false,
    },
    [EnrollmentErrorType.ENROLL_DUPLICATED]: {
      label: "Enrollment Error - ",
      message: "You are already enrolled in this course.",
      contactSupport: true,
    },
    [EnrollmentErrorType.PAYMENT_ERROR_UNKNOWN]: {
      label: "Payment Error - ",
      message: "Something went wrong completing your order.",
      contactSupport: true,
    },
  }

type OrderAlertStatusValue =
  (typeof OrderAlertStatus)[keyof typeof OrderAlertStatus]

/**
 * Copy for an `order_status` that says the payment did not go through.
 */
const PAYMENT_ERROR_COPY: Partial<
  Record<OrderAlertStatusValue, ErrorAlertCopy>
> = {
  [OrderAlertStatus.DECLINED]: {
    label: "Payment Error - ",
    message: "Your payment was declined. Please try again.",
    contactSupport: false,
    returnToCart: true,
  },
  [OrderAlertStatus.CANCELED]: {
    label: "Payment Error - ",
    message: "Your payment was cancelled.",
    contactSupport: false,
  },
  [OrderAlertStatus.ERRORED]: {
    label: "Payment Error - ",
    message: "There was an error processing your payment. Please try again.",
    contactSupport: true,
    returnToCart: true,
  },
}

const PAYMENT_PROCESSING_COPY =
  "Your payment is being processed. Your enrollment will be updated once it is complete."

export {
  ENROLLMENT_ERROR_COPY,
  GENERIC_ENROLLMENT_ERROR,
  PAYMENT_ERROR_COPY,
  PAYMENT_PROCESSING_COPY,
}
export type { ErrorAlertCopy }
